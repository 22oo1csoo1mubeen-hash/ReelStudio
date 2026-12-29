"""Cohesive component-specific Reel regeneration helpers (new revision, never overwrites prior).

Supports all 5 owner-requested regenerations:
- music: fresh live trending/search songs excluding currently displayed tracks (no re-render)
- background: fresh external discovery + new cooldown-eligible asset + transform + re-render
- transformation: different filmic recipe applied to the original source + re-render
- typography: font family, size, alignment, and vertical anchor changes + re-render
- content: 1 real Gemini call for same language/category (fresh line) + re-render
"""

from __future__ import annotations

import hashlib
import json
import shutil
import uuid
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from PIL import Image

from reelstudio.direction.engine import CreativeDirectionEngine
from reelstudio.direction.models import CreativeBrief
from reelstudio.media.background_memory import BackgroundMemory
from reelstudio.media.background_service import BackgroundDiscovery
from reelstudio.media.background_settings import load_background_settings
from reelstudio.media.background_transform import RECIPES
from reelstudio.media.visual_brief import build_visual_brief
from reelstudio.music.discovery import FreshMusicDiscovery
from reelstudio.music.engine import MusicRecommendationEngine
from reelstudio.music.models import MusicContext
from reelstudio.music.store import MusicStore
from reelstudio.quality import QualityEngine
from reelstudio.ranking.models import CandidateRecord
from reelstudio.rendering.tools import resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer
from reelstudio.rendering.validation import decode_frame

_FONT_CYCLE = ("Cormorant Garamond", "Inter", "Caveat")
_ALIGN_CYCLE = ("center", "left", "right")
_ANCHOR_CYCLE = ("middle", "bottom", "top")


def _load_brief(manifest: dict[str, Any]) -> CreativeBrief:
    brief_path = Path(str((manifest.get("artifacts") or {}).get("brief") or ""))
    if not brief_path.is_file():
        raise RuntimeError("Saved creative brief for this Reel is missing; cannot regenerate.")
    return CreativeBrief.from_json(brief_path.read_text(encoding="utf-8"))


def _new_revision_dir(folder: Path, candidate_id: str, seed: str) -> tuple[str, str, Path]:
    rev_hash = hashlib.sha256(f"{candidate_id}:{seed}:{uuid.uuid4().hex}".encode()).hexdigest()[:12]
    revision_id = f"{candidate_id}:r-{rev_hash}"
    destination = folder.parent / rev_hash
    destination.mkdir(parents=True, exist_ok=False)
    return revision_id, rev_hash, destination


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _save_rendered_revision(
    *,
    root: Path,
    manifest: dict[str, Any],
    folder: Path,
    brief: CreativeBrief,
    component: str,
    seed: str,
    extra_manifest: dict[str, Any] | None = None,
    music_override: dict[str, Any] | None = None,
    text_override: str | None = None,
) -> tuple[dict[str, Any], Path, str]:
    from reelstudio.pipeline.engine import PipelineEngine

    candidate_id = str(manifest["candidate_id"])
    parent_revision_id = str(manifest["revision_id"])
    revision_id, _rev_hash, destination = _new_revision_dir(folder, candidate_id, seed)
    brief_path = destination / "brief.json"
    brief_path.write_text(
        json.dumps(brief.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    rec = CandidateRecord(
        candidate_id=candidate_id,
        revision_id=revision_id,
        parent_revision_id=parent_revision_id,
        text=text_override if text_override is not None else str(manifest["text"]),
        language=str(manifest.get("language", brief.content.language)),
        script=str(manifest.get("script", "Latin")),
        category=str(manifest.get("category", brief.content.category)),
        tone=str(manifest.get("tone", brief.content.emotional_tone)),
        writing_format=str(manifest.get("writing_format", brief.content.writing_format)),
        quality_assessment=dict(manifest.get("quality_assessment") or {}),
        originality=dict(manifest.get("originality") or {}),
        background=asdict(brief.background),
        typography=asdict(brief.typography),
        music_recommendation=music_override or dict(manifest.get("music_recommendation") or {}),
        render={"brief_path": str(brief_path)},
        source_authorized=brief.background.production_eligible is True,
    )
    tools = resolve_media_tools()
    render_dir = destination / "renders"
    render_dir.mkdir(parents=True, exist_ok=True)
    with ReelRenderer(root, tools) as renderer:
        payload = PipelineEngine._render_once(
            renderer, QualityEngine(), rec, brief, brief_path, render_dir, tools
        )
    rendered_mp4 = Path(str(payload["path"]))
    target_mp4 = destination / "reel.mp4"
    shutil.copyfile(rendered_mp4, target_mp4)
    frame = decode_frame(target_mp4, min(3.0, max(1.0, brief.playback.duration_seconds / 2)), tools)
    preview_path = destination / "preview.jpg"
    frame.resize((360, 640), Image.Resampling.LANCZOS).save(preview_path, quality=91)

    child = {
        **manifest,
        "revision_id": revision_id,
        "parent_revision_id": parent_revision_id,
        "text": rec.text,
        "background": {
            **asdict(brief.background),
            "provenance": brief.background.source_page or None,
            "authorized": brief.background.production_eligible is True,
        },
        "typography": payload.get("composition", {}).get("typography_spec")
        or manifest.get("typography"),
        "music_recommendation": rec.music_recommendation,
        "visual_treatment": payload.get("visual_treatment") or manifest.get("visual_treatment"),
        "transformation_lineage": payload.get("transformation_lineage")
        or manifest.get("transformation_lineage"),
        "quality_assessment": payload.get("quality_assessment")
        or manifest.get("quality_assessment"),
        "media_deleted": False,
        "media_deleted_reason": None,
        "regenerated_component": component,
        "render_reused": False,
        "artifacts": {
            **(manifest.get("artifacts") or {}),
            "video": "reel.mp4",
            "preview": "preview.jpg",
            "brief": str(brief_path),
            "quality_evidence": str(payload.get("quality_evidence_path", "")),
            "sha256": _sha256_file(target_mp4),
        },
    }
    if extra_manifest:
        child.update(extra_manifest)
    (destination / "manifest.json").write_text(
        json.dumps(child, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return child, destination, revision_id


def regenerate_music_live(root: Path, manifest: dict[str, Any]) -> dict[str, Any]:
    """Discover 3 fresh trending/contextual songs excluding all tracks currently shown."""
    store = MusicStore(root)
    engine = MusicRecommendationEngine()
    current_opts = (manifest.get("music_recommendation") or {}).get("options") or []
    exclude_ids = {
        str(o.get("option_id") or "").rsplit("-track-", 1)[-1]
        for o in current_opts
        if "-track-" in str(o.get("option_id") or "")
    }
    exclude_idents = {
        f"{str(o.get('track_title') or '').strip().casefold()}|"
        f"{str(o.get('artist_name') or '').strip().casefold()}"
        for o in current_opts
        if o.get("track_title")
    }
    ctx = MusicContext(
        context_id=f"regen-{uuid.uuid4().hex[:8]}",
        text=str(manifest.get("text") or ""),
        language=str(manifest.get("language") or "English"),
        category=str(manifest.get("category") or "life"),
        emotional_tone=str(manifest.get("tone") or "reflective"),
        writing_format=str(manifest.get("writing_format") or "one-liner"),
        background_type=str((manifest.get("background") or {}).get("mode") or "static_photo"),
        visual_atmosphere=str((manifest.get("background") or {}).get("atmosphere") or "natural"),
        reading_time_seconds=5,
    )
    candidates = list(store.tracks(curated_only=False))
    trending_ids: frozenset[str] = frozenset()
    try:
        batch = FreshMusicDiscovery(root).discover_for_context(
            ctx, exclude_track_ids=exclude_ids, max_search_queries=2
        )
        trending_ids = batch.trending_track_ids
        if batch.tracks:
            by_id = {t.track_id: t for t in candidates}
            for t in batch.tracks:
                by_id[t.track_id] = t
            candidates = list(by_id.values())
    except Exception:
        pass
    rec = engine.recommend(
        ctx,
        preferences=store.preferences(),
        recent_styles=store.recent_primary_styles(limit=6),
        tracks=tuple(candidates),
        recent_track_ids=store.recent_used_track_ids(limit=10),
        recent_artist_names=store.recent_used_artists(limit=5),
        recent_identity_keys=store.recent_used_identity_keys(limit=10),
        allow_live_discovered=True,
        trending_track_ids=trending_ids,
        exclude_track_ids=frozenset(exclude_ids),
        exclude_identity_keys=frozenset(exclude_idents),
    )
    try:
        store.save_recommendation(rec)
    except Exception:
        pass
    return rec.to_dict()


def regenerate_background(
    root: Path, manifest: dict[str, Any], folder: Path
) -> tuple[dict[str, Any], Path, str]:
    """Replace the Reel's background with a brand-new unused asset + creative transform."""
    old_brief = _load_brief(manifest)
    old_asset_id = str(old_brief.background.asset_id or "")
    old_sha = str(old_brief.background.asset_sha256 or "").casefold()
    bg_settings = load_background_settings(root)
    bg_memory = BackgroundMemory(
        root,
        cooldown_reels=bg_settings.cooldown_reels,
        allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
    )
    vb = build_visual_brief(
        str(manifest.get("text") or ""),
        category=str(manifest.get("category") or ""),
        emotional_tone=str(manifest.get("tone") or ""),
        seed=f"regen-bg:{uuid.uuid4().hex}",
    )
    fresh_ids: set[str] = set()
    try:
        repl = BackgroundDiscovery(root).replenish_for_queries(
            queries=vb.search_queries[:3],
            media_kinds=("photo", "video"),
            max_requests=min(6, bg_settings.max_search_requests_per_run),
            max_downloads=3,
            category=str(manifest.get("category") or ""),
            emotional_tone=str(manifest.get("tone") or ""),
        )
        fresh_ids.update(str(x) for x in repl.get("downloaded", ()))
    except Exception:
        pass
    director = CreativeDirectionEngine(root)
    exclude_ids = {old_asset_id} if old_asset_id else set()
    exclude_hashes = {old_sha} if old_sha else set()
    new_brief = director.create_brief(
        str(manifest["candidate_id"]),
        evaluation_mode=True,
        exclude_asset_ids=exclude_ids,
        exclude_asset_hashes=exclude_hashes,
        include_legacy_gallery=not bg_settings.quarantine_legacy_gallery,
        cooldown_memory=bg_memory,
        session_id=f"regen:{uuid.uuid4().hex[:8]}",
        prefer_asset_ids=fresh_ids,
    )
    # Preserve original approved content & typography intent while swapping background.
    merged = replace(new_brief, content=old_brief.content, typography=old_brief.typography)
    child, dest, rev_id = _save_rendered_revision(
        root=root,
        manifest=manifest,
        folder=folder,
        brief=merged,
        component="background",
        seed=f"bg:{merged.background.asset_id}",
    )
    try:
        lineage = child.get("transformation_lineage") or {}
        bg_memory.commit_usage(
            asset_id=str(merged.background.asset_id),
            provider=str(merged.background.provider or "unknown"),
            provider_asset_id=str(merged.background.asset_id),
            source_url=str(merged.background.source_page or ""),
            creator=str(merged.background.creator or ""),
            media_kind="video" if merged.background.mode == "moving_footage" else "photo",
            sha256=merged.background.asset_sha256,
            fingerprint=bg_memory.get_fingerprint(str(merged.background.asset_id)),
            reel_id=f"{manifest['candidate_id']}:{rev_id}",
            session_id=str(manifest.get("session_id") or ""),
            candidate_id=str(manifest["candidate_id"]),
            usage_type="regenerated_background",
            source_mode=str(merged.background.mode or ""),
            transformation_recipe=str(lineage.get("recipe_id") or ""),
            transformed_sha256=str(lineage.get("transformed_background_sha256") or ""),
        )
    except Exception:
        pass
    return child, dest, rev_id


def regenerate_transformation(
    root: Path, manifest: dict[str, Any], folder: Path
) -> tuple[dict[str, Any], Path, str]:
    """Re-transform the same background source using a different filmic recipe and re-render."""
    brief = _load_brief(manifest)
    retransform_source = "original"
    if not Path(brief.background.source_path).is_file():
        tx_path = str(
            (manifest.get("visual_treatment") or {}).get("transformed_background_path") or ""
        )
        if not tx_path or not Path(tx_path).is_file():
            raise RuntimeError("Background media missing on disk; use 'Change background' instead.")
        brief = replace(brief, background=replace(brief.background, source_path=tx_path))
        retransform_source = "transformed_fallback"
    current_recipe = str((manifest.get("visual_treatment") or {}).get("recipe_id") or "")
    recipe_ids = [r.recipe_id for r in RECIPES]
    choices = [rid for rid in recipe_ids if rid != current_recipe] or recipe_ids
    next_idx = (
        (recipe_ids.index(current_recipe) + 1) % len(recipe_ids)
        if current_recipe in recipe_ids
        else 0
    )
    picked = recipe_ids[next_idx]
    if picked == current_recipe:
        picked = choices[0]
    updated = replace(
        brief,
        visual_treatment={
            **brief.visual_treatment,
            "recipe_id": picked,
            "retransform_source": retransform_source,
        },
    )
    return _save_rendered_revision(
        root=root,
        manifest=manifest,
        folder=folder,
        brief=updated,
        component="transformation",
        seed=f"tx:{picked}",
    )


def regenerate_typography(
    root: Path,
    manifest: dict[str, Any],
    folder: Path,
    overrides: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], Path, str]:
    """Update font family, size, alignment, or anchor position and re-render quickly."""
    brief = _load_brief(manifest)
    if not Path(brief.background.source_path).is_file():
        # Reuse prior transformed background if raw file was removed.
        tx_path = str(
            (manifest.get("visual_treatment") or {}).get("transformed_background_path") or ""
        )
        if not tx_path or not Path(tx_path).is_file():
            raise RuntimeError("Background media missing on disk; use 'Change background' instead.")
        brief = replace(brief, background=replace(brief.background, source_path=tx_path))

    opts = overrides or {}
    typo = brief.typography
    font = str(opts.get("font_family") or "").strip()
    if font and font != "auto":
        if font not in _FONT_CYCLE:
            raise ValueError(f"Unsupported font family: {font}")
        new_font = font
    else:
        idx = _FONT_CYCLE.index(typo.font_family) if typo.font_family in _FONT_CYCLE else -1
        new_font = _FONT_CYCLE[(idx + 1) % len(_FONT_CYCLE)]
    new_style = (
        "sans" if new_font == "Inter" else "handwritten" if new_font == "Caveat" else "serif"
    )

    raw_size = opts.get("target_size_px")
    if raw_size is not None and str(raw_size) != "" and str(raw_size) != "auto":
        size = int(raw_size)
        if not 48 <= size <= 100:
            raise ValueError("Font size must be between 48 and 100 px.")
        new_size = size
    else:
        new_size = typo.target_size_px

    align = str(opts.get("alignment") or "").strip()
    if align and align != "auto":
        if align not in _ALIGN_CYCLE:
            raise ValueError(f"Unsupported alignment: {align}")
        new_align = align
    else:
        new_align = typo.alignment

    anchor = str(opts.get("preferred_anchor") or "").strip()
    if anchor and anchor != "auto":
        if anchor not in _ANCHOR_CYCLE:
            raise ValueError(f"Unsupported placement anchor: {anchor}")
        new_anchor = anchor
    else:
        new_anchor = typo.preferred_anchor

    updated = replace(
        brief,
        typography=replace(
            typo,
            style=new_style,
            font_family=new_font,
            target_size_px=new_size,
            minimum_size_px=min(typo.minimum_size_px, new_size),
            maximum_size_px=max(typo.maximum_size_px, new_size),
            alignment=new_align,
            preferred_anchor=new_anchor,
        ),
    )
    return _save_rendered_revision(
        root=root,
        manifest=manifest,
        folder=folder,
        brief=updated,
        component="typography",
        seed=f"typo:{new_font}:{new_size}:{new_align}:{new_anchor}",
    )


def regenerate_content(
    root: Path, manifest: dict[str, Any], folder: Path
) -> tuple[dict[str, Any], Path, str]:
    """Generate 1 fresh Gemini line for the same language/category and re-render on same bg."""
    from reelstudio.creativity.engine import ContentGenerationEngine
    from reelstudio.creativity.models import ContentRequest
    from reelstudio.intelligence.config import load_intelligence_client

    brief = _load_brief(manifest)
    if not Path(brief.background.source_path).is_file():
        tx_path = str(
            (manifest.get("visual_treatment") or {}).get("transformed_background_path") or ""
        )
        if not tx_path or not Path(tx_path).is_file():
            raise RuntimeError("Background media missing on disk; use 'Change background' instead.")
        brief = replace(brief, background=replace(brief.background, source_path=tx_path))

    client = load_intelligence_client(root)
    gen = ContentGenerationEngine(root, client)
    lang = str(manifest.get("language") or brief.content.language or "English")
    cat = str(manifest.get("category") or brief.content.category or "life")
    old_text = str(manifest.get("text") or "").strip()
    result = gen._generate(
        ContentRequest(
            language=lang,  # type: ignore[arg-type]
            category=cat,
            count=2,
            creative_guidance=(
                "Write a completely fresh, original line distinct from prior wording. "
                "Keep it short, natural, and emotionally grounded."
            ),
        ),
        offline=False,
        slots=(
            {"category": cat, "format": str(manifest.get("writing_format") or "one-liner")},
            {"category": cat, "format": "short expression"},
        ),
        task_key=f"regen-content:{manifest['candidate_id']}:{uuid.uuid4().hex[:8]}",
        resume_run=False,
    )
    candidates = result.get("candidates") or result.get("records") or []
    picked_text = ""
    for item in candidates:
        t = str(item.get("display_text") or "").strip()
        if t and t.casefold() != old_text.casefold() and item.get("record_status") == "usable":
            picked_text = t
            break
    if not picked_text:
        for item in candidates:
            t = str(item.get("display_text") or "").strip()
            if t and t.casefold() != old_text.casefold():
                picked_text = t
                break
    if not picked_text:
        raise RuntimeError("Gemini did not return a fresh usable replacement line.")

    updated = replace(
        brief,
        content=replace(
            brief.content,
            display_text=picked_text,
            word_count=len(picked_text.split()),
        ),
    )
    return _save_rendered_revision(
        root=root,
        manifest=manifest,
        folder=folder,
        brief=updated,
        component="content",
        seed=f"content:{picked_text[:24]}",
        text_override=picked_text,
    )
