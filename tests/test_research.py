from __future__ import annotations

import io
import json
import urllib.error
import urllib.parse
from datetime import UTC, datetime, timedelta
from email.message import Message
from pathlib import Path

import pytest

from reelstudio.research.engine import ResearchEngine, _youtube_skip_reason
from reelstudio.research.meta import (
    MetaBusinessDiscoveryProvider,
    _normalize_media,
    reclassify_meta_item,
)
from reelstudio.research.models import ResearchError, ResearchEvidence, ResearchQuery, SourceItem
from reelstudio.research.providers import (
    HttpPayload,
    ResearchProviderError,
    YouTubeDataAPIProvider,
    get_youtube_blog_rss,
    normalize_google_trends,
    normalize_youtube_blog,
)
from reelstudio.research.relevance import classify_metadata
from reelstudio.research.reports import write_research_report
from reelstudio.research.store import ResearchStore
from reelstudio.research.watchlist import CreatorWatchlist


def test_query_validation_rejects_invalid_window_and_long_text() -> None:
    with pytest.raises(ValueError):
        ResearchQuery("love", "English", "IN", "today", "love reels")
    with pytest.raises(ValueError):
        ResearchQuery("love", "English", "IN", "7d", "x" * 221)


def test_metadata_classification_does_not_overstate_youtube_content() -> None:
    categories, _, relevance, basis, observations = classify_metadata(
        "College friendship short",
        "",
        source_type="adjacent_short_form_api",
        search_query="friendship",
    )
    assert "friendship" in categories
    assert relevance == "query_match_only"
    assert "not analyzed" in basis
    assert observations == ()


def test_metadata_classification_keeps_search_interest_separate() -> None:
    _, _, relevance, basis, _ = classify_metadata(
        "College friendship", "", source_type="search_interest"
    )
    assert relevance == "possible"
    assert "search interest only" in basis


def test_exam_administration_news_is_not_a_creative_trend() -> None:
    _, _, relevance, _, _ = classify_metadata(
        "RRB NTPC exam city intimation slip", "", source_type="search_interest"
    )
    assert relevance == "unrelated"


def test_google_trends_feed_normalizes_search_bucket_and_provenance() -> None:
    feed = b"""<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss"><channel>
      <item><title>College friendship memes</title><pubDate>Mon, 23 Dec 2026 10:00:00 GMT</pubDate>
      <ht:approx_traffic>1K+</ht:approx_traffic></item></channel></rss>"""
    items = normalize_google_trends(feed, region="IN", retrieved_at="2026-12-23T11:00:00Z")
    assert len(items) == 1
    assert items[0].source_type == "search_interest"
    assert items[0].observed_at == "2026-12-23T10:00:00Z"
    assert items[0].popularity_metrics[0].value == "1K+"
    assert "not Instagram" in items[0].limitations[0]


def test_youtube_blog_rejects_noncanonical_source_host() -> None:
    feed = b"""<rss><channel><item><title>Creator Stories</title>
      <link>https://example.invalid/post</link>
      <description>creator interview</description></item></channel></rss>"""
    assert normalize_youtube_blog(feed, retrieved_at="2026-12-23T11:00:00Z") == ()


def test_research_xml_rejects_entity_declarations() -> None:
    from reelstudio.research.providers import _parse_feed

    with pytest.raises(ResearchProviderError, match="safe XML"):
        _parse_feed(b'<!DOCTYPE rss [<!ENTITY x "bad">]><rss>&x;</rss>')


def test_http_429_is_reported_without_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    headers = Message()
    headers["Retry-After"] = "120"

    def fail(*args, **kwargs):
        raise urllib.error.HTTPError("https://blog.youtube/rss/", 429, "limit", headers, None)

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(ResearchProviderError) as caught:
        get_youtube_blog_rss()
    assert caught.value.status == 429
    assert caught.value.error_code == "rate_limited"
    assert caught.value.retry_after_seconds == 120


def test_store_persists_evidence_once_but_records_each_run(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("r1", "2026-12-23T11:00:00Z", {})
    item = SourceItem(
        provider="google_trends_rss",
        source_type="search_interest",
        source_url="https://trends.google.com/trending?geo=IN",
        source_item_id="id-1",
        title="College friendship",
        relevance="possible",
    )
    _, first_duplicate = store.save_evidence(
        "r1", item, retrieved_at="2026-12-23T11:00:00Z", expires_at=None
    )
    _, second_duplicate = store.save_evidence(
        "r1", item, retrieved_at="2026-12-23T11:00:00Z", expires_at=None
    )
    assert not first_duplicate
    assert second_duplicate


def test_store_persists_provider_cooldown(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    until = store.set_provider_cooldown("google_trends_rss", 300)
    assert store.provider_cooldown_until("google_trends_rss") == until


def test_engine_configuration_is_conservative(project_root: Path) -> None:
    engine = ResearchEngine(project_root)
    assert engine.settings["max_queries_per_run"] <= 6
    assert engine.settings["max_requests_per_run"] <= 12
    assert engine.settings["max_results_per_query"] <= 5
    assert not engine._youtube_api_policy_ready()
    assert _youtube_skip_reason(True, engine.settings) == (
        "skipped_use_not_permitted_for_creative_research"
    )


def test_youtube_api_evidence_is_never_persisted(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("run-1", "2026-12-23T11:00:00Z", {})
    item = SourceItem(
        provider="youtube_data_api",
        source_type="adjacent_short_form_api",
        source_url="https://www.youtube.com/watch?v=video-id",
        source_item_id="video-id",
        title="Public title",
    )
    with pytest.raises(ResearchError, match="cannot be stored"):
        store.save_evidence("run-1", item, retrieved_at="2026-12-23T11:00:00Z", expires_at=None)


def test_youtube_api_provider_blocks_before_network_or_key_access(tmp_path: Path) -> None:
    provider = YouTubeDataAPIProvider(tmp_path)
    query = ResearchQuery("love", "English", "IN", "7d", "love short-form video")
    with pytest.raises(ResearchProviderError) as caught:
        provider.search(query)
    assert caught.value.error_code == "use_not_permitted_for_creative_research"


def test_expired_evidence_is_excluded_from_run_queries(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("run-1", "2026-12-23T11:00:00Z", {})
    item = SourceItem(
        provider="youtube_blog_rss",
        source_type="creator_editorial",
        source_url="https://blog.youtube/example",
        source_item_id="expired-item",
        title="Expired evidence",
    )
    store.save_evidence(
        "run-1",
        item,
        retrieved_at="2026-12-23T11:00:00Z",
        expires_at="2026-12-23T11:00:00Z",
    )
    assert store.evidence_for_run("run-1") == []


def test_delete_all_clears_runs_evidence_and_cache(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("run-1", "2026-12-23T11:00:00Z", {})
    store.delete_all()
    assert store.list_runs() == []
    assert store.evidence_for_run("run-1") == []
    assert store.cache_get("google_trends_rss", "in") is None


def test_rss_server_failure_uses_one_bounded_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "research.yaml").write_text(
        "timeout_seconds: 2\nmax_queries_per_run: 1\nmax_requests_per_run: 4\n"
        "max_results_per_query: 2\nminimum_request_interval_seconds: 0\nmax_retry_wait_seconds: 2\n"
        "cache_seconds:\n  google_trends_rss: 60\n"
        "  youtube_blog_rss: 60\ndefault_categories: [friendship]\n",
        encoding="utf-8",
    )
    attempts = 0

    def fetch(*args, **kwargs):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ResearchProviderError("temporary", error_code="server_unavailable", status=503)
        return HttpPayload(b"<rss><channel></channel></rss>", 200, {})

    monkeypatch.setattr("reelstudio.research.engine.get_google_trends_rss", fetch)
    monkeypatch.setattr("reelstudio.research.engine.time.sleep", lambda _: None)
    engine = ResearchEngine(tmp_path)
    _, request_count, cache_hit = engine._fetch_rss("google_trends_rss", "IN", "7d")
    assert request_count == 2
    assert attempts == 2
    assert not cache_hit


def test_report_escapes_external_source_text(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "research.yaml").write_text(
        "timeout_seconds: 2\nmax_queries_per_run: 1\nmax_requests_per_run: 4\n"
        "max_results_per_query: 2\nminimum_request_interval_seconds: 0\nmax_retry_wait_seconds: 0\n"
        "cache_seconds:\n  google_trends_rss: 60\n"
        "  youtube_blog_rss: 60\ndefault_categories: [friendship]\n",
        encoding="utf-8",
    )
    engine = ResearchEngine(tmp_path)
    now = "2026-12-23T11:00:00Z"
    engine.store.start_run("run-1", now, {})
    engine.store.finish_run("run-1", now, "complete", {"ok": True})
    item = SourceItem(
        provider="youtube_blog_rss",
        source_type="creator_editorial",
        source_url="https://blog.youtube/example",
        source_item_id="item-1",
        title="<script>alert('x')</script>",
        relevance="possible",
    )
    engine.store.save_evidence("run-1", item, retrieved_at=now, expires_at=None)
    path = write_research_report(tmp_path, "run-1")
    html = path.read_text(encoding="utf-8")
    assert "&lt;script&gt;" in html
    assert "<script>alert" not in html
    assert "Media ID:</b> item-1" not in html
    assert "Supplementary public research" not in html


def test_meta_normalizer_preserves_missing_metrics_and_classification_basis() -> None:
    item = _normalize_media(
        "sample_creator",
        {
            "id": "media-1",
            "caption": "Abhi bas apne doston ke saath waqt chahiye",
            "timestamp": "2026-12-20T10:00:00+00:00",
            "permalink": "https://www.instagram.com/reel/abc123/",
            "media_product_type": "REELS",
            "media_type": "VIDEO",
            "like_count": 8,
            "comments_count": None,
        },
        "2026-12-23T10:00:00Z",
    )
    assert item is not None
    assert item.source_type == "direct_instagram_evidence"
    assert item.content_format == "reel_confirmed_by_media_product_type"
    assert item.language == "Hindi"
    assert item.script == "Latin"
    assert item.presentation == "Roman Hindi"
    assert [metric.name for metric in item.popularity_metrics] == ["like_count"]
    assert "on-screen text" in item.limitations[0]
    assert item.published_at == "2026-12-20T10:00:00Z"


def test_meta_reel_permalink_fallback_is_not_authoritative() -> None:
    item = _normalize_media(
        "sample_creator",
        {
            "id": "media-1",
            "caption": "A reflective short thought about friendship",
            "timestamp": "2026-12-20T10:00:00Z",
            "permalink": "https://www.instagram.com/reel/abc123/",
        },
        "2026-12-23T10:00:00Z",
    )
    assert item is not None
    assert item.content_format == "reel_inferred_from_permalink_path"
    assert any("media_product_type was unavailable" in value for value in item.limitations)


def test_meta_caption_labels_require_substantive_text_and_support_hindi_terms() -> None:
    short = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc123/",
        source_item_id="short-1",
        title="Instagram Reel by @sample_creator",
        summary="By TSS #shayari #poetry",
    )
    short_labeled = reclassify_meta_item(short)
    assert short_labeled.relevance == "query_match_only"
    assert short_labeled.categories == ("shayari",)
    hindi = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc124/",
        source_item_id="hindi-1",
        title="Instagram Reel by @sample_creator",
        summary=(
            "\u0909\u0938\u0915\u0940 \u091c\u0941\u0926\u093e\u0908 "
            "\u0915\u093e \u0926\u0930\u094d\u0926 \u0906\u091c "
            "\u092d\u0940 \u0926\u093f\u0932 \u092e\u0947\u0902 \u0939\u0948"
        ),
    )
    hindi_labeled = reclassify_meta_item(hindi)
    assert hindi_labeled.language == "Hindi"
    assert hindi_labeled.script == "Devanagari"
    assert hindi_labeled.presentation is None
    assert "heartbreak" in hindi_labeled.categories
    assert hindi_labeled.relevance == "possible"
    english = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc125/",
        source_item_id="english-1",
        title="Instagram Reel by @sample_creator",
        summary="A relatable friendship story about old college friends and growing apart.",
    )
    english_labeled = reclassify_meta_item(english)
    assert english_labeled.language == "English"
    assert english_labeled.script == "Latin"


def test_meta_verified_refresh_paginates_past_existing_ids(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "research.yaml").write_text(
        "timeout_seconds: 2\nmax_queries_per_run: 1\nmax_requests_per_run: 4\n"
        "max_results_per_query: 1\nminimum_request_interval_seconds: 0\n"
        "max_retry_wait_seconds: 2\nmeta_max_requests_per_run: 4\n"
        "cache_seconds:\n  google_trends_rss: 60\n  youtube_blog_rss: 60\n"
        "default_categories: [friendship]\n",
        encoding="utf-8",
    )
    (tmp_path / ".env.local").write_text(
        "META_ACCESS_TOKEN=fake\nMETA_INSTAGRAM_USER_ID=123\nMETA_GRAPH_API_VERSION=v27.0\n",
        encoding="utf-8",
    )
    engine = ResearchEngine(tmp_path)
    engine.watchlist.seed_candidates()
    username = engine.watchlist.list()[0]["username"]
    engine.watchlist.update(username, qualification_status="verified_professional_accessible")
    existing = _normalize_media(
        username,
        {
            "id": "old-media",
            "caption": "A friendship story shared with close friends for years.",
            "permalink": "https://www.instagram.com/reel/old123/",
            "media_product_type": "REELS",
        },
        "2026-12-23T10:00:00Z",
    )
    fresh = _normalize_media(
        username,
        {
            "id": "new-media",
            "caption": "A friendship story shared with close friends for years.",
            "permalink": "https://www.instagram.com/reel/new123/",
            "media_product_type": "REELS",
        },
        "2026-12-23T10:00:00Z",
    )
    assert existing is not None and fresh is not None
    engine.store.start_run("previous", "2026-12-23T10:00:00Z", {})
    engine.store.save_evidence(
        "previous", existing, retrieved_at="2026-12-23T10:00:00Z", expires_at=None
    )

    class FakeMeta:
        def __init__(self) -> None:
            self.calls: list[str | None] = []
            self.failed_once = False

        def configured(self) -> bool:
            return True

        def fetch_creator(self, username: str, *, limit: int, after: str | None = None):
            self.calls.append(after)
            if not self.failed_once:
                self.failed_once = True
                raise ResearchProviderError(
                    "temporary provider failure", error_code="server_unavailable", status=503
                )
            if after is None:
                return type(
                    "Page", (), {"items": (existing,), "next_cursor": "next", "request_count": 1}
                )()
            return type("Page", (), {"items": (fresh,), "next_cursor": None, "request_count": 1})()

    fake = FakeMeta()
    engine.meta = fake  # type: ignore[assignment]
    monkeypatch.setattr(engine, "_pace", lambda: None)
    monkeypatch.setattr("reelstudio.research.engine.time.sleep", lambda _: None)
    result = engine.run_meta(max_creators=1, per_creator=1, refresh_verified=True)
    assert fake.calls == [None, None, "next"]
    assert result.evidence_saved == 1
    assert result.duplicate_count == 1
    assert result.providers["meta_business_discovery"]["request_count"] == 3


def test_meta_provider_builds_read_only_business_discovery_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env.local").write_text(
        "META_ACCESS_TOKEN=not-a-real-secret\n"
        "META_INSTAGRAM_USER_ID=123456789\n"
        "META_GRAPH_API_VERSION=v27.0\n",
        encoding="utf-8",
    )

    class Response:
        status = 200
        headers = {}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self, limit):
            return json.dumps(
                {
                    "business_discovery": {
                        "username": "sample_creator",
                        "media": {"data": [], "paging": {"cursors": {"after": "cursor_2"}}},
                    }
                }
            ).encode()

    captured = {}

    def fake_open(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        return Response()

    monkeypatch.setattr("urllib.request.urlopen", fake_open)
    provider = MetaBusinessDiscoveryProvider(
        tmp_path, media_fields=("id", "caption", "timestamp", "permalink")
    )
    page = provider.fetch_creator("sample_creator", limit=5)
    parsed = urllib.parse.urlsplit(captured["url"])
    query = urllib.parse.parse_qs(parsed.query)
    assert parsed.hostname == "graph.facebook.com"
    assert parsed.path == "/v27.0/123456789"
    assert "business_discovery.username(sample_creator)" in query["fields"][0]
    assert "media_url" not in query["fields"][0]
    assert "like_count" not in query["fields"][0]
    assert "id,caption,timestamp,permalink" in query["fields"][0]
    assert query["access_token"] == ["not-a-real-secret"]
    assert page.next_cursor == "cursor_2"


def test_meta_provider_sanitizes_authentication_errors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / ".env.local").write_text(
        "META_ACCESS_TOKEN=hidden-token-value\nMETA_INSTAGRAM_USER_ID=123\nMETA_GRAPH_API_VERSION=v27.0\n",
        encoding="utf-8",
    )

    def fail(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 401, "unauthorized", Message(), None)

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(ResearchProviderError) as caught:
        MetaBusinessDiscoveryProvider(tmp_path).fetch_creator("sample_creator")
    assert caught.value.error_code == "authentication_failed"
    assert "hidden-token-value" not in str(caught.value)
    assert caught.value.status == 401


def test_meta_provider_keeps_sanitized_graph_error_subcode_and_message(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = "fake-secret-token"
    (tmp_path / ".env.local").write_text(
        f"META_ACCESS_TOKEN={token}\nMETA_INSTAGRAM_USER_ID=123\nMETA_GRAPH_API_VERSION=v27.0\n",
        encoding="utf-8",
    )
    body = json.dumps(
        {
            "error": {
                "message": f"Token {token} rejected; access_token={token}; see https://secret.invalid/{token}",
                "type": "OAuthException",
                "code": 190,
                "error_subcode": 463,
            }
        }
    ).encode()

    def fail(request, timeout):
        raise urllib.error.HTTPError(
            request.full_url, 400, "bad request", Message(), io.BytesIO(body)
        )

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(ResearchProviderError) as caught:
        MetaBusinessDiscoveryProvider(tmp_path).fetch_creator("sample_creator")
    assert caught.value.error_code == "token_expired_or_invalid"
    assert "code=190 subcode=463" in (caught.value.provider_detail or "")
    assert "OAuthException" in (caught.value.provider_detail or "")
    assert token not in (caught.value.provider_detail or "")
    assert "https://" not in (caught.value.provider_detail or "")
    assert token not in str(caught.value)


def test_meta_cursor_and_username_validation_fail_closed(tmp_path: Path) -> None:
    provider = MetaBusinessDiscoveryProvider(tmp_path)
    with pytest.raises(ValueError, match="username"):
        provider.fetch_creator("bad username")
    with pytest.raises(ValueError, match="cursor"):
        provider.fetch_creator("creator", after="x&access_token=leak")
    with pytest.raises(ValueError, match="allowlisted"):
        MetaBusinessDiscoveryProvider(tmp_path, media_fields=("id", "media_url"))


def test_meta_evidence_expiry_deletes_records_and_metric_history(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("run-1", "2026-12-23T10:00:00Z", {})
    item = _normalize_media(
        "sample_creator",
        {
            "id": "media-1",
            "caption": "A friendship thought",
            "permalink": "https://www.instagram.com/reel/abc123/",
            "timestamp": "2026-12-20T10:00:00Z",
            "like_count": 12,
        },
        "2026-12-23T10:00:00Z",
    )
    assert item is not None
    store.save_evidence(
        "run-1",
        item,
        retrieved_at="2026-12-23T10:00:00Z",
        expires_at="2026-12-24T10:00:00Z",
    )
    assert store.expire_provider_data("meta_business_discovery", "2026-12-25T00:00:00Z") == 1
    assert store.evidence_for_run("run-1") == []


def test_watchlist_seed_has_provenance_and_local_file_is_reusable(tmp_path: Path) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    added = watchlist.seed_candidates()
    assert 5 <= len(added) <= 10
    assert all(item["provenance_url"].startswith("https://") for item in added)
    assert len(watchlist.seed_candidates()) == 0
    assert len(watchlist.list()) == len(added)


def test_reference_attribution_creates_unverified_local_candidate(tmp_path: Path) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    reference_id = "ref_" + "a" * 64
    assert watchlist.add_reference_attribution_candidate(
        username="reference_credit",
        reference_id=reference_id,
        observed_language="English",
    )
    candidate = watchlist.list()[0]
    assert candidate["identity_status"] == "visible_attribution_unverified_profile"
    assert candidate["supporting_reference_ids"] == [reference_id]
    assert candidate["qualification_status"] == "candidate_unverified"
    assert candidate["creative_suitability_status"] == "insufficient_single_reference"
    assert candidate["original_creator_status"] == "unknown"


def test_owner_reviewed_reference_mappings_group_publishers_without_claiming_authorship(
    tmp_path: Path,
) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    mappings = [
        {
            "reference_id": "ref_" + "c" * 64,
            "shortcode": "AbCdEf12345",
            "original_url": "https://www.instagram.com/reel/AbCdEf12345/",
            "language": "English",
            "category": "quote",
            "publishing_username": "example.creator",
        },
        {
            "reference_id": "ref_" + "d" * 64,
            "shortcode": "XyZabc12345",
            "original_url": "https://www.instagram.com/reel/XyZabc12345/",
            "language": "English",
            "category": "friendship",
            "publishing_username": "example.creator",
        },
    ]

    assert watchlist.import_reference_mappings(mappings) == 2
    candidate = watchlist.list()[0]
    assert candidate["identity_status"] == "owner_confirmed_publisher_for_reference"
    assert candidate["supporting_reference_ids"] == ["ref_" + "c" * 64, "ref_" + "d" * 64]
    assert candidate["creative_suitability_status"] == "historical_multiple_reference_support"
    assert candidate["original_creator_status"] == "unknown"
    assert candidate["recent_activity_status"] == "unknown"
    assert candidate["qualification_status"] == "candidate_unverified"


def test_owner_reviewed_reference_mappings_reject_noncanonical_url(tmp_path: Path) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    with pytest.raises(ValueError, match="canonical Reel shortcode"):
        watchlist.import_reference_mappings(
            [
                {
                    "reference_id": "ref_" + "e" * 64,
                    "shortcode": "AbCdEf12345",
                    "original_url": "https://example.invalid/reel/AbCdEf12345/",
                    "language": "English",
                    "category": "quote",
                    "publishing_username": "example.creator",
                }
            ]
        )


def test_owner_curated_watchlist_keeps_supplied_username_and_unverified_states(
    tmp_path: Path,
) -> None:
    watchlist = CreatorWatchlist(tmp_path)
    candidates = [
        {
            "username": "rohank.05__",
            "language": "Hinglish",
            "profile_url": "https://www.instagram.com/rohank.05__/reels/",
        }
    ]

    assert watchlist.add_owner_curated_candidates(candidates) == 1
    assert watchlist.add_owner_curated_candidates(candidates) == 0
    candidate = watchlist.list()[0]
    assert candidate["username"] == "rohank.05__"
    assert candidate["provenance_kind"] == "owner_curated"
    assert candidate["owner_intended_language"] == "Hinglish"
    assert candidate["identity_status"] == "owner_curated_username_unverified"
    assert candidate["qualification_status"] == "candidate_unverified"
    assert candidate["original_creator_status"] == "unknown"
    assert candidate["recent_activity_status"] == "unknown"


def test_meta_run_can_check_one_exact_watchlist_username(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "research.yaml").write_text(
        Path("config/research.yaml").read_text(encoding="utf-8"), encoding="utf-8"
    )
    engine = ResearchEngine(tmp_path)
    engine.watchlist.seed_candidates()
    assert engine.watchlist.add_reference_attribution_candidate(
        username="reference_credit", reference_id="ref_" + "b" * 64
    )

    class FakeMeta:
        calls: list[str] = []

        def configured(self) -> bool:
            return True

        def fetch_creator(self, username: str, *, limit: int, after: str | None = None):
            self.calls.append(username)
            return type("Page", (), {"items": (), "next_cursor": None, "request_count": 1})()

    fake = FakeMeta()
    engine.meta = fake  # type: ignore[assignment]
    monkeypatch.setattr(engine, "_pace", lambda: None)
    result = engine.run_meta(max_creators=1, per_creator=1, username="reference_credit")
    assert fake.calls == ["reference_credit"]
    assert result.providers["meta_business_discovery"]["request_count"] == 1


def test_evidence_json_round_trip_keeps_unknown_fields() -> None:
    value = ResearchEvidence(
        evidence_id="e1",
        provider="google_trends_rss",
        source_type="search_interest",
        source_url="https://trends.google.com/trending?geo=IN",
        source_item_id="i1",
        title="Friendship",
        summary=None,
        published_at=None,
        retrieved_at="2026-12-23T11:00:00Z",
        observed_at=None,
        region="IN",
        language=None,
        topic="Friendship",
        content_format=None,
    )
    assert ResearchEvidence.from_json(value.to_json()) == value


def test_sources_report_has_no_api_key_value(project_root: Path) -> None:
    sources = ResearchEngine(project_root).sources()
    encoded = json.dumps(sources)
    assert "AIza" not in encoded


def test_meta_caption_classifier_uses_caption_body_and_provider_specific_reasons() -> None:
    unrelated = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc126/",
        source_item_id="exam-1",
        title="Instagram Reel by @sample_creator",
        summary="RRB NTPC exam city intimation slip released today for students.",
    )
    classified = reclassify_meta_item(unrelated)
    assert classified.relevance == "unrelated"
    assert classified.categories == ()
    assert "RSS" not in classified.relevance_basis


def test_meta_caption_classifier_distinguishes_mixed_script_and_roman_hinglish() -> None:
    mixed = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc127/",
        source_item_id="mixed-1",
        title="Instagram Reel by @sample_creator",
        summary="आज भी I miss the way we talked after class.",
    )
    roman = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url="https://www.instagram.com/reel/abc128/",
        source_item_id="roman-1",
        title="Instagram Reel by @sample_creator",
        summary="Aaj bhi tumhari yaad aati hai after a long day.",
    )
    mixed_result = reclassify_meta_item(mixed)
    assert mixed_result.language is None
    assert mixed_result.script == "Mixed"
    assert reclassify_meta_item(roman).language == "Hinglish"


def test_search_interest_refresh_removes_stale_broad_motivation_labels(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path)
    store.start_run("run-1", "2026-12-23T11:00:00Z", {})
    item = SourceItem(
        provider="google_trends_rss",
        source_type="search_interest",
        source_url="https://trends.google.com/trending?geo=IN",
        source_item_id="exam-city",
        title="RRB NTPC exam city intimation slip",
        categories=("motivation",),
        relevance="possible",
        relevance_basis="old broad match",
    )
    store.save_evidence("run-1", item, retrieved_at="2026-12-23T11:00:00Z", expires_at=None)
    assert store.refresh_search_interest_labels() == 1
    refreshed = store.evidence_for_provider("google_trends_rss")[0]
    assert refreshed.relevance == "unrelated"
    assert refreshed.categories == ()


def test_report_separates_recent_historical_and_rejected_meta_records(tmp_path: Path) -> None:
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "research.yaml").write_text(
        "timeout_seconds: 2\nmax_queries_per_run: 1\nmax_requests_per_run: 4\n"
        "max_results_per_query: 2\nminimum_request_interval_seconds: 0\nmax_retry_wait_seconds: 0\n"
        "meta_max_requests_per_run: 4\ncache_seconds:\n  google_trends_rss: 60\n"
        "  youtube_blog_rss: 60\ndefault_categories: [friendship]\n",
        encoding="utf-8",
    )
    engine = ResearchEngine(tmp_path)
    run_time = datetime.now(UTC).replace(microsecond=0)
    run_text = run_time.isoformat().replace("+00:00", "Z")
    engine.store.start_run("meta-run", run_text, {})
    engine.store.finish_run(
        "meta-run",
        run_text,
        "complete",
        {"providers": {"meta_business_discovery": {"request_count": 2, "duplicate_count": 1}}},
    )
    for media_id, days, caption in (
        ("recent", 2, "Friendship means being there when the week gets hard."),
        ("old", 45, "Friendship means being there when the week gets hard."),
        ("irrelevant", 2, "New phone launch with discount details and product review."),
    ):
        item = _normalize_media(
            "sample_creator",
            {
                "id": media_id,
                "caption": caption,
                "timestamp": (run_time - timedelta(days=days)).isoformat().replace("+00:00", "Z"),
                "permalink": f"https://www.instagram.com/reel/{media_id}/",
                "media_product_type": "REELS",
            },
            run_text,
        )
        assert item is not None
        engine.store.save_evidence("meta-run", item, retrieved_at=run_text, expires_at=None)
    path = write_research_report(tmp_path, "meta-run")
    report = path.read_text(encoding="utf-8")
    assert "Recent creative evidence" in report
    assert "Historical inspiration" in report
    assert "Rejected and tag-only Meta records" in report
    assert "Published within 7 days (possible/relevant)</th><td>1" in report
    assert "new unique records saved" in report
