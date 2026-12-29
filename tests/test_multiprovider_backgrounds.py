"""Isolated tests for continuous fresh discovery, multi-provider engine, and permanent memory."""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from reelstudio.media.background_diagnostics import write_diagnostics_report
from reelstudio.media.background_memory import BackgroundMemory
from reelstudio.media.background_models import BackgroundCandidate, BackgroundSearch
from reelstudio.media.background_providers import ProviderPage, ProviderRequestError
from reelstudio.media.background_service import BackgroundDiscovery
from reelstudio.media.background_settings import load_background_settings
from reelstudio.media.background_similarity import fingerprint_photo
from reelstudio.media.extra_providers import (
    CoverrProvider,
    InternetArchiveProvider,
    NasaMediaProvider,
    PexelsProvider,
    UnsplashProvider,
    _normalize_archive_doc,
    _normalize_nasa_item,
)


def _write_cfg(root: Path, *, allow_reuse: bool = False, fresh_primary: bool = True) -> None:
    cfg = root / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    (cfg / "backgrounds.yaml").write_text(
        f"""
provider: pixabay
providers:
  - pixabay
  - wikimedia
  - nasa
  - archive
  - openverse
  - coverr
  - unsplash
  - pexels
search_cache_hours: 24
minimum_request_interval_seconds: 0.2
per_query_limit: 12
cooldown_reels: 100
allow_reuse_after_cooldown: {"true" if allow_reuse else "false"}
fresh_discovery_primary: {"true" if fresh_primary else "false"}
auto_discover_enabled: true
min_unused_photos: 12
min_unused_videos: 12
max_search_requests_per_run: 10
max_downloads_per_run: 6
creative_transform_enabled: true
quarantine_legacy_gallery: true
prune_unused_cache_days: 14
download:
  photo_max_mb: 25
  video_max_mb: 45
  library_max_mb: 500
  max_video_seconds: 120
  minimum_portrait_width: 1080
  minimum_portrait_height: 1920
""",
        encoding="utf-8",
    )


def _make_photo(path: Path, seed: int, size: tuple[int, int] = (1200, 2134)) -> Path:
    rng = np.random.default_rng(seed)
    w, h = size
    arr = np.zeros((h, w, 3), dtype=np.float32)
    top = rng.uniform(25, 220, 3)
    bot = rng.uniform(15, 210, 3)
    grad = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    arr += top[None, None, :] * (1.0 - grad) + bot[None, None, :] * grad
    img = Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB")
    draw = ImageDraw.Draw(img)
    for _ in range(8):
        x0 = int(rng.integers(0, w - 120))
        y0 = int(rng.integers(0, h - 120))
        x1 = int(rng.integers(x0 + 80, min(w, x0 + 480)))
        y1 = int(rng.integers(y0 + 80, min(h, y0 + 580)))
        col = tuple(int(c) for c in rng.integers(10, 245, 3))
        draw.rectangle((x0, y0, x1, y1), fill=col)
    img.save(path, format="PNG")
    return path


def test_1000_sequential_reels_1000_distinct_sources(tmp_path: Path) -> None:
    """Section 15: 1,000 sequential selections use 1,000 distinct families with zero repeats."""
    memory = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    seen_families: set[str] = set()
    providers = ("pixabay", "wikimedia", "nasa", "archive", "coverr", "unsplash", "pexels")
    for idx in range(1000):
        prov = providers[idx % len(providers)]
        aid = f"{prov}-item-{idx:04d}"
        res = memory.commit_usage(
            asset_id=aid,
            provider=prov,
            provider_asset_id=f"id-{idx}",
            source_url=f"https://example.com/{prov}/{idx}",
            media_kind="video" if idx % 2 else "photo",
            sha256=f"{idx:064x}",
            reel_id=f"reel-{idx:04d}",
        )
        assert res["duplicate"] is False
        assert res["family_id"] not in seen_families
        seen_families.add(res["family_id"])
    assert len(seen_families) == 1000
    assert memory.current_sequence() == 1000


def test_no_automatic_recycling_after_cooldown_expiry(tmp_path: Path) -> None:
    """Previously used backgrounds stay blocked by default even after >100 Reels."""
    memory = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    memory.commit_usage(
        asset_id="pixabay-orig-1",
        provider="pixabay",
        provider_asset_id="orig-1",
        source_url="https://pixabay.com/orig-1",
        media_kind="photo",
        sha256="a" * 64,
        reel_id="reel-0001",
    )
    # Advance sequence well past 100-Reel cooldown with 150 distinct assets.
    for i in range(150):
        memory.commit_usage(
            asset_id=f"nasa-fresh-{i}",
            provider="nasa",
            provider_asset_id=f"fresh-{i}",
            source_url=f"https://images.nasa.gov/details/fresh-{i}",
            media_kind="photo",
            sha256=f"{i + 1:064x}",
            reel_id=f"reel-fresh-{i}",
        )
    dec = memory.check_eligibility(
        asset_id="pixabay-orig-1",
        provider="pixabay",
        provider_asset_id="orig-1",
        source_url="https://pixabay.com/orig-1",
        sha256="a" * 64,
    )
    assert dec.reels_remaining == 0
    assert dec.eligible is False
    assert "disabled" in dec.reason.casefold() or "previously used" in dec.reason.casefold()

    # Explicitly enabling reuse unlocks it after cooldown expiry.
    reuse_mem = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=True)
    reuse_dec = reuse_mem.check_eligibility(
        asset_id="pixabay-orig-1",
        provider="pixabay",
        provider_asset_id="orig-1",
        source_url="https://pixabay.com/orig-1",
        sha256="a" * 64,
    )
    assert reuse_dec.eligible is True


def test_cross_provider_duplicate_protection(tmp_path: Path) -> None:
    """Same image, mirrored, or cropped via a different provider is blocked as same family."""
    orig = _make_photo(tmp_path / "orig.png", seed=42)
    mirrored = tmp_path / "mirror.png"
    cropped = tmp_path / "crop.png"
    with Image.open(orig) as img:
        ImageOps.mirror(img).save(mirrored)
        w, h = img.size
        img.crop((int(w * 0.08), int(h * 0.08), int(w * 0.92), int(h * 0.92))).save(cropped)

    mem = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    mem.commit_usage(
        asset_id="pixabay-42",
        provider="pixabay",
        provider_asset_id="42",
        source_url="https://pixabay.com/photos/42",
        media_kind="photo",
        fingerprint=fingerprint_photo(orig),
        reel_id="reel-42",
    )
    for idx, (prov, path) in enumerate(
        (("wikimedia", orig), ("unsplash", mirrored), ("pexels", cropped))
    ):
        dec = mem.check_eligibility(
            asset_id=f"{prov}-dup-{idx}",
            provider=prov,
            provider_asset_id=f"dup-{idx}",
            source_url=f"https://example.com/{prov}/{idx}",
            fingerprint=fingerprint_photo(path),
        )
        assert dec.eligible is False, f"Expected {prov} ({path.name}) to be blocked as duplicate"


def test_restart_and_history_deletion_preserve_memory(tmp_path: Path) -> None:
    """Deleting local cached media & reopening BackgroundMemory keeps uniqueness memory intact."""
    _write_cfg(tmp_path)
    p = _make_photo(tmp_path / "keep.png", seed=77)
    fp = fingerprint_photo(p)
    mem1 = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    mem1.commit_usage(
        asset_id="wikimedia-77",
        provider="wikimedia",
        provider_asset_id="77",
        source_url="https://commons.wikimedia.org/wiki/File:77.jpg",
        media_kind="photo",
        sha256="b" * 64,
        fingerprint=fp,
        reel_id="reel-visible-77",
    )
    p.unlink()  # simulate cache cleanup / visible Reel deletion
    mem2 = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    dec = mem2.check_eligibility(
        asset_id="wikimedia-77-redownloaded",
        provider="wikimedia",
        provider_asset_id="77",
        source_url="https://commons.wikimedia.org/wiki/File:77.jpg",
        sha256="b" * 64,
    )
    assert dec.eligible is False
    assert dec.total_uses == 1


def test_concurrent_reservation_prevents_same_asset(tmp_path: Path) -> None:
    mem = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=False)
    mem.register_family(
        asset_id="nasa-shared-1",
        provider="nasa",
        provider_asset_id="shared-1",
        media_kind="photo",
        sha256="c" * 64,
    )
    barrier = threading.Barrier(4)
    winners: list[str] = []
    lock = threading.Lock()

    def worker(i: int) -> None:
        barrier.wait()
        res = mem.reserve(
            session_id=f"sess-{i}",
            candidate_id=f"cand-{i}",
            asset_id="nasa-shared-1",
            provider="nasa",
            provider_asset_id="shared-1",
            sha256="c" * 64,
        )
        if res is not None:
            with lock:
                winners.append(f"sess-{i}")

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(winners) == 1


def test_provider_failure_triggers_alternative_provider(tmp_path: Path, monkeypatch) -> None:
    """When first provider fails or hits 429, replenish_for_queries falls back automatically."""
    _write_cfg(tmp_path)
    calls: list[str] = []

    class FailingProvider:
        name = "wikimedia"

        def available(self) -> bool:
            return True

        def search(self, request: BackgroundSearch) -> ProviderPage:
            calls.append("wikimedia")
            raise ProviderRequestError("HTTP 429", status=429, cooldown_seconds=60)

    class WorkingProvider:
        name = "nasa"

        def available(self) -> bool:
            return True

        def search(self, request: BackgroundSearch) -> ProviderPage:
            calls.append("nasa")
            cand = BackgroundCandidate(
                asset_id="nasa-sky-001",
                provider="nasa",
                provider_asset_id="sky-001",
                media_kind="photo",
                query=request.query,
                listing_url="https://images.nasa.gov/details/sky-001",
                creator="NASA",
                creator_url="",
                license_name="NASA Public Domain",
                license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",
                width=1200,
                height=2134,
                duration_seconds=None,
                tags=("sky", "twilight"),
                download_url="https://images-assets.nasa.gov/image/sky-001/sky-001~orig.jpg",
                title="Twilight sky",
                source_name="NASA",
            )
            return ProviderPage("nasa", (cand,), 1, request.page, request.per_page, {})

    def fake_download(root, cand, *, library=None, reject_near_duplicates=False):
        return cand

    monkeypatch.setattr("reelstudio.media.background_download.download_candidate", fake_download)
    disc = BackgroundDiscovery(tmp_path, providers=[FailingProvider(), WorkingProvider()])
    summary = disc.replenish_for_queries(
        queries=("twilight clouds",),
        media_kinds=("photo",),
        preferred_providers=("wikimedia", "nasa"),
    )
    assert calls == ["wikimedia", "nasa"]
    assert summary["downloaded"] == ["nasa-sky-001"]
    assert summary["downloaded_by_provider"] == {"nasa": 1}
    assert any(f["provider"] == "wikimedia" for f in summary["failures"])
    mem = BackgroundMemory(tmp_path)
    metrics = mem.provider_metrics()
    assert metrics["wikimedia"]["searches"] == 1
    assert metrics["wikimedia"]["search_ok"] == 0
    assert metrics["nasa"]["search_ok"] == 1
    assert metrics["nasa"]["download_ok"] == 1


def test_prune_disposable_downloads_keeps_used_accepted_and_fingerprints(tmp_path: Path) -> None:
    """Pruning expires only old unused unaccepted unreserved downloads and keeps fingerprints."""
    old_unused = tmp_path / "old_unused.mp4"
    used_file = tmp_path / "used.mp4"
    accepted_file = tmp_path / "accepted.mp4"
    for p, sz in ((old_unused, 2000), (used_file, 2000), (accepted_file, 2000)):
        p.write_bytes(b"x" * sz)
    old_ts = (datetime.now(UTC) - timedelta(days=30)).timestamp()
    os.utime(old_unused, (old_ts, old_ts))
    os.utime(used_file, (old_ts, old_ts))
    os.utime(accepted_file, (old_ts, old_ts))

    mem = BackgroundMemory(tmp_path)
    mem.register_family(
        asset_id="old-unused",
        provider="pixabay",
        provider_asset_id="old-unused",
        media_kind="video",
        sha256="1" * 64,
    )
    mem.commit_usage(
        asset_id="used-1",
        provider="pixabay",
        provider_asset_id="used-1",
        media_kind="video",
        sha256="2" * 64,
        reel_id="reel-used-1",
    )
    assets = [
        SimpleNamespace(asset_id="old-unused", file_path=str(old_unused), review_status="pending"),
        SimpleNamespace(asset_id="used-1", file_path=str(used_file), review_status="pending"),
        SimpleNamespace(
            asset_id="accepted-1", file_path=str(accepted_file), review_status="accepted"
        ),
    ]
    res = mem.prune_disposable_downloads(
        downloaded_assets=assets, max_library_bytes=4500, max_age_days=14
    )
    assert res["pruned"] == ["old-unused"]
    assert not old_unused.exists()
    assert used_file.exists()
    assert accepted_file.exists()
    # Family record in SQLite remains preserved!
    assert mem.lookup_family(asset_id="old-unused", provider="pixabay", sha256="1" * 64) is not None


def test_new_provider_normalizers(tmp_path: Path, monkeypatch) -> None:
    req_photo = BackgroundSearch(query="morning sky", media_kind="photo", per_page=5)
    req_video = BackgroundSearch(query="rain street", media_kind="video", per_page=5)

    # NASA photo normalizer
    nasa_item = {
        "data": [
            {
                "nasa_id": "KSC-123",
                "title": "Morning Clouds Over Horizon",
                "center": "KSC",
                "keywords": ["clouds", "morning"],
            }
        ],
        "links": [
            {
                "rel": "canonical",
                "render": "image",
                "href": "https://images-assets.nasa.gov/image/KSC-123/KSC-123~orig.jpg",
            }
        ],
    }
    nasa_cand = _normalize_nasa_item(nasa_item, req_photo)
    assert nasa_cand is not None
    assert nasa_cand.provider == "nasa"
    assert nasa_cand.download_url.startswith("https://images-assets.nasa.gov/")

    # Internet Archive strictly rejects -nc/-nd and meeting titles
    bad_lic = _normalize_archive_doc(
        {
            "identifier": "bad1",
            "title": "Evening rain walk",
            "licenseurl": "https://creativecommons.org/licenses/by-nc-nd/4.0/",
        },
        req_video,
    )
    bad_title = _normalize_archive_doc(
        {
            "identifier": "bad2",
            "title": "City Council Meeting 2024",
            "licenseurl": "https://creativecommons.org/publicdomain/zero/1.0/",
        },
        req_video,
    )
    assert bad_lic is None
    assert bad_title is None

    # Coverr skips sponsored partner clips
    def fake_fetch_coverr(req, prov, timeout, max_bytes):
        return (
            {
                "total": 2,
                "hits": [
                    {
                        "id": "prem1",
                        "is_premium": True,
                        "urls": {"mp4": "https://coverr.co/prem.mp4"},
                    },
                    {
                        "id": "free1",
                        "title": "Quiet Rain Window",
                        "is_vertical": True,
                        "aspect_ratio": "9:16",
                        "is_ai_generated": False,
                        "max_width": 1080,
                        "max_height": 1920,
                        "duration": 12.5,
                        "tags": ["rain", "window"],
                        "urls": {"mp4_download": "https://coverr.co/free1.mp4"},
                    },
                    {
                        "id": "ai1",
                        "title": "AI Generated City",
                        "is_vertical": True,
                        "is_ai_generated": True,
                        "max_width": 1080,
                        "max_height": 1920,
                        "urls": {"mp4_download": "https://coverr.co/ai1.mp4"},
                    },
                ],
            },
            {},
        )

    monkeypatch.setattr("reelstudio.media.extra_providers._fetch_json", fake_fetch_coverr)
    cov_page = CoverrProvider(tmp_path, api_key="test-key").search(req_video)
    assert [c.asset_id for c in cov_page.candidates] == ["coverr-free1"]

    # Unsplash sets UTM + download_location + ephemeral_only
    def fake_fetch_unsplash(req, prov, timeout, max_bytes):
        return (
            {
                "total": 1,
                "results": [
                    {
                        "id": "u123",
                        "width": 2000,
                        "height": 3000,
                        "alt_description": "sunlight through bedroom curtains",
                        "urls": {"raw": "https://images.unsplash.com/photo-1?ixid=1"},
                        "links": {
                            "html": "https://unsplash.com/photos/u123",
                            "download_location": "https://api.unsplash.com/photos/u123/download",
                        },
                        "user": {
                            "name": "Asha Rao",
                            "links": {"html": "https://unsplash.com/@asha"},
                        },
                    }
                ],
            },
            {},
        )

    monkeypatch.setattr("reelstudio.media.extra_providers._fetch_json", fake_fetch_unsplash)
    u_page = UnsplashProvider(tmp_path, api_key="test-key").search(req_photo)
    assert len(u_page.candidates) == 1
    assert u_page.candidates[0].technical["ephemeral_only"] is True
    assert "utm_source=ReelStudio" in u_page.candidates[0].listing_url
    assert (
        u_page.candidates[0]
        .technical["unsplash_download_location"]
        .startswith("https://api.unsplash.com/")
    )

    # Pexels adapter normalizes photo/video cleanly
    def fake_fetch_pexels(req, prov, timeout, max_bytes):
        return (
            {
                "total_results": 1,
                "videos": [
                    {
                        "id": 999,
                        "url": "https://www.pexels.com/video/999/",
                        "duration": 10,
                        "user": {"name": "Dev", "url": "https://www.pexels.com/@dev"},
                        "video_files": [
                            {
                                "file_type": "video/mp4",
                                "width": 1080,
                                "height": 1920,
                                "link": "https://videos.pexels.com/999.mp4",
                            }
                        ],
                    }
                ],
            },
            {},
        )

    monkeypatch.setattr("reelstudio.media.extra_providers._fetch_json", fake_fetch_pexels)
    px_page = PexelsProvider(tmp_path, api_key="test-key").search(req_video)
    assert [c.asset_id for c in px_page.candidates] == ["pexels-999"]
    assert NasaMediaProvider(tmp_path).available() is True
    assert InternetArchiveProvider(tmp_path).available() is True


def test_diagnostics_report_never_leaks_secrets(tmp_path: Path) -> None:
    _write_cfg(tmp_path)
    secret = "SUPER_SECRET_TOKEN_XYZ_987654"
    (tmp_path / ".env.local").write_text(f"PIXABAY_API_KEY={secret}\n", encoding="utf-8")
    settings = load_background_settings(tmp_path)
    assert settings.allow_reuse_after_cooldown is False
    assert settings.fresh_discovery_primary is True
    json_path, html_path = write_diagnostics_report(tmp_path)
    jtext = json_path.read_text(encoding="utf-8")
    htext = html_path.read_text(encoding="utf-8")
    assert secret not in jtext
    assert secret not in htext
    parsed = json.loads(jtext)
    assert len(parsed["providers"]) == 8
    px = next(p for p in parsed["providers"] if p["name"] == "pixabay")
    assert px["credential_configured"] is True
    cov = next(p for p in parsed["providers"] if p["name"] == "coverr")
    assert cov["credential_configured"] is False
    assert time.time() > 0


def test_aesthetic_candidate_scoring_prefers_moody_portrait() -> None:
    from reelstudio.media.background_service import _aesthetic_candidate_score

    moody = BackgroundCandidate(
        asset_id="unsplash-moody",
        provider="unsplash",
        provider_asset_id="moody",
        media_kind="photo",
        query="rainy window",
        listing_url="https://unsplash.com/photos/moody",
        creator="Asha",
        creator_url="",
        license_name="Unsplash License",
        license_url="https://unsplash.com/license",
        width=1600,
        height=2400,
        duration_seconds=None,
        tags=("rain", "window", "morning", "light", "quiet"),
        download_url="https://images.unsplash.com/photo-1",
        title="Morning rain on quiet window",
        source_name="Unsplash",
        technical={"likes": 450},
    )
    corporate = BackgroundCandidate(
        asset_id="other-corp",
        provider="wikimedia",
        provider_asset_id="corp",
        media_kind="photo",
        query="office",
        listing_url="https://commons.wikimedia.org/wiki/File:corp.jpg",
        creator="Corp",
        creator_url="",
        license_name="CC0",
        license_url="https://creativecommons.org/publicdomain/zero/1.0/",
        width=1920,
        height=1080,
        duration_seconds=None,
        tags=("corporate", "office", "meeting", "handshake"),
        download_url="https://upload.wikimedia.org/corp.jpg",
        title="Corporate business meeting chart",
        source_name="Wikimedia",
    )
    assert _aesthetic_candidate_score(moody) > _aesthetic_candidate_score(corporate) + 4.0


def test_select_background_uses_width_height_not_dimensions(tmp_path: Path, monkeypatch) -> None:
    """Regression test: BackgroundCandidate has .width/.height, never .dimensions."""
    from reelstudio.direction.engine import CreativeDirectionEngine

    fake_file = _make_photo(tmp_path / "bg.png", seed=123)
    cand = BackgroundCandidate(
        asset_id="unsplash-123",
        provider="unsplash",
        provider_asset_id="123",
        media_kind="photo",
        query="rainy window morning",
        listing_url="https://unsplash.com/photos/123",
        creator="Asha",
        creator_url="",
        license_name="Unsplash License",
        license_url="https://unsplash.com/license",
        width=1600,
        height=2400,
        duration_seconds=None,
        tags=("rain", "window", "morning", "alone", "sad", "heartbreak"),
        download_url="https://images.unsplash.com/photo-123",
        file_path=str(fake_file),
        sha256="d" * 64,
        review_status="pending",
        title="Rainy window morning light",
        source_name="Unsplash",
    )
    director = CreativeDirectionEngine(tmp_path)
    monkeypatch.setattr(director, "_local_assets", lambda **kwargs: [cand])
    mode, chosen, score, _reason = director._select_background(
        {
            "candidate_id": "cand-123",
            "display_text": "Baarish wali khidki aur khaamoshi.",
            "primary_category": "heartbreak",
            "emotional_tone": "reflective",
        },
        mode="static_photo",
        asset_id=None,
    )
    assert mode == "static_photo"
    assert chosen is not None
    assert chosen.asset_id == "unsplash-123"
    assert score > 0
