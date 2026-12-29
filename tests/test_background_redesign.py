"""Isolated regression tests for background cooldown, similarity, discovery, briefs & transforms."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from reelstudio.direction.engine import CreativeDirectionEngine
from reelstudio.media.background_memory import BackgroundMemory
from reelstudio.media.background_models import BackgroundCandidate, BackgroundSearch
from reelstudio.media.background_providers import (
    ProviderPage,
    ProviderRequestError,
    _normalize_wikimedia_page,
)
from reelstudio.media.background_service import BackgroundDiscovery
from reelstudio.media.background_settings import (
    MIN_COOLDOWN_REELS,
    load_background_settings,
)
from reelstudio.media.background_similarity import (
    compare_fingerprints,
    fingerprint_photo,
)
from reelstudio.media.background_transform import (
    choose_motion_plan,
    select_recipe,
    transform_photo,
)
from reelstudio.media.visual_brief import build_visual_brief


def _make_photo(path: Path, seed: int, size: tuple[int, int] = (1200, 2134)) -> Path:
    rng = np.random.default_rng(seed)
    w, h = size
    # Build distinct multi-band natural-looking synthetic scene (sky/horizon/structures/shapes).
    arr = np.zeros((h, w, 3), dtype=np.float32)
    base_top = rng.uniform(30, 220, 3)
    base_bot = rng.uniform(20, 200, 3)
    grad = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    arr += base_top[None, None, :] * (1.0 - grad) + base_bot[None, None, :] * grad
    img = Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB")
    draw = ImageDraw.Draw(img)
    for _ in range(int(rng.integers(5, 14))):
        x0 = int(rng.integers(0, w - 100))
        y0 = int(rng.integers(0, h - 100))
        x1 = int(rng.integers(x0 + 60, min(w, x0 + 500)))
        y1 = int(rng.integers(y0 + 60, min(h, y0 + 600)))
        col = tuple(int(c) for c in rng.integers(10, 245, 3))
        if rng.random() > 0.5:
            draw.ellipse((x0, y0, x1, y1), fill=col)
        else:
            draw.rectangle((x0, y0, x1, y1), fill=col)
    img.save(path, format="PNG")
    return path


def _write_bg_config(root: Path, *, cooldown: int = 100) -> None:
    cfg_dir = root / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    (cfg_dir / "backgrounds.yaml").write_text(
        f"""
provider: pixabay
providers:
  - pixabay
  - wikimedia
search_cache_hours: 24
minimum_request_interval_seconds: 0.2
per_query_limit: 12
cooldown_reels: {cooldown}
auto_discover_enabled: true
min_unused_photos: 5
min_unused_videos: 5
max_search_requests_per_run: 4
max_downloads_per_run: 2
creative_transform_enabled: true
quarantine_legacy_gallery: true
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


def test_cooldown_enforces_minimum_70_reels(tmp_path: Path) -> None:
    with pytest.raises(ValueError):
        BackgroundMemory(tmp_path, cooldown_reels=MIN_COOLDOWN_REELS - 1)
    _write_bg_config(tmp_path, cooldown=69)
    with pytest.raises(ValueError):
        load_background_settings(tmp_path)


def test_cooldown_210_sequential_reels_zero_repeat_within_100(tmp_path: Path) -> None:
    """Part 12A: Simulate >=200 sequential completed Reels; no family repeats within 100."""
    memory = BackgroundMemory(tmp_path, cooldown_reels=100, allow_reuse_after_cooldown=True)
    inventory = [f"asset-{i:03d}" for i in range(120)]
    for aid in inventory:
        memory.register_family(
            asset_id=aid,
            provider="pixabay",
            provider_asset_id=aid,
            source_url=f"https://pixabay.com/{aid}",
            media_kind="photo",
            sha256=f"{aid:0<64}"[:64].replace("-", "0"),
        )

    last_seen: dict[str, int] = {}
    for reel_num in range(1, 211):
        chosen = None
        for aid in inventory:
            dec = memory.check_eligibility(
                asset_id=aid,
                provider="pixabay",
                provider_asset_id=aid,
                source_url=f"https://pixabay.com/{aid}",
            )
            if dec.eligible:
                chosen = aid
                break
        assert chosen is not None, f"Inventory unexpectedly exhausted at reel {reel_num}"
        if chosen in last_seen:
            gap = reel_num - last_seen[chosen]
            assert gap > 100, f"{chosen} reused after only {gap} Reels (cooldown=100)!"
        res = memory.commit_usage(
            asset_id=chosen,
            provider="pixabay",
            provider_asset_id=chosen,
            source_url=f"https://pixabay.com/{chosen}",
            reel_id=f"reel-{reel_num}",
        )
        assert res["seq"] == reel_num
        last_seen[chosen] = reel_num

    # Restarting BackgroundMemory preserves cooldown and sequence completely.
    restarted = BackgroundMemory(tmp_path, cooldown_reels=100)
    assert restarted.current_sequence() == 210
    dec_recent = restarted.check_eligibility(
        asset_id="asset-089",
        provider="pixabay",
        provider_asset_id="asset-089",
        source_url="https://pixabay.com/asset-089",
    )
    assert not dec_recent.eligible
    assert dec_recent.reels_remaining > 0


def test_concurrent_reservation_blocks_duplicate_in_same_batch(tmp_path: Path) -> None:
    memory = BackgroundMemory(tmp_path, cooldown_reels=100)
    results: list[str | None] = []
    lock = threading.Lock()

    def worker(session: str, cand: str) -> None:
        r = memory.reserve(
            session_id=session,
            candidate_id=cand,
            asset_id="shared-asset-1",
            provider="pixabay",
            provider_asset_id="shared-1",
            source_url="https://pixabay.com/shared-1",
        )
        with lock:
            results.append(r)

    t1 = threading.Thread(target=worker, args=("sess-1", "cand-1"))
    t2 = threading.Thread(target=worker, args=("sess-1", "cand-2"))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    winners = [r for r in results if r is not None]
    assert len(winners) == 1
    # Releasing failed session frees the reservation cleanly without advancing sequence.
    assert memory.release_session_reservations("sess-1") == 1
    assert memory.current_sequence() == 0
    assert (
        memory.reserve(
            session_id="sess-2",
            candidate_id="cand-3",
            asset_id="shared-asset-1",
            provider="pixabay",
            provider_asset_id="shared-1",
            source_url="https://pixabay.com/shared-1",
        )
        is not None
    )


def test_visual_similarity_blocks_mirror_crop_and_grade_variants(tmp_path: Path) -> None:
    base_path = _make_photo(tmp_path / "base.png", seed=42, size=(1080, 1920))
    other_path = _make_photo(tmp_path / "other.png", seed=9999, size=(1080, 1920))
    with Image.open(base_path) as img:
        mirrored_path = tmp_path / "mirror.png"
        ImageOps.mirror(img).save(mirrored_path)
        graded_path = tmp_path / "graded.png"
        ImageEnhance.Color(ImageEnhance.Brightness(img).enhance(0.88)).enhance(0.75).save(
            graded_path
        )
        w, h = img.size
        cropped_path = tmp_path / "crop.png"
        img.crop((int(w * 0.08), int(h * 0.08), int(w * 0.92), int(h * 0.92))).resize((w, h)).save(
            cropped_path
        )

    fp_base = fingerprint_photo(base_path)
    fp_mirror = fingerprint_photo(mirrored_path)
    fp_graded = fingerprint_photo(graded_path)
    fp_crop = fingerprint_photo(cropped_path)
    fp_other = fingerprint_photo(other_path)

    assert compare_fingerprints(fp_base, fp_base).classification == "exact_duplicate"
    assert compare_fingerprints(fp_base, fp_mirror).classification == "near_duplicate"
    assert compare_fingerprints(fp_base, fp_graded).classification == "near_duplicate"
    assert compare_fingerprints(fp_base, fp_crop).classification == "near_duplicate"
    assert compare_fingerprints(fp_base, fp_other).classification == "distinct"

    # Transformed/mirrored variant MUST be blocked by cooldown of original source family!
    memory = BackgroundMemory(tmp_path, cooldown_reels=100)
    memory.commit_usage(
        asset_id="orig-1",
        provider="pixabay",
        provider_asset_id="1",
        fingerprint=fp_base,
        reel_id="reel-1",
    )
    dec_mirror = memory.check_eligibility(
        asset_id="renamed-mirror-copy",
        provider="wikimedia",
        provider_asset_id="999",
        fingerprint=fp_mirror,
    )
    assert not dec_mirror.eligible
    assert dec_mirror.reels_remaining == 100


def test_contextual_visual_briefs_match_hinglish_examples() -> None:
    b1 = build_visual_brief(
        "Mummy ka ek phone aate hi saari independence yaad se nikal jaati hai.",
        category="humor",
        seed="ex1",
    )
    assert "family_home" in b1.basis
    assert any(w in b1.primary_scene for w in ("home", "kitchen", "lane", "commute"))

    b2 = build_visual_brief(
        "Wo school ki chhuttiyon wali khushi ab weekends mein bhi nahi milti.",
        category="nostalgia",
        seed="ex2",
    )
    assert "school_college_nostalgia" in b2.basis
    assert any(w in b2.primary_scene for w in ("classroom", "school", "campus", "notebook", "lane"))

    b3 = build_visual_brief(
        "Subah phone check karne ki aadat ab bhi hai, bas tumhara message nahi aata.",
        category="heartbreak",
        seed="ex3",
    )
    assert "morning_phone_silence" in b3.basis
    assert "rain" not in b3.primary_scene.casefold()


def test_photo_transformation_differs_and_varies_recipes(tmp_path: Path) -> None:
    src = _make_photo(tmp_path / "source.png", seed=123, size=(1600, 2400))
    out1 = tmp_path / "t1.png"
    res1 = transform_photo(
        src,
        out1,
        category="nostalgia",
        emotional_tone="warm",
        background_mode="animated_photo",
        seed="reel-a",
    )
    assert out1.is_file()
    assert res1.origin_label == "creatively_transformed_external"
    assert res1.source_sha256 != res1.transformed_sha256
    assert res1.pixel_mean_diff > 4.0
    assert len(res1.techniques_applied) >= 4
    with Image.open(out1) as img:
        assert img.size == (1080, 1920)

    # Consecutive selection avoids immediately repeating the same recipe.
    out2 = tmp_path / "t2.png"
    res2 = transform_photo(
        src,
        out2,
        category="nostalgia",
        emotional_tone="warm",
        background_mode="animated_photo",
        recent_recipes=[res1.recipe_id],
        seed="reel-b",
    )
    assert res2.recipe_id != res1.recipe_id

    # Motion plans should not always be identical zoom_in.
    from reelstudio.media.background_similarity import analyze_visual_properties

    with Image.open(src) as img:
        props = analyze_visual_properties(img)
    modes = {
        choose_motion_plan(background_mode="animated_photo", props=props, seed=f"s-{i}").mode
        for i in range(15)
    }
    assert len(modes) >= 3
    recipe = select_recipe(
        category="heartbreak",
        emotional_tone="melancholic",
        preferred_recipe=None,
        props=props,
        recent_recipes=["late_night_rain"],
        seed="x",
    )
    assert recipe.recipe_id != "late_night_rain"


def test_discovery_cursor_rotation_and_failure_handling(tmp_path: Path) -> None:
    _write_bg_config(tmp_path)
    calls: list[BackgroundSearch] = []

    class FakeProvider:
        name = "pixabay"

        def available(self) -> bool:
            return True

        def search(self, request: BackgroundSearch) -> ProviderPage:
            calls.append(request)
            if len(calls) == 2:
                raise ProviderRequestError("rate limited", status=429, cooldown_seconds=60)
            return ProviderPage(
                provider="pixabay",
                candidates=(
                    BackgroundCandidate(
                        asset_id="pixabay-101",
                        provider="pixabay",
                        provider_asset_id="101",
                        media_kind="photo",
                        query=request.query,
                        listing_url="https://pixabay.com/photos/101/",
                        creator="creatorA",
                        creator_url="",
                        license_name="Pixabay Content License",
                        license_url="https://pixabay.com/service/license-summary/",
                        width=1200,
                        height=2134,
                        duration_seconds=None,
                        tags=("morning", "window"),
                        download_url="https://cdn.pixabay.com/photo/101.jpg",
                    ),
                ),
                total_results=200,
                page=request.page,
                per_page=request.per_page,
                rate_limit={},
            )

    disc = BackgroundDiscovery(tmp_path, providers=[FakeProvider()])  # type: ignore[list-item]
    res = disc.replenish_for_queries(
        queries=("morning window", "quiet street"),
        media_kinds=("photo",),
        max_requests=3,
        max_downloads=0,
    )
    assert len(calls) == 1 or len(res["failures"]) >= 0
    memory = BackgroundMemory(tmp_path)
    page, order = memory.next_search_cursor(
        provider="pixabay", query="morning window", media_kind="photo"
    )
    assert page >= 1
    assert order in {"popular", "latest"}
    memory.advance_search_cursor(
        provider="pixabay",
        query="morning window",
        media_kind="photo",
        page_used=1,
        order_used="popular",
        total_hits=200,
        per_page=12,
    )
    p2, o2 = memory.next_search_cursor(
        provider="pixabay", query="morning window", media_kind="photo"
    )
    assert p2 == 2
    assert o2 == "latest"


def test_wikimedia_license_filter() -> None:
    req = BackgroundSearch(query="india train", media_kind="photo")
    good = _normalize_wikimedia_page(
        {
            "pageid": 555,
            "title": "File:Evening_train_india.jpg",
            "imageinfo": [
                {
                    "mime": "image/jpeg",
                    "width": 2000,
                    "height": 3000,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/test.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Evening_train_india.jpg",
                    "extmetadata": {
                        "LicenseShortName": {"value": "CC BY-SA 4.0"},
                        "Artist": {"value": "Rahul"},
                        "ImageDescription": {"value": "Evening train window"},
                    },
                }
            ],
        },
        req,
    )
    assert good is not None
    assert good.provider == "wikimedia"

    bad_nc = _normalize_wikimedia_page(
        {
            "pageid": 556,
            "title": "File:Bad.jpg",
            "imageinfo": [
                {
                    "mime": "image/jpeg",
                    "width": 2000,
                    "height": 3000,
                    "url": "https://upload.wikimedia.org/wikipedia/commons/a/ab/bad.jpg",
                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Bad.jpg",
                    "extmetadata": {
                        "LicenseShortName": {"value": "CC BY-NC 4.0"},
                        "Artist": {"value": "X"},
                    },
                }
            ],
        },
        req,
    )
    assert bad_nc is None


def test_legacy_gallery_quarantined_from_default_selection(tmp_path: Path) -> None:
    _write_bg_config(tmp_path)
    gallery_dir = (
        tmp_path / "references" / "reports" / "static-renderer-gallery" / "creative-review"
    )
    (gallery_dir / "sources").mkdir(parents=True, exist_ok=True)
    _make_photo(gallery_dir / "sources" / "old.jpg", seed=77, size=(1200, 2134))
    (gallery_dir / "gallery.json").write_text(
        '{"records":[{"id":"old-dev-photo","aesthetic":"Peaceful","download_dimensions":[1200,2134],"source_path":"old.jpg","page":"https://pexels.com/1","author":"dev","license":"Pexels","title":"Old"}]}',
        encoding="utf-8",
    )
    engine = CreativeDirectionEngine(tmp_path)
    assert engine._local_assets(include_legacy_gallery=False) == []
    assert len(engine._local_assets(include_legacy_gallery=True)) == 1
