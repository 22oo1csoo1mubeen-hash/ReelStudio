from __future__ import annotations

import json
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from reelstudio.research.engagement import compare_within_creator
from reelstudio.research.engine import ResearchEngine
from reelstudio.research.models import ResearchEvidence, SourceItem, utc_now
from reelstudio.research.providers import ResearchProviderError
from reelstudio.research.store import ResearchStore
from reelstudio.research.trends import (
    QueryIntent,
    TavilyProvider,
    TrendMemory,
    build_query_intents,
    build_recommendations,
    classify_trend_signals,
    detect_evidence_language,
    prioritize_query_intents,
    reserve_tavily_credit,
    settle_tavily_credit,
    tavily_usage,
)
from reelstudio.research.watchlist import CreatorWatchlist


def _evidence(
    index: int,
    *,
    provider: str = "tavily_search",
    domain: str | None = None,
    published_at: str | None = "2026-12-22T10:00:00Z",
    category: str = "friendship",
    language: str = "English (lexical heuristic)",
    expires_at: str | None = "2027-01-20T00:00:00Z",
) -> ResearchEvidence:
    domain = domain or f"source{index}.example"
    return ResearchEvidence(
        evidence_id=f"evidence-{index}",
        provider=provider,
        source_type="cultural_editorial",
        source_url=f"https://{domain}/story/{index}",
        source_item_id=f"item-{index}",
        title=f"Friendship and relatable Reels example {index}",
        summary="People share a short friendship reflection with friends and feelings.",
        published_at=published_at,
        retrieved_at="2026-12-23T10:00:00Z",
        observed_at="2026-12-23T10:00:00Z",
        region="IN",
        language=language,
        topic=category,
        content_format=None,
        themes=(category,),
        categories=(category,),
        relevance="possible",
        relevance_basis="test fixture",
        expires_at=expires_at,
    )


def test_evidence_language_is_conservative_for_english_hindi_and_hinglish() -> None:
    assert detect_evidence_language("The friends are having a good day after school") == ("English")
    assert detect_evidence_language("अब पुराने दिनों की यादें मन में आती हैं") == ("Hindi")
    assert detect_evidence_language("Aaj mujhe tumse baat karni hai yaar") == "Hindi"
    assert detect_evidence_language("Aaj friends ke saath movie plan karte hain") == "Hinglish"
    assert detect_evidence_language("friends outside today") == "unknown"


def test_query_intents_cover_languages_and_do_not_contain_private_or_meta_data() -> None:
    intents = build_query_intents()
    assert {item.language for item in intents} == {"English", "Hindi", "Hinglish"}
    assert {item.category for item in intents} >= {
        "creator_discovery",
        "friendship",
        "shayari",
        "aesthetic_text_overlay",
    }
    assert all(len(item.text) <= 220 for item in intents)
    assert not any("meta_platform" in item.text.casefold() for item in intents)


def test_watchlist_priority_balances_existing_unverified_editorial_tags() -> None:
    candidates = [
        {"username": "poetry-a", "categories": ["poetry", "shayari"], "languages": ["Hindi"]},
        {"username": "poetry-b", "categories": ["poetry", "shayari"], "languages": ["Hindi"]},
        {"username": "humor-a", "categories": ["humor", "friendship"], "languages": ["Hinglish"]},
        {"username": "life-a", "categories": ["life", "motivation"], "languages": ["English"]},
    ]
    result = CreatorWatchlist.prioritize_candidates(candidates, limit=3)
    assert {item["username"] for item in result[:2]} >= {"humor-a", "life-a"}
    assert all(
        item["username"] in {candidate["username"] for candidate in candidates} for item in result
    )


def test_watchlist_downranks_repeated_zero_relevance_but_does_not_exclude() -> None:
    candidates = [
        {
            "username": "repeated-zero",
            "categories": ["poetry", "shayari"],
            "languages": ["Hindi"],
            "last_page_media_count": 18,
            "last_page_relevant_count": 0,
        },
        {
            "username": "unmeasured-diverse",
            "categories": ["humor", "friendship"],
            "languages": ["Hinglish"],
        },
    ]
    result = CreatorWatchlist.prioritize_candidates(candidates, limit=2)
    assert result[0]["username"] == "unmeasured-diverse"
    assert {item["username"] for item in result} == {"repeated-zero", "unmeasured-diverse"}


def test_public_profile_lead_keeps_query_hints_out_of_verified_tags(tmp_path: Path) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    added = watchlist.add_public_profile_candidate(
        username="public_creator",
        provenance_url="https://www.instagram.com/public_creator",
        query_category="creator_discovery",
        query_language="English",
    )
    assert added
    candidate = watchlist.list()[0]
    assert candidate["qualification_status"] == "candidate_unverified"
    assert candidate["categories"] == []
    assert candidate["languages"] == []
    assert candidate["query_category_hint"] == "creator_discovery"


def test_tavily_basic_search_uses_public_query_and_never_enables_answer(
    monkeypatch, tmp_path: Path
) -> None:
    response_body = {
        "results": [
            {
                "title": "Friendship stories and short-form creator formats",
                "url": "https://publication.example/friends",
                "content": "Creators discuss friendship and relatable Reels in India.",
                "published_date": "2026-12-22",
            }
        ],
        "usage": {"credits": 1},
    }

    class FakeResponse:
        status = 200
        headers = {"x-request-id": "synthetic"}

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return json.dumps(response_body).encode()

    captured: list[Any] = []
    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "test-secret")
    monkeypatch.setattr(
        "reelstudio.research.trends.urllib.request.urlopen",
        lambda request, **_kwargs: captured.append(request) or FakeResponse(),
    )
    intent = QueryIntent(
        "friendship",
        "English",
        "IN",
        "India friendship Reels creators",
        "creator_profile",
        ("instagram.com",),
    )
    items = TavilyProvider(tmp_path).search(intent)
    assert len(items) == 1
    assert items[0].provider == "tavily_search"
    assert items[0].categories == ("friendship",)
    body = json.loads(captured[0].data)
    assert body["search_depth"] == "basic"
    assert body["include_answer"] is False
    assert body["include_raw_content"] is False
    assert body["query"] == intent.text
    assert body["include_published_date"] is True
    assert body["include_domains"] == ["instagram.com"]


def test_query_intents_are_purpose_separated_and_multilingual() -> None:
    intents = build_query_intents()
    assert {item.language for item in intents} == {"English", "Hindi", "Hinglish"}
    assert {item.purpose for item in intents} >= {
        "creator_profile",
        "cultural_conversation",
        "independent_pattern",
        "aesthetic_presentation",
    }
    assert all(
        item.include_domains == ("instagram.com",)
        for item in intents
        if item.purpose == "creator_profile"
    )
    poor = {
        "purpose": "creator_profile",
        "category": "creator_discovery",
        "language": "English",
        "attempts": 3,
        "result_count": 12,
        "heuristic_candidate_count": 0,
        "classifier_version": "v2",
    }
    ordered = prioritize_query_intents(intents, [poor])
    creator_positions = [
        index for index, item in enumerate(ordered) if item.purpose == "creator_profile"
    ]
    english_position = next(
        index
        for index, item in enumerate(ordered)
        if item.purpose == "creator_profile" and item.language == "English"
    )
    assert english_position == max(creator_positions)
    assert ordered[-1].language == "English"


def test_tavily_promotion_does_not_pass_relevance_filter(monkeypatch, tmp_path: Path) -> None:
    response = {
        "results": [
            {
                "title": "Friendship quote calendar: shop now and use my code",
                "url": "https://store.example/friends",
                "content": "Paid partnership, buy now.",
            }
        ]
    }

    class FakeResponse:
        status = 200
        headers = {}

        def __enter__(self) -> FakeResponse:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def read(self, _limit: int) -> bytes:
            return json.dumps(response).encode()

    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "dummy")
    monkeypatch.setattr(
        "reelstudio.research.trends.urllib.request.urlopen",
        lambda *_args, **_kwargs: FakeResponse(),
    )
    item = TavilyProvider(tmp_path).search(
        QueryIntent("friendship", "English", "IN", "friendship Reels")
    )[0]
    assert item.relevance == "query_match_only"
    assert not item.categories


def test_tavily_search_quality_filter_rejects_generic_search_pages() -> None:
    from reelstudio.research.trends import _matching_categories

    assert _matching_categories("How to make friends after college in India", "friendship") == ()
    assert _matching_categories("100+ best dosti shayari in Hindi", "shayari") == ()
    assert (
        _matching_categories(
            "Instagram creators can now translate Reels with new features",
            "creator_formats",
            purpose="aesthetic_presentation",
        )
        == ()
    )
    assert _matching_categories(
        "Friendship stories and short-form creator formats",
        "friendship",
        purpose="independent_pattern",
    ) == ("friendship",)


@pytest.mark.parametrize(
    "text",
    [
        "Current Instagram trends for consumer brands and marketing",
        "How to fix low Instagram reach in India",
        "Short funny captions: 400 copy-paste ideas",
        "Instagram Reels greeting trends for festivals",
    ],
)
def test_generic_marketing_tutorial_and_greeting_results_are_not_creative_evidence(
    text: str,
) -> None:
    from reelstudio.research.trends import _matching_categories

    assert _matching_categories(text, "humor") == ()


def test_tavily_socket_permission_denial_is_classified_before_http(
    monkeypatch, tmp_path: Path
) -> None:
    denied = PermissionError(13, "socket access denied")
    denied.winerror = 10013
    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "dummy")
    monkeypatch.setattr(
        "reelstudio.research.trends.urllib.request.urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(urllib.error.URLError(denied)),
    )
    with pytest.raises(ResearchProviderError) as error:
        TavilyProvider(tmp_path).search(
            QueryIntent("friendship", "English", "IN", "friendship Reels")
        )
    assert error.value.error_code == "network_blocked_before_request"
    assert "WinError 10013" in error.value.provider_detail


def test_tavily_errors_are_sanitized(monkeypatch, tmp_path: Path) -> None:
    def fail(*_args: object, **_kwargs: object) -> None:
        raise OSError("contains test-secret and request payload")

    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "test-secret")
    monkeypatch.setattr("reelstudio.research.trends.urllib.request.urlopen", fail)
    with pytest.raises(ResearchProviderError) as error:
        TavilyProvider(tmp_path).search(
            QueryIntent("friendship", "English", "IN", "friendship Reels")
        )
    assert error.value.error_code == "network_unavailable"
    assert "test-secret" not in str(error.value)
    assert "payload" not in str(error.value)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "authentication_failed"),
        (403, "permission_denied"),
        (429, "rate_limited"),
        (503, "provider_temporarily_unavailable"),
    ],
)
def test_tavily_http_failures_keep_status_and_rate_limit_retry_after(
    monkeypatch, tmp_path: Path, status: int, expected: str
) -> None:
    headers = {"Retry-After": "12"}

    def fail(*_args: object, **_kwargs: object) -> None:
        raise urllib.error.HTTPError(
            "https://api.tavily.com/search", status, "limited", headers, None
        )

    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "dummy")
    monkeypatch.setattr("reelstudio.research.trends.urllib.request.urlopen", fail)
    with pytest.raises(ResearchProviderError) as error:
        TavilyProvider(tmp_path).search(
            QueryIntent("friendship", "English", "IN", "friendship Reels")
        )
    assert error.value.status == status
    assert error.value.error_code == expected
    assert error.value.retry_after_seconds == 12


def test_local_tavily_daily_and_monthly_caps_are_persistent(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    now = datetime(2026, 12, 23, 10, tzinfo=UTC)
    ids = [reserve_tavily_credit(store, daily_cap=4, monthly_cap=200, now=now) for _ in range(4)]
    for request_id in ids:
        settle_tavily_credit(store, request_id, outcome="success", credits=1)
    assert tavily_usage(store, now=now) == {
        "today_reserved": 4,
        "month_reserved": 4,
        "successful": 4,
        "failed": 0,
    }
    with pytest.raises(ResearchProviderError, match="budget is exhausted"):
        reserve_tavily_credit(store, daily_cap=4, monthly_cap=200, now=now)
    next_day = now + timedelta(days=1)
    assert reserve_tavily_credit(store, daily_cap=4, monthly_cap=200, now=next_day)


def test_query_quality_feedback_is_persistent_and_aggregated(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.record_quality_feedback(
        provider="tavily_search",
        purpose="creator_profile",
        category="friendship",
        language="Hinglish",
        result_count=5,
        heuristic_candidate_count=1,
        updated_at="2026-12-24T00:00:00Z",
    )
    store.record_quality_feedback(
        provider="tavily_search",
        purpose="creator_profile",
        category="friendship",
        language="Hinglish",
        result_count=2,
        heuristic_candidate_count=0,
        updated_at="2026-12-24T00:01:00Z",
    )
    row = store.quality_feedback("tavily_search")[0]
    assert row["attempts"] == 2
    assert row["result_count"] == 7
    assert row["heuristic_candidate_count"] == 1


def test_only_confirmed_pre_http_denials_release_reservations(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    now = datetime(2026, 12, 23, 10, tzinfo=UTC)
    blocked = reserve_tavily_credit(store, daily_cap=4, monthly_cap=200, now=now)
    uncertain = reserve_tavily_credit(store, daily_cap=4, monthly_cap=200, now=now)
    settle_tavily_credit(store, blocked, outcome="blocked_before_request", credits=0)
    settle_tavily_credit(store, uncertain, outcome="failed_reserved", credits=None)
    assert tavily_usage(store, now=now) == {
        "today_reserved": 1,
        "month_reserved": 1,
        "successful": 0,
        "failed": 2,
    }


def test_trend_analysis_uses_distinct_public_sources_and_excludes_meta() -> None:
    evidence = [
        _evidence(1, domain="publication-a.example"),
        _evidence(2, domain="publication-b.example"),
        _evidence(3, domain="publication-a.example"),
        _evidence(4, provider="meta_business_discovery", domain="instagram.example"),
    ]
    signals = classify_trend_signals(evidence, now=datetime(2026, 12, 23, tzinfo=UTC))
    assert len(signals) == 1
    assert signals[0].state == "emerging_candidate"
    assert signals[0].unique_sources == 2
    assert signals[0].freshness == "very_recent_7d"
    assert all("Instagram trend claim" in signals[0].explanation for _ in [0])


def test_single_and_undated_evidence_never_claim_emerging_trend() -> None:
    single = classify_trend_signals([_evidence(1)])
    assert single[0].state == "web_based_inspiration"
    assert classify_trend_signals([_evidence(2, published_at=None)]) == []
    stale = _evidence(3, published_at="2026-11-01T00:00:00Z")
    assert classify_trend_signals([stale], now=datetime(2026, 12, 23, tzinfo=UTC)) == []


def test_trend_memory_is_idempotent_and_source_deletion_invalidates_it(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    memory = TrendMemory(store)
    store.start_run("run", "2026-12-23T10:00:00Z", {})
    items = [_evidence(1), _evidence(2, domain="publication-b.example")]
    saved_ids = []
    for item in items:
        source = SourceItem(
            provider=item.provider,
            source_type=item.source_type,
            source_url=item.source_url,
            source_item_id=item.source_item_id,
            title=item.title,
            summary=item.summary,
            published_at=item.published_at,
            observed_at=item.observed_at,
            region=item.region,
            language=item.language,
            topic=item.topic,
            categories=item.categories,
            relevance=item.relevance,
            relevance_basis=item.relevance_basis,
        )
        saved, _ = store.save_evidence(
            "run", source, retrieved_at=item.retrieved_at, expires_at=item.expires_at
        )
        saved_ids.append(saved.evidence_id)
    evidence = store.evidence_for_run("run")
    signals = classify_trend_signals(evidence)
    memory.update(signals, evidence)
    memory.update(signals, evidence)
    assert len(memory.list()) == 1
    assert memory.list()[0]["evidence_count"] == 2
    with store.connect() as db:
        db.execute("DELETE FROM research_evidence WHERE evidence_id=?", (saved_ids[0],))
    assert memory.list()[0]["evidence_count"] == 1
    with store.connect() as db:
        db.execute("DELETE FROM research_evidence WHERE evidence_id=?", (saved_ids[1],))
    assert memory.list() == []


def test_recommendations_are_briefs_and_keep_evidence_provenance() -> None:
    signals = classify_trend_signals([_evidence(1)])
    recommendations = build_recommendations(signals)
    assert len(recommendations) == 1
    assert recommendations[0].evidence_state == "web_based_inspiration"
    assert recommendations[0].evidence_ids == ("evidence-1",)
    assert "do not reuse source wording" in recommendations[0].concept_direction


def test_noncreative_editorial_categories_do_not_become_content_recommendations() -> None:
    signal = classify_trend_signals(
        [
            _evidence(
                1,
                provider="youtube_blog_rss",
                category="the best of youtube on tvs in 2026",
            )
        ]
    )
    assert signal == []
    assert build_recommendations(signal) == []


def test_evergreen_recommendation_uses_only_generalized_local_profile(
    monkeypatch, tmp_path: Path
) -> None:
    from reelstudio.research.trends import build_evergreen_recommendations

    monkeypatch.setattr(
        "reelstudio.knowledge.base.list_profiles",
        lambda *_args, **_kwargs: [
            {
                "profile_id": "private-profile-id",
                "support_count": 7,
                "signature": [
                    {
                        "dimension": "content",
                        "attribute": "primary_category",
                        "value": "friendship",
                    },
                    {"dimension": "content", "attribute": "language", "value": "hinglish"},
                    {"dimension": "emotion", "attribute": "primary", "value": "warm"},
                    {
                        "dimension": "background",
                        "attribute": "environment",
                        "value": "natural street",
                    },
                ],
                "shared_features": [],
            }
        ],
    )
    result = build_evergreen_recommendations(tmp_path, limit=1)
    assert len(result) == 1
    assert result[0].category == "friendship"
    assert result[0].language.casefold() == "hinglish"
    assert result[0].reference_support_count == 7
    assert result[0].evidence_state == "evergreen_inspiration"
    assert result[0].narrative_direction
    assert result[0].reading_experience
    assert "private-profile-id" not in result[0].recommendation_id


def test_evergreen_recommendations_are_specific_diverse_and_language_balanced(
    tmp_path: Path,
) -> None:
    from reelstudio.research.trends import build_evergreen_recommendations

    result = build_evergreen_recommendations(tmp_path)
    assert len(result) == 15
    assert {item.language for item in result} == {"English", "Hindi", "Hinglish"}
    assert len({item.category for item in result}) >= 9
    assert len({item.concept_direction for item in result}) == 15
    assert all(item.narrative_direction and item.reading_experience for item in result)
    from reelstudio.creativity.integrity import classify_latin_language, detect_script

    assert all(item.script == "Latin" for item in result)
    assert all(detect_script(item.concept_direction) == "latin" for item in result)
    assert all(classify_latin_language(item.concept_direction) == item.language for item in result)


def test_tavily_missing_key_fails_before_reserving_or_requesting(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "config"
    config.mkdir()
    config.joinpath("research.yaml").write_text(
        Path("config/research.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr(TavilyProvider, "configured", lambda _self: False)
    engine = ResearchEngine(tmp_path)
    with pytest.raises(ResearchProviderError) as error:
        engine.run_tavily(max_queries=1)
    assert error.value.error_code == "credentials_missing"
    assert tavily_usage(engine.store)["month_reserved"] == 0


def test_meta_engagement_analysis_fails_closed() -> None:
    result = compare_within_creator(
        [{"unexpected": "anything"}], provider="meta_business_discovery"
    )
    assert result["state"] == "disabled_pending_provider_permission"
    assert result["comparisons"] == []


def test_performance_comparison_requires_age_matched_minimum_and_keeps_missing_unknown() -> None:
    now = datetime(2026, 12, 23, tzinfo=UTC)
    sparse = [
        {
            "creator_key": "creator-a",
            "item_key": f"item-{index}",
            "media_type": "REEL",
            "published_at": (now - timedelta(days=2)).isoformat(),
            "observed_at": now.isoformat(),
            "followers": 1000,
            "likes": 20 + index,
            "comments": 2,
        }
        for index in range(5)
    ]
    assert compare_within_creator(sparse, provider="synthetic")["state"] == "insufficient_evidence"
    complete = sparse + [
        {
            "creator_key": "creator-a",
            "item_key": "item-extra",
            "media_type": "REEL",
            "published_at": (now - timedelta(days=2)).isoformat(),
            "observed_at": now.isoformat(),
            "followers": 1000,
            "likes": 24,
            "comments": 2,
        }
    ]
    complete.append({**complete[0], "item_key": "missing", "likes": None})
    result = compare_within_creator(complete, provider="synthetic")
    assert result["state"] == "computed"
    assert all(item["baseline_n"] >= 5 for item in result["comparisons"])
    assert all("not organic virality" in item["interpretation"] for item in result["comparisons"])


def test_tavily_run_persists_success_and_uses_cache(tmp_path: Path, monkeypatch) -> None:
    config = tmp_path / "config"
    config.mkdir()
    config.joinpath("research.yaml").write_text(
        Path("config/research.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "test-key")
    monkeypatch.setattr(TavilyProvider, "configured", lambda _self: True)
    monkeypatch.setattr(
        TavilyProvider,
        "search",
        lambda _self, intent, **_kwargs: (
            SourceItem(
                provider="tavily_search",
                source_type="cultural_editorial",
                source_url="https://publication.example/friends",
                source_item_id="friends-1",
                title="Friendship stories and Reels",
                summary="Friends share short reflections.",
                published_at="2026-12-22T00:00:00Z",
                observed_at=utc_now(),
                language="English (lexical heuristic)",
                topic=intent.category,
                categories=("friendship",),
                relevance="possible",
                relevance_basis="fixture",
                query_text=intent.text,
            ),
        ),
    )
    engine = ResearchEngine(tmp_path)
    first = engine.run_tavily(max_queries=1)
    second = engine.run_tavily(max_queries=1)
    assert first.status == "complete"
    assert first.providers["tavily_search"]["requests"] == 1
    assert second.providers["tavily_search"]["requests"] == 0
    assert second.providers["tavily_search"]["local_usage"]["month_reserved"] == 1


def test_tavily_429_cooldown_stops_followup_without_reserving_again(
    tmp_path: Path, monkeypatch
) -> None:
    config = tmp_path / "config"
    config.mkdir()
    config.joinpath("research.yaml").write_text(
        Path("config/research.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    monkeypatch.setattr("reelstudio.research.trends.load_local_api_key", lambda *_: "test-key")
    monkeypatch.setattr(TavilyProvider, "configured", lambda _self: True)

    def rate_limited(*_args: object, **_kwargs: object) -> tuple[SourceItem, ...]:
        raise ResearchProviderError(
            "Tavily search request failed.",
            error_code="rate_limited",
            status=429,
            retry_after_seconds=30,
        )

    monkeypatch.setattr(TavilyProvider, "search", rate_limited)
    engine = ResearchEngine(tmp_path)
    first = engine.run_tavily(max_queries=1)
    second = engine.run_tavily(max_queries=1)
    assert first.status == "partial"
    assert first.errors == [
        {
            "provider": "tavily_search",
            "code": "rate_limited",
            "message": "See per-query run record.",
        }
    ]
    assert second.errors[0]["code"] == "provider_cooldown"
    assert second.providers["tavily_search"]["requests"] == 0
    assert second.providers["tavily_search"]["local_usage"]["month_reserved"] == 1


def test_report_contains_no_meta_data_and_labels_empty_evidence(tmp_path: Path) -> None:
    from reelstudio.research.phase14_report import write_phase14_report

    config = tmp_path / "config"
    config.mkdir()
    config.joinpath("research.yaml").write_text(
        Path("config/research.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    path = write_phase14_report(tmp_path)
    report = path.read_text(encoding="utf-8")
    assert "No non-Meta evidence has been collected yet." in report
    assert "Meta-derived trend/engagement analysis remains disabled" in report
    assert "TAVILY_API_KEY" not in report
