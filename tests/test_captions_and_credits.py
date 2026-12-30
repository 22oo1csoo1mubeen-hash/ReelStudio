"""Unit tests for social-media caption generation and deterministic background attribution."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from reelstudio.creativity.captions import (
    CAPTION_VERSION,
    CaptionStore,
    generate_captions_batch,
    validate_caption_set,
)
from reelstudio.media.attribution import resolve_background_credits


class _FakeGeminiClient:
    def __init__(self, payload: dict | None = None, error: Exception | None = None) -> None:
        self.calls = 0
        self.payload = payload
        self.error = error

    def generate(self, request, *, offline: bool = False):  # noqa: ARG002
        self.calls += 1
        if self.error is not None:
            raise self.error
        return SimpleNamespace(
            data=self.payload or {"items": []},
            reported_input_tokens=320,
            reported_output_tokens=140,
            elapsed_seconds=0.85,
        )


def test_validate_caption_set_accepts_three_distinct_options() -> None:
    caps = [
        "Some evenings really stay.",
        "Funny how you notice it only later 🤍",
        "Did someone specific just cross your mind?",
    ]
    valid, issues = validate_caption_set(
        caps,
        video_text="We never realize the last ordinary day until months pass.",
    )
    assert len(valid) == 3
    assert [c["style"] for c in valid] == ["minimal", "expressive", "conversational"]
    assert valid[0]["has_emoji"] is False
    assert valid[1]["has_emoji"] is True
    assert not issues


def test_validate_caption_set_rejects_echo_cliche_hashtag_url_and_non_latin() -> None:
    video_text = "Some friendships quietly drift away without a single fight."
    raw = [
        "quietly drift away without a single fight",  # exact substring echo
        "Some friendships drift away without fights",  # high word overlap echo
        "So true.",  # generic cliche
        "Great line #relatable",  # hashtag spam
        "Read more at https://example.com",  # URL
        "कुछ दोस्त बस खामोश हो जाते हैं",  # Devanagari non-Latin
        "Duplicate line here",
        "Duplicate line here",  # duplicate
        "Still leaves a strange silence",  # valid
    ]
    valid, issues = validate_caption_set(raw, video_text=video_text)
    assert [c["text"] for c in valid] == ["Duplicate line here", "Still leaves a strange silence"]
    assert "caption_repeats_video_text" in issues
    assert "caption_echoes_video_words" in issues
    assert "generic_caption:so true" in issues
    assert "caption_contains_hashtag" in issues
    assert "caption_contains_url" in issues
    assert "caption_non_latin_script" in issues
    assert "duplicate_caption_in_set" in issues


def test_validate_caption_set_normalizes_at_least_one_emoji_free_and_blocks_spam() -> None:
    caps = [
        "Too much noise tonight 😂😭😂😭😂",  # rejected: too many emojis
        "Late night thoughts hit softer 🌙",
        "Quietly missing old routines 🤍",
        "Anyone else still awake? 😌",
    ]
    valid, issues = validate_caption_set(caps, video_text="Silence teaches what noise hides.")
    assert len(valid) == 3
    assert "too_many_emojis" in issues
    assert "normalized_first_option_emoji_free" in issues
    assert valid[0]["has_emoji"] is False
    assert any(not c["has_emoji"] for c in valid)


def test_generate_captions_batch_uses_local_engine_by_default_zero_provider() -> None:
    items = [
        {
            "id": "en1",
            "language": "English",
            "category": "nostalgia",
            "text": "Old songs hit weird.",
        },
        {
            "id": "hi1",
            "language": "Hindi",
            "category": "life",
            "text": "Kuch baatein adhoori hi reh jaati hain.",
        },
        {
            "id": "hgl1",
            "language": "Hinglish",
            "category": "humor",
            "text": "Alarm bajte hi philosophy start ho jaati hai.",
        },
    ]
    client = _FakeGeminiClient(error=RuntimeError("should not be called"))
    out, meta = generate_captions_batch(client, items, offline=False)
    assert client.calls == 0
    assert meta["called"] is False
    assert meta["ready_reels"] == 3
    for cid in ("en1", "hi1", "hgl1"):
        assert out[cid]["status"] == "ready"
        assert out[cid]["source"] == "reelstudio_local_trends"
        assert len(out[cid]["options"]) == 3
        assert any(not opt["has_emoji"] for opt in out[cid]["options"])
        assert any(opt["has_emoji"] for opt in out[cid]["options"])


def test_generate_captions_batch_opt_in_provider_falls_back_to_local_on_failure() -> None:
    client = _FakeGeminiClient(error=RuntimeError("503 unavailable"))
    out, meta = generate_captions_batch(
        client,
        [{"id": "c1", "language": "English", "category": "life", "text": "Peace costs distance."}],
        offline=False,
        use_provider=True,
    )
    assert client.calls == 1
    assert out["c1"]["status"] == "ready"
    assert out["c1"]["source"] == "reelstudio_local_trends"
    assert len(out["c1"]["options"]) == 3
    assert "503" in str(meta["error"])


def test_generate_captions_batch_offline_fixture_covers_three_languages() -> None:
    out, meta = generate_captions_batch(
        None,
        [
            {"id": "en", "language": "English", "category": "life"},
            {"id": "hi", "language": "Hindi", "category": "life"},
            {"id": "hgl", "language": "Hinglish", "category": "life"},
        ],
        offline=True,
    )
    assert meta["called"] is False
    for key in ("en", "hi", "hgl"):
        assert out[key]["status"] == "ready"
        assert out[key]["source"] == "reelstudio_local_trends"
        assert len(out[key]["options"]) == 3


def test_caption_store_persists_and_reuses_by_text(tmp_path: Path) -> None:
    store = CaptionStore(tmp_path)
    payload = {
        "status": "ready",
        "version": CAPTION_VERSION,
        "options": [
            {"option": 1, "style": "minimal", "text": "Quietly lingering.", "has_emoji": False},
            {
                "option": 2,
                "style": "expressive",
                "text": "Feels like Sunday dusk.",
                "has_emoji": False,
            },
            {
                "option": 3,
                "style": "conversational",
                "text": "Anyone else feel this?",
                "has_emoji": False,
            },
        ],
    }
    store.save("cand-1", "rev-1", "Some evenings stay quiet.", "English", payload)
    loaded = store.get("cand-1", "rev-1")
    assert loaded == payload
    # Background/typography regen with identical text should reuse saved captions!
    reused = store.find_by_text("cand-1", "some evenings stay quiet")
    assert reused == payload
    assert store.find_by_text("cand-1", "completely different reel text") is None
    assert "Quietly lingering." in store.recent_captions()


def test_attribution_no_required_providers() -> None:
    cases = [
        {"provider": "pixabay", "license_name": "Pixabay Content License", "creator": "Alice"},
        {"provider": "pexels", "license_name": "Pexels License", "creator": "Bob"},
        {"provider": "nasa", "license_name": "Public Domain", "creator": "NASA"},
        {"provider": "wikimedia", "license_name": "CC0 1.0", "creator": "Carol"},
        {"provider": "owner", "license_name": "Owner-created asset", "creator": "Me"},
    ]
    for bg in cases:
        res = resolve_background_credits(bg)
        assert res["status"] == "ATTRIBUTION_NOT_REQUIRED", bg
        assert res["credit_text"] == ""
        assert res["can_combine_plain"] is True


def test_attribution_text_only_license_and_missing_creator() -> None:
    ok = resolve_background_credits(
        {
            "provider": "archive",
            "source_name": "Example Archive",
            "license_name": "Attribution required (text credit)",
            "creator": "Rohan Rao",
            "mode": "photo",
        },
        transformation_lineage={"derived_render_sha256": "abc123"},
    )
    assert ok["status"] == "ATTRIBUTION_REQUIRED"
    assert ok["can_combine_plain"] is True
    assert "Rohan Rao" in ok["credit_text"]
    assert "We sincerely appreciate" in ok["credit_text"]
    assert "Visually adapted and edited for this Reel." in ok["credit_text"]

    missing = resolve_background_credits(
        {
            "provider": "archive",
            "license_name": "Attribution required (text credit)",
            "creator": "unknown",
        }
    )
    assert missing["status"] == "ATTRIBUTION_REVIEW_REQUIRED"
    assert missing["can_combine_plain"] is False


def test_attribution_cc_by_sa_preserves_required_links_and_share_alike() -> None:
    res = resolve_background_credits(
        {
            "provider": "wikimedia",
            "creator": "A. Photographer",
            "title": "Monsoon Lane",
            "source_page": "https://commons.wikimedia.org/wiki/File:Monsoon_Lane.jpg",
            "license_name": "CC BY-SA 4.0",
            "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
        },
        transformation_lineage={"derived_render_sha256": "deadbeef"},
    )
    assert res["status"] == "ATTRIBUTION_REQUIRES_LINK"
    assert res["requires_link"] is True
    assert res["share_alike"] is True
    assert res["can_combine_plain"] is False
    assert "https://commons.wikimedia.org/wiki/File:Monsoon_Lane.jpg" in res["required_links"]
    assert "https://creativecommons.org/licenses/by-sa/4.0/" in res["required_links"]
    assert "ShareAlike" in res["full_compliant_credit"]
    assert "We sincerely appreciate" in res["full_compliant_credit"]
    assert "Visually adapted and edited for this Reel." in res["full_compliant_credit"]


def test_attribution_unsplash_and_coverr_link_rules() -> None:
    unsplash = resolve_background_credits(
        {
            "provider": "unsplash",
            "creator": "Jane Doe",
            "source_page": "https://unsplash.com/@janedoe",
        }
    )
    assert unsplash["status"] == "ATTRIBUTION_REQUIRES_LINK"
    assert any("utm_source=reelstudio" in link for link in unsplash["required_links"])
    assert unsplash["can_combine_plain"] is False

    coverr_demo = resolve_background_credits(
        {"provider": "coverr", "license_name": "Coverr Free API demo tier"}
    )
    assert coverr_demo["status"] == "ATTRIBUTION_REQUIRES_LINK"
    assert "https://coverr.co" in coverr_demo["required_links"]

    coverr_web = resolve_background_credits(
        {"provider": "coverr", "license_name": "Coverr Website License"}
    )
    assert coverr_web["status"] == "ATTRIBUTION_NOT_REQUIRED"


def test_attribution_review_and_usage_not_permitted() -> None:
    assert resolve_background_credits(None)["status"] == "ATTRIBUTION_REVIEW_REQUIRED"
    assert (
        resolve_background_credits({"provider": "unknown", "license_name": ""})["status"]
        == "ATTRIBUTION_REVIEW_REQUIRED"
    )
    for bad_lic in ("CC BY-NC 4.0", "CC BY-ND 4.0", "All Rights Reserved", "Editorial use only"):
        res = resolve_background_credits({"provider": "archive", "license_name": bad_lic})
        assert res["status"] == "USAGE_NOT_PERMITTED", bad_lic
        assert res["can_combine_plain"] is False

    disallowed = resolve_background_credits(
        {"provider": "pixabay", "license_name": "Pixabay Content License"},
        transformation_lineage={"modification_permission_status": "disallowed"},
    )
    assert disallowed["status"] == "USAGE_NOT_PERMITTED"


def test_attribution_multi_asset_strictest_status_wins() -> None:
    res = resolve_background_credits(
        {"provider": "pixabay", "license_name": "Pixabay Content License"},
        additional_assets=(
            {
                "provider": "wikimedia",
                "creator": "K. Artist",
                "source_page": "https://commons.wikimedia.org/wiki/File:Test.jpg",
                "license_name": "CC BY 4.0",
            },
        ),
    )
    assert res["status"] == "ATTRIBUTION_REQUIRES_LINK"
    assert res["can_combine_plain"] is False
    assert len(res["assets"]) == 2


def test_webapp_package_returns_credits_and_honest_historical_caption_state(
    tmp_path: Path,
) -> None:
    from reelstudio.webapp import WebApplication

    folder = tmp_path / "references" / "reports" / "pipeline" / "phase19-review" / "pkg-1"
    folder.mkdir(parents=True)
    manifest = {
        "candidate_id": "cand-h1",
        "revision_id": "rev-h1",
        "session_id": "sess-h1",
        "mode": "evaluation",
        "selection_status": "evaluation_selected",
        "production_eligible": False,
        "text": "Old notebooks hold calmer versions of us.",
        "language": "English",
        "category": "nostalgia",
        "background": {
            "asset_id": "px-123",
            "provider": "pixabay",
            "creator": "PhotoUser",
            "license_name": "Pixabay Content License",
            "source_page": "https://pixabay.com/photos/123/",
        },
        "music_recommendation": {"options": []},
        "quality_assessment": {"checks": []},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    # Minimal mock avoiding full startup while testing _package directly.
    dummy_app = WebApplication.__new__(WebApplication)
    dummy_app.root = tmp_path
    dummy_app._manifest_folder = lambda _m: folder  # type: ignore[method-assign]
    pkg = dummy_app._package(manifest)
    assert pkg["background_credits"]["status"] == "ATTRIBUTION_NOT_REQUIRED"
    assert pkg["captions"]["status"] == "ready"
    assert pkg["captions"]["source"] == "reelstudio_local_trends"
    assert len(pkg["captions"]["options"]) == 3


def test_webapp_retry_captions_is_idempotent_when_already_ready(tmp_path: Path) -> None:
    from reelstudio.webapp import WebApplication

    folder = tmp_path / "references" / "reports" / "pipeline" / "phase19-review" / "pkg-2"
    folder.mkdir(parents=True)
    ready_caps = {
        "status": "ready",
        "version": CAPTION_VERSION,
        "options": [
            {"option": 1, "style": "minimal", "text": "Still resonates.", "has_emoji": False},
            {"option": 2, "style": "expressive", "text": "Quietly hit home.", "has_emoji": False},
            {"option": 3, "style": "conversational", "text": "Felt this too?", "has_emoji": False},
        ],
    }
    manifest = {
        "candidate_id": "cand-r1",
        "revision_id": "rev-r1",
        "session_id": "sess-r1",
        "text": "Peace grows quietly.",
        "language": "English",
        "category": "life",
        "captions": ready_caps,
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    dummy_app = WebApplication.__new__(WebApplication)
    dummy_app.root = tmp_path
    dummy_app.find_package = lambda _c, _r: (manifest, folder)  # type: ignore[method-assign]
    res = dummy_app.retry_captions("cand-r1", "rev-r1")
    assert res == {"captions": ready_caps, "reused": True}
