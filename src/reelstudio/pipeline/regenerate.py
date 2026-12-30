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

    from reelstudio.creativity.captions import CaptionStore, generate_captions_batch
    from reelstudio.intelligence.config import load_intelligence_client
    from reelstudio.media.attribution import resolve_background_credits

    bg_dict = {
        **asdict(brief.background),
        "provenance": brief.background.source_page or None,
        "authorized": brief.background.production_eligible is True,
    }
    lineage_dict = payload.get("transformation_lineage") or manifest.get("transformation_lineage")
    credits_payload = resolve_background_credits(bg_dict, transformation_lineage=lineage_dict)

    cap_store = CaptionStore(root)
    if component == "content":
        try:
            cap_client = load_intelligence_client(root)
            gen_caps, _ = generate_captions_batch(
                cap_client,
                [
                    {
                        "id": revision_id,
                        "language": rec.language,
                        "category": rec.category,
                        "tone": rec.tone,
                        "text": rec.text,
                    }
                ],
                offline=False,
                recent_captions=cap_store.recent_captions(limit=24),
            )
            captions_payload = gen_caps.get(revision_id) or {
                "status": "unavailable",
                "options": [],
                "message": "Captions temporarily unavailable; retry safely.",
            }
            cap_store.save(candidate_id, revision_id, rec.text, rec.language, captions_payload)
        except Exception:
            captions_payload = {
                "status": "unavailable",
                "options": [],
                "message": "Captions temporarily unavailable; retry safely.",
            }
    else:
        existing_caps = manifest.get("captions")
        if isinstance(existing_caps, dict) and existing_caps.get("status") == "ready":
            captions_payload = existing_caps
        else:
            captions_payload = cap_store.find_by_text(candidate_id, rec.text) or {
                "status": "unavailable",
                "options": [],
                "message": "No captions recorded for this Reel revision.",
            }
        if captions_payload.get("status") == "ready":
            cap_store.save(candidate_id, revision_id, rec.text, rec.language, captions_payload)

    child = {
        **manifest,
        "revision_id": revision_id,
        "parent_revision_id": parent_revision_id,
        "text": rec.text,
        "background": bg_dict,
        "background_credits": credits_payload,
        "captions": captions_payload,
        "typography": payload.get("composition", {}).get("typography_spec")
        or manifest.get("typography"),
        "music_recommendation": rec.music_recommendation,
        "visual_treatment": payload.get("visual_treatment") or manifest.get("visual_treatment"),
        "transformation_lineage": lineage_dict,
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
    """Discover 3 fresh, content-matched songs excluding current & recent tracks."""
    store = MusicStore(root)
    engine = MusicRecommendationEngine()
    current_opts = (manifest.get("music_recommendation") or {}).get("options") or []
    recent_ids = store.recent_used_track_ids(limit=24)
    recent_idents = store.recent_used_identity_keys(limit=24)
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
    # Combine current + recent songs so repeated Regenerate clicks never bounce A <-> B.
    ai_exclude_ids = set(exclude_ids) | set(recent_ids)
    ai_exclude_idents = set(exclude_idents) | {k.casefold() for k in recent_idents}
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
    candidates: list[Any] = []
    trending_ids: frozenset[str] = frozenset()
    used_fresh_only = False
    try:
        batch = FreshMusicDiscovery(root).discover_for_context(
            ctx,
            exclude_track_ids=ai_exclude_ids,
            exclude_identity_keys=ai_exclude_idents,
            max_search_queries=3,
        )
        trending_ids = batch.trending_track_ids
        if batch.tracks:
            candidates = list(batch.tracks)
            if batch.ai_verified and len(candidates) >= 3:
                used_fresh_only = True
    except Exception:
        pass

    cat_low = ctx.category.casefold().strip() or "life"

    def _named_count(recommendation: Any) -> int:
        return sum(1 for o in recommendation.options[:3] if o.track_title and o.artist_name)

    def _recommend_from(pool: list[Any], *, allow_recent: bool = False) -> Any:
        return engine.recommend(
            ctx,
            preferences=store.preferences(),
            recent_styles=store.recent_primary_styles(limit=6),
            tracks=tuple(pool),
            recent_track_ids=frozenset() if allow_recent else recent_ids,
            recent_artist_names=store.recent_used_artists(limit=6),
            recent_identity_keys=frozenset() if allow_recent else recent_idents,
            allow_live_discovered=True,
            trending_track_ids=trending_ids,
            exclude_track_ids=frozenset(exclude_ids),
            exclude_identity_keys=frozenset(exclude_idents),
        )

    def _store_pool_for_category() -> list[Any]:
        by_id = {t.track_id: t for t in candidates}
        for t in store.tracks(curated_only=False):
            t_cats = {c.casefold() for c in t.category_tags}
            if cat_low in t_cats:
                by_id.setdefault(t.track_id, t)
        return list(by_id.values())

    if not used_fresh_only:
        candidates = _store_pool_for_category()

    rec = _recommend_from(candidates, allow_recent=False)
    # Guarantee 3 fitting songs: if fewer than 3 named tracks matched (e.g. brief API/DNS blip
    # or tight recent-song cooldowns), top up from category-matched MusicStore tracks while
    # still excluding the songs currently displayed on this Reel.
    if _named_count(rec) < 3:
        expanded = _store_pool_for_category()
        rec = _recommend_from(expanded, allow_recent=False)
    if _named_count(rec) < 3:
        expanded = _store_pool_for_category()
        rec = _recommend_from(expanded, allow_recent=True)
    # If the engine still returned fewer than 3 distinct songs (e.g., all options scored close
    # under strict artist dedupe), fill remaining slots with best unused same-category tracks.
    if _named_count(rec) < 3:
        from dataclasses import replace as _replace

        from reelstudio.music.models import MusicOption

        chosen_idents = {
            f"{str(o.track_title).strip().casefold()}|{str(o.artist_name).strip().casefold()}"
            for o in rec.options
            if o.track_title and o.artist_name
        }
        existing_named = [o for o in rec.options if o.track_title and o.artist_name]
        fallback_tracks = [
            t
            for t in _store_pool_for_category()
            if cat_low in {c.casefold() for c in t.category_tags}
            and f"{t.title.strip().casefold()}|{t.artist.strip().casefold()}" not in chosen_idents
            and f"{t.title.strip().casefold()}|{t.artist.strip().casefold()}" not in exclude_idents
            and t.track_id not in exclude_ids
        ]
        fallback_tracks.sort(
            key=lambda t: (
                0 if t.editorial_source == "live_ai_verified" else 1 if t.curated else 2,
                -(t.editorial_confidence or 0.0),
            )
        )
        for t in fallback_tracks:
            if len(existing_named) >= 3:
                break
            ident = f"{t.title.strip().casefold()}|{t.artist.strip().casefold()}"
            if ident in chosen_idents:
                continue
            chosen_idents.add(ident)
            existing_named.append(
                MusicOption(
                    option_id=f"{rec.recommendation_id}-track-{t.track_id}",
                    rank=len(existing_named) + 1,
                    title=t.title,
                    track_title=t.title,
                    artist_name=t.artist,
                    mood=", ".join(t.mood_tags) or ctx.emotional_tone,
                    energy=t.energy,
                    tempo=t.tempo,
                    vocal_preference=t.vocal_preference,
                    rationale=(
                        f"Matched for {ctx.category} from verified metadata; check Instagram "
                        "audio availability manually."
                    ),
                    fit_score=0.72,
                    status="verified_track",
                    source_provider=t.source_provider,
                    source_url=t.source_url,
                )
            )
        if existing_named:
            ranked = tuple(
                _replace(opt, rank=idx + 1) for idx, opt in enumerate(existing_named[:3])
            )
            rec = _replace(rec, options=ranked)
    try:
        store.save_recommendation(rec)
        for idx_opt, opt in enumerate(rec.options[:3]):
            if opt.track_title and opt.artist_name:
                opt_tid = (
                    opt.option_id.rsplit("-track-", 1)[-1]
                    if "-track-" in opt.option_id
                    else opt.option_id
                )
                store.record_music_usage(
                    track_id=opt_tid,
                    title=opt.track_title,
                    artist=opt.artist_name,
                    reel_id=f"regen:{rec.recommendation_id}:{idx_opt}",
                    source_type="live_ai_verified" if used_fresh_only else "live_discovery",
                )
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
    from reelstudio.creativity.techniques import (
        infer_technique_from_text,
        select_adaptive_assignments,
    )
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
    old_tech = infer_technique_from_text(
        old_text, format_label=str(manifest.get("writing_format") or ""), category=cat
    )
    history = [
        *gen.store.candidates()[-30:],
        {"primary_category": cat, "writing_technique": old_tech, "display_text": old_text},
    ]
    slots = select_adaptive_assignments(
        lang,
        history,
        f"regen:{manifest['candidate_id']}:{uuid.uuid4().hex[:6]}",
        preferences={"category": cat},
        count=2,
    )
    result = gen._generate(
        ContentRequest(
            language=lang,  # type: ignore[arg-type]
            category=cat,
            count=2,
            creative_guidance=(
                "Write a completely fresh, original thought using a DIFFERENT concept, "
                "angle, and length from the prior line. Prefer sharp, natural, emotionally "
                "memorable phrasing over explanations."
            ),
        ),
        offline=False,
        slots=slots,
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
