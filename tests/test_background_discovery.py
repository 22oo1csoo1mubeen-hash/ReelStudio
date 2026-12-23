from __future__ import annotations

import json
import urllib.error
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import format_datetime
from pathlib import Path
from unittest.mock import Mock

import pytest
from PIL import Image

from reelstudio.media.background_download import (
    BackgroundProviderError,
    _require_crop_resolution,
    _validate_photo,
    _validate_pixabay_url,
    download_candidate,
)
from reelstudio.media.background_gallery import write_background_gallery
from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.media.background_models import (
    BackgroundBrief,
    BackgroundCandidate,
    BackgroundError,
    BackgroundSearch,
)
from reelstudio.media.background_providers import (
    OpenverseProvider,
    PixabayProvider,
    ProviderRequestError,
    _normalize_openverse_image,
    _retry_delay,
)
from reelstudio.media.background_queries import build_search_queries
from reelstudio.media.background_service import (
    BackgroundDiscovery,
    _matches_essential_subject,
    portrait_crop_resolution,
    score_candidate,
)


def _photo_candidate(**overrides: object) -> BackgroundCandidate:
    values: dict[str, object] = {
        "asset_id": "pixabay-1",
        "provider": "pixabay",
        "provider_asset_id": "1",
        "media_kind": "photo",
        "query": "friends laughing candid",
        "listing_url": "https://pixabay.com/photos/sample-1/",
        "creator": "creator",
        "creator_url": "https://pixabay.com/users/creator-1/",
        "license_name": "Pixabay Content License",
        "license_url": "https://pixabay.com/service/license-summary/",
        "width": 1440,
        "height": 1920,
        "duration_seconds": None,
        "tags": ("friends", "laughing", "candid"),
        "download_url": "https://cdn.pixabay.com/photo/sample.jpg",
    }
    values.update(overrides)
    return BackgroundCandidate(**values)  # type: ignore[arg-type]


def _write_settings(root: Path) -> None:
    config = root / "config"
    config.mkdir(parents=True, exist_ok=True)
    (config / "backgrounds.yaml").write_text(
        "provider: pixabay\n"
        "search_cache_hours: 24\n"
        "minimum_request_interval_seconds: 1.0\n"
        "per_query_limit: 12\n"
        "download:\n"
        "  photo_max_mb: 25\n"
        "  video_max_mb: 45\n"
        "  library_max_mb: 600\n"
        "  max_video_seconds: 120\n"
        "  minimum_portrait_width: 1080\n"
        "  minimum_portrait_height: 1920\n",
        encoding="utf-8",
    )


def test_queries_use_short_visual_concepts_not_full_on_screen_text() -> None:
    quote = "My friends and I are planning a trip with absolutely no money and no permission."
    queries = build_search_queries(
        BackgroundBrief(category="humor", emotional_tone="playful", text=quote)
    )
    assert queries
    assert all(len(query) <= 100 for query in queries)
    assert quote not in queries
    assert all("candid real life" not in query for query in queries)


def test_explicit_concept_wins_over_verbatim_text_and_is_bounded() -> None:
    brief = BackgroundBrief(
        text="Imagine having so much to say to someone you do not talk to anymore.",
        concept="quiet rainy street with a solitary walk",
        category="heartbreak",
    )
    queries = build_search_queries(brief, limit=3)
    assert all("Imagine having so much to say" not in item for item in queries)
    assert "quiet rainy street with a solitary walk" in queries[0]
    assert len(queries) == 1


def test_queries_preserve_required_subject_and_keep_aesthetic_as_soft_modifier() -> None:
    queries = build_search_queries(
        BackgroundBrief(
            essential_subjects=("train window",),
            aesthetic_preferences=("warm natural light",),
            emotional_tone="nostalgic",
        )
    )
    assert queries[0].startswith("train window")
    assert "warm natural light" in queries[0]
    assert len(queries) == 1


def test_pixabay_photo_response_normalization_and_canonical_provenance(tmp_path: Path) -> None:
    _write_settings(tmp_path)
    payload = {
        "totalHits": 1,
        "hits": [
            {
                "id": 44,
                "pageURL": "https://pixabay.com/photos/quiet-street-44/",
                "imageWidth": 4000,
                "imageHeight": 3000,
                "largeImageURL": "https://pixabay.com/get/example_1280.jpg",
                "imageSize": 8000000,
                "tags": "street, evening, candid",
                "user": "sample author",
                "user_id": 7,
                "previewURL": "https://cdn.pixabay.com/photo/example_150.jpg",
            }
        ],
    }
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.read.return_value = json.dumps(payload).encode()
    headers = Message()
    headers.add_header("X-RateLimit-Limit", "100")
    headers.add_header("X-RateLimit-Remaining", "99")
    response.headers = headers
    monkeypatcher = pytest.MonkeyPatch()
    monkeypatcher.setattr("urllib.request.urlopen", lambda *args, **kwargs: response)
    page = PixabayProvider(tmp_path, api_key="hidden-test-key").search(
        BackgroundSearch("quiet street", "photo", per_page=3)
    )
    monkeypatcher.undo()
    item = page.candidates[0]
    assert (item.width, item.height) == (1280, 960)
    assert item.listing_url.startswith("https://pixabay.com/photos/")
    assert item.license_url == "https://pixabay.com/service/license-summary/"
    assert page.rate_limit["x-ratelimit-remaining"] == "99"


def test_pixabay_video_uses_highest_available_stream_within_download_cap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_settings(tmp_path)
    payload = {
        "totalHits": 1,
        "hits": [
            {
                "id": 90,
                "pageURL": "https://pixabay.com/videos/id-90/",
                "duration": 12,
                "tags": "friendship travel",
                "user": "creator",
                "user_id": 8,
                "videos": {
                    "medium": {
                        "url": "https://cdn.pixabay.com/video/medium.mp4",
                        "width": 1920,
                        "height": 1080,
                        "size": 5_000_000,
                    },
                    "large": {
                        "url": "https://cdn.pixabay.com/video/large.mp4",
                        "width": 3840,
                        "height": 2160,
                        "size": 25_000_000,
                    },
                    "oversized": {
                        "url": "https://cdn.pixabay.com/video/oversized.mp4",
                        "width": 4096,
                        "height": 2160,
                        "size": 60_000_000,
                    },
                },
            }
        ],
    }
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.read.return_value = json.dumps(payload).encode()
    headers = Message()
    response.headers = headers
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: response)
    page = PixabayProvider(tmp_path, api_key="test-key").search(
        BackgroundSearch("friends walking", "video", per_page=3)
    )
    assert (page.candidates[0].width, page.candidates[0].height) == (3840, 2160)
    assert page.candidates[0].source_bytes == 25_000_000


def test_openverse_normalization_preserves_cc0_provenance_and_dimensions() -> None:
    item = {
        "id": "asset-id",
        "title": "Rain Window",
        "foreign_landing_url": "https://stocksnap.io/photo/rain-window-id",
        "url": "https://cdn.stocksnap.io/images/rain-window.jpg",
        "thumbnail": "https://api.openverse.org/v1/images/asset-id/thumb/",
        "creator": "Photographer",
        "creator_url": "https://example.org/creator",
        "license": "cc0",
        "license_version": "1.0",
        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
        "source": "stocksnap",
        "category": "photograph",
        "width": 2883,
        "height": 1922,
        "mature": False,
        "tags": [{"name": "rain"}, {"name": "window"}],
    }
    result = _normalize_openverse_image(item, BackgroundSearch("rain window", "photo"))
    assert result is not None
    assert result.provider == "openverse"
    assert result.source_name == "stocksnap"
    assert (result.width, result.height) == (2883, 1922)
    assert result.license_name == "CC0 1.0"
    assert result.listing_url == item["foreign_landing_url"]


def test_openverse_provider_uses_authenticated_safe_metadata_filters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = {
        "result_count": 1,
        "results": [
            {
                "id": "asset-id",
                "title": "Rain Window",
                "foreign_landing_url": "https://stocksnap.io/photo/rain-window-id",
                "url": "https://cdn.stocksnap.io/images/rain-window.jpg",
                "license": "cc0",
                "license_version": "1.0",
                "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "source": "stocksnap",
                "category": "photograph",
                "width": 2883,
                "height": 1922,
                "tags": [{"name": "rain"}, {"name": "window"}],
            }
        ],
    }
    response = Mock()
    response.__enter__ = Mock(return_value=response)
    response.__exit__ = Mock(return_value=False)
    response.read.return_value = json.dumps(payload).encode()
    headers = Message()
    headers.add_header("X-RateLimit-Available-Anon-Search", "8")
    response.headers = headers
    monkeypatch.setattr("urllib.request.urlopen", lambda *args, **kwargs: response)
    page = OpenverseProvider(tmp_path).search(BackgroundSearch("rain window", "photo", 1, 8))
    assert len(page.candidates) == 1
    assert page.candidates[0].asset_id == "openverse-asset-id"
    assert page.rate_limit["x-ratelimit-available-anon-search"] == "8"


def test_openverse_normalization_rejects_unverified_noncommercial_license() -> None:
    item = {
        "id": "asset-id",
        "foreign_landing_url": "https://example.org/photo",
        "url": "https://example.org/photo.jpg",
        "license": "nc",
        "width": 3000,
        "height": 2000,
    }
    assert _normalize_openverse_image(item, BackgroundSearch("photo", "photo")) is None


def test_provider_errors_do_not_include_the_api_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_settings(tmp_path)

    def fail(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise urllib.error.HTTPError(
            "https://pixabay.com/api/?key=secret", 429, "limited", {"Retry-After": "60"}, None
        )

    monkeypatch.setattr("urllib.request.urlopen", fail)
    with pytest.raises(ProviderRequestError) as error:
        PixabayProvider(tmp_path, api_key="secret").search(
            BackgroundSearch("street", "photo", per_page=3)
        )
    assert error.value.status == 429
    assert error.value.cooldown_seconds == 60
    assert error.value.rate_headers == {"retry-after": "60"}
    assert "secret" not in str(error.value)


def test_retry_after_supports_http_date_and_caps_cooldown() -> None:
    near_future = format_datetime(datetime.now(UTC) + timedelta(seconds=120), usegmt=True)
    delay = _retry_delay({"retry-after": near_future}, 429)
    assert 1 <= delay <= 120
    assert _retry_delay({"retry-after": "7200"}, 429) == 7200
    assert _retry_delay({"retry-after": "172800"}, 429) == 86400
    assert _retry_delay({}, 429) == 60


def test_cache_expires_after_24_hours_and_round_trips_candidate(tmp_path: Path) -> None:
    library = BackgroundLibrary(tmp_path)
    request = BackgroundSearch("friends outdoors", "photo", per_page=3)
    candidate = _photo_candidate()
    library.save_search(request, (candidate,))
    cached = library.get_search(request)
    assert cached is not None and cached[0].asset_id == candidate.asset_id
    with library.connect() as db:
        db.execute("UPDATE background_search_cache SET expires_at='2000-01-01T00:00:00+00:00'")
    assert library.get_search(request) is None


def test_search_cache_keys_include_provider(tmp_path: Path) -> None:
    library = BackgroundLibrary(tmp_path)
    request = BackgroundSearch("rain window", "photo", per_page=3)
    library.save_search(request, (_photo_candidate(),), provider="pixabay")
    assert library.get_search(request, provider="pixabay") is not None
    assert library.get_search(request, provider="openverse") is None


def test_provider_failure_persists_cooldown_and_event(tmp_path: Path) -> None:
    class FailingProvider:
        name = "pixabay"

        def available(self) -> bool:
            return True

        def search(self, request: BackgroundSearch):
            raise ProviderRequestError("HTTP 429; cooldown=60s", status=429, cooldown_seconds=60)

    _write_settings(tmp_path)
    discovery = BackgroundDiscovery(tmp_path, [FailingProvider()])
    with pytest.raises(ProviderRequestError):
        discovery.search(BackgroundSearch("friends", "photo", per_page=3))
    assert discovery.library.cooldown_remaining("pixabay") > 0
    event = discovery.library.provider_events()[0]
    assert event["http_status"] == 429
    assert event["query"] == "friends"


def test_portrait_crop_resolution_accounts_for_landscape_crop() -> None:
    assert portrait_crop_resolution(1920, 1080) == (607, 1080)
    assert portrait_crop_resolution(1080, 1920) == (1080, 1920)
    assert portrait_crop_resolution(6000, 4000) == (2250, 4000)


def test_download_crop_gate_rejects_sources_that_require_upscaling() -> None:
    with pytest.raises(BackgroundError, match="would need upscaling"):
        _require_crop_resolution(
            {"portrait_crop_width": 607, "portrait_crop_height": 1080}, 1080, 1920
        )


def test_scoring_is_explainable_and_does_not_claim_subject_detection() -> None:
    candidate = _photo_candidate()
    brief = BackgroundBrief(
        category="friendship", concept="friends laughing", emotional_tone="playful"
    )
    result = score_candidate(candidate, brief, ("evening street",))
    assert result.suitability_score > 0
    assert any("provider title/tags" in reason.casefold() for reason in result.suitability_reasons)
    assert any("negative space" in warning.casefold() for warning in result.warnings)
    assert "subject detection" not in " ".join(result.suitability_reasons).casefold()


def test_essential_subjects_are_hard_metadata_gates_and_preferences_are_not() -> None:
    candidate = _photo_candidate(
        title="Friends laughing together",
        tags=("friend", "laughing", "outdoors"),
    )
    brief = BackgroundBrief(
        essential_subjects=("friends laughing",),
        aesthetic_preferences=("warm natural light",),
    )
    assert _matches_essential_subject(candidate, brief)
    unrelated = _photo_candidate(title="Mountain landscape", tags=("mountain", "clouds"))
    assert not _matches_essential_subject(unrelated, brief)
    assert _matches_essential_subject(unrelated, BackgroundBrief(aesthetic_preferences=("warm",)))


@pytest.mark.parametrize(
    ("required", "title", "tags"),
    [
        ("friends laughing", "People sharing laughter", ("companions", "group")),
        ("café window", "Coffee shop window", ("rainy", "city")),
        ("train travel", "Railway trip", ("locomotive", "travel")),
        ("rainy city street", "Urban road in rain", ("drizzle", "reflection")),
        ("river walk", "Strolling beside the waterfront", ()),
    ],
)
def test_essential_subject_matching_accepts_normalized_synonyms_and_token_combinations(
    required: str, title: str, tags: tuple[str, ...]
) -> None:
    candidate = _photo_candidate(title=title, tags=tags)
    assert _matches_essential_subject(candidate, BackgroundBrief(essential_subjects=(required,)))


def test_essential_subject_synonyms_do_not_accept_missing_required_concepts() -> None:
    candidate = _photo_candidate(title="Friends by a rainy window", tags=("friendship", "rain"))
    assert not _matches_essential_subject(
        candidate, BackgroundBrief(essential_subjects=("friends laughing",))
    )


def test_gallery_groups_candidate_rejections_and_provider_limit_diagnostics(tmp_path: Path) -> None:
    path = write_background_gallery(
        tmp_path,
        [],
        rejected=[
            {"asset_id": "pixabay-4", "query": "friends laughing", "reason": "subject mismatch"}
        ],
        provider_events=[
            {
                "provider": "openverse",
                "created_at": "2026-12-23T00:00:00+00:00",
                "query": "rain window",
                "http_status": 429,
                "message": "cooldown=120s",
                "rate_headers": {"retry-after": "120"},
            },
            {
                "provider": "pixabay",
                "created_at": "2026-12-23T00:01:00+00:00",
                "query": "city street",
                "http_status": 503,
                "message": "provider unavailable",
                "rate_headers": {},
            },
        ],
    )
    report = json.loads(path.with_name("report.json").read_text(encoding="utf-8"))
    page = path.read_text(encoding="utf-8")
    assert len(report["candidate_rejections"]) == 1
    assert len(report["rate_limit_events"]) == 1
    assert report["rate_limit_events"][0]["rate_headers"] == {"retry-after": "120"}
    assert len(report["provider_failures"]) == 2
    assert "Automated candidate rejections" in page
    assert "Provider rate-limit events" in page
    assert "Other provider failures" in page
    assert "not visual confirmation" in page


def test_download_url_domain_allowlist_rejects_arbitrary_hosts() -> None:
    _validate_pixabay_url("https://cdn.pixabay.com/photo/sample.jpg")
    with pytest.raises(BackgroundError):
        _validate_pixabay_url("https://example.invalid/sample.jpg")
    with pytest.raises(BackgroundError):
        _validate_pixabay_url("http://pixabay.com/get/sample.jpg")


def test_photo_validator_rejects_corrupt_image_and_reports_actual_dimensions(
    tmp_path: Path,
) -> None:
    path = tmp_path / "valid.png"
    Image.new("RGB", (1080, 1920), color=(40, 60, 80)).save(path)
    extension, technical, warnings = _validate_photo(path, "image/png")
    assert extension == ".png"
    assert (technical["width"], technical["height"]) == (1080, 1920)
    assert warnings == ()
    path.write_bytes(b"not an image")
    with pytest.raises(BackgroundError, match="corrupt or unsupported"):
        _validate_photo(path, "image/jpeg")


def test_download_rejects_untrusted_url_before_network_or_write(tmp_path: Path) -> None:
    candidate = _photo_candidate(download_url="https://example.invalid/photo.jpg")
    with pytest.raises(BackgroundError, match="allowlist"):
        download_candidate(tmp_path, candidate)
    assert not (tmp_path / "assets" / "backgrounds").exists()


def test_download_429_persists_diagnostics_and_provider_cooldown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write_settings(tmp_path)

    class FailedOpener:
        def open(self, request, timeout):  # type: ignore[no-untyped-def]
            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "limited",
                {"Retry-After": "120", "X-RateLimit-Remaining": "0"},
                None,
            )

    monkeypatch.setattr("urllib.request.build_opener", lambda *handlers: FailedOpener())
    library = BackgroundLibrary(tmp_path)
    with pytest.raises(BackgroundProviderError) as error:
        download_candidate(tmp_path, _photo_candidate(), library=library)
    assert error.value.status == 429
    assert error.value.cooldown_seconds == 120
    assert library.cooldown_remaining("pixabay") > 0
    event = library.provider_events()[0]
    assert event["http_status"] == 429
    assert event["request_kind"] == "download:photo"
    assert event["rate_headers"] == {"retry-after": "120", "x-ratelimit-remaining": "0"}


def test_accepted_candidate_requires_technical_file_hash_and_license(tmp_path: Path) -> None:
    library = BackgroundLibrary(tmp_path)
    candidate = _photo_candidate(
        sha256="a" * 64,
        file_path=str(tmp_path / "photo.jpg"),
        technical={"valid": True},
    )
    candidate_path = Path(candidate.file_path or "")
    candidate_path.write_bytes(b"synthetic test artifact")
    library.save_candidates([candidate])
    accepted = library.mark_review(candidate.asset_id, "accepted")
    assert accepted.production_eligible
    library.record_usage(candidate.asset_id, "local-test-reel")
    assert library.usage_history(candidate.asset_id)[0]["usage_type"] == "final_reel"
    rejected = library.mark_review(candidate.asset_id, "rejected")
    assert not rejected.production_eligible


def test_rediscovery_preserves_download_and_owner_review_state(tmp_path: Path) -> None:
    library = BackgroundLibrary(tmp_path)
    file_path = tmp_path / "kept.jpg"
    file_path.write_bytes(b"synthetic")
    saved = _photo_candidate(
        file_path=str(file_path),
        sha256="f" * 64,
        downloaded_at="2026-12-23T10:00:00+00:00",
        technical={"valid": True},
        review_status="accepted",
    )
    library.save_candidates([saved])
    rediscovered = _photo_candidate(suitability_score=0.8, review_status="discovered")
    library.save_candidates([rediscovered])
    current = library.get(saved.asset_id)
    assert current is not None
    assert current.file_path == str(file_path)
    assert current.sha256 == "f" * 64
    assert current.review_status == "accepted"
    assert current.production_eligible


def test_resolved_download_clears_stale_rejection_without_removing_other_history(
    tmp_path: Path,
) -> None:
    library = BackgroundLibrary(tmp_path)
    library.record_rejection("pixabay-1", "query", "old download attempt failed")
    library.record_rejection("pixabay-2", "query", "visual exclusion")
    library.clear_rejections("pixabay-1")
    assert [item["asset_id"] for item in library.rejections()] == ["pixabay-2"]
