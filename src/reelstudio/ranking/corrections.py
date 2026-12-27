"""Diagnosis-driven, bounded correction planning and immutable revision creation."""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from reelstudio.music.engine import MusicRecommendationEngine
from reelstudio.music.models import MusicContext
from reelstudio.music.store import MusicStore
from reelstudio.ranking.models import CandidateRecord, CorrectiveAction

MAX_CORRECTION_ATTEMPTS = 3
MAX_RERENDERS_PER_CANDIDATE = 2


def plan_corrections(
    candidate: CandidateRecord,
    *,
    session_id: str,
    failed_actions: tuple[str, ...] = (),
    attempt: int = 1,
    max_attempts: int = MAX_CORRECTION_ATTEMPTS,
) -> tuple[CorrectiveAction, ...]:
    """Map actual Phase 17 checks to component-specific proposals; unknowns are not guessed."""
    if attempt > max_attempts:
        return ()
    checks = candidate.quality_assessment.get("checks", [])
    planned: list[CorrectiveAction] = []
    for check in checks:
        if not isinstance(check, dict) or check.get("status") not in {
            "fail",
            "warning",
            "review_required",
        }:
            continue
        check_id = str(check.get("check_id", ""))
        dimension = str(check.get("dimension", ""))
        if not check_id or check_id in failed_actions:
            continue
        (
            component,
            correction,
            changes,
            preserve,
            text,
            background,
            rerender,
            music,
            inference,
            rationale,
        ) = _mapping(check_id, dimension, check)
        if correction is None:
            continue
        planned.append(
            CorrectiveAction(
                action_id=str(uuid.uuid4()),
                session_id=session_id,
                candidate_id=candidate.candidate_id,
                source_revision_id=candidate.revision_id,
                issue_id=check_id,
                component=component,
                severity=str(check.get("status")),
                evidence=dict(check.get("evidence", {})),
                correction_type=correction,
                changed_components=changes,
                preserved_components=preserve,
                needs_new_content=text,
                needs_new_background=background,
                rerender_required=rerender,
                music_recommendation_required=music,
                external_inference_required=inference,
                expected_improvement=rationale,
                uncertainty=(
                    "The revision must be reassessed; planning is not evidence of correction."
                ),
                attempt=attempt,
                max_attempts=max_attempts,
            )
        )
    return tuple(planned)


def apply_revision(
    candidate: CandidateRecord,
    action: CorrectiveAction,
    *,
    revised_text: str | None = None,
    concept_id: str | None = None,
    music_recommendation: dict[str, Any] | None = None,
    background: dict[str, Any] | None = None,
    content_rewriter: Callable[[CandidateRecord, CorrectiveAction], str] | None = None,
) -> CandidateRecord:
    """Create a child revision while preserving every unaffected component."""
    if (
        action.candidate_id != candidate.candidate_id
        or action.source_revision_id != candidate.revision_id
    ):
        raise ValueError("Correction action does not target this exact candidate revision.")
    if action.attempt > action.max_attempts:
        raise ValueError("Correction budget is exhausted.")
    text = candidate.text
    if action.needs_new_content:
        if revised_text is None and content_rewriter is not None:
            revised_text = content_rewriter(candidate, action)
        if not revised_text or not revised_text.strip():
            raise ValueError("Content correction needs a real revised response; none was supplied.")
        text = revised_text.strip()
    music = (
        music_recommendation if music_recommendation is not None else candidate.music_recommendation
    )
    updated_background = background if background is not None else candidate.background
    revision_material = json.dumps(
        {
            "parent_revision_id": candidate.revision_id,
            "action_id": action.action_id,
            "text": text,
            "music_recommendation": music,
            "background": updated_background,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    revision_hash = hashlib.sha256(revision_material.encode("utf-8")).hexdigest()[:12]
    music_only = (
        set(action.changed_components) <= {"music_recommendation"} and not action.rerender_required
    )
    updated_quality: dict[str, Any] = {}
    if music_only and candidate.quality_assessment:
        # A recommendation change does not invalidate the encoded silent Reel or its
        # renderer evidence, but the old music compatibility conclusion is stale.
        assessment = dict(candidate.quality_assessment)
        assessment["checks"] = [
            check
            for check in assessment.get("checks", [])
            if not (
                isinstance(check, dict) and str(check.get("dimension", "")).casefold() == "music"
            )
        ]
        assessment["stale_dimensions"] = ["music"]
        assessment["reassessment_required"] = True
        updated_quality = assessment
    return replace(
        candidate,
        revision_id=f"{candidate.candidate_id}:r-{revision_hash}",
        parent_revision_id=candidate.revision_id,
        text=text,
        concept_id=concept_id if concept_id is not None else candidate.concept_id,
        music_recommendation=music,
        background=updated_background,
        quality_assessment=updated_quality,
        originality={} if "content" in action.changed_components else candidate.originality,
        render=candidate.render if music_only else {},
        lifecycle="generated",
    )


def adjust_brief_typography(brief: Any, action: CorrectiveAction) -> Any:
    """Return a child brief with one bounded layout/readability change for reassessment."""
    if action.component != "typography" or not action.rerender_required:
        raise ValueError("Action is not a render-affecting typography correction.")
    spec = brief.typography
    current = float(spec.target_size_px)
    if action.correction_type in {"reduce_font_size", "shrink_to_fit"}:
        minimum = min(float(spec.minimum_size_px), max(44.0, current * 0.40))
        target = max(minimum, current * 0.55)
    elif action.correction_type in {"increase_font_size", "improve_mobile_readability"}:
        target = min(float(spec.maximum_size_px), current * 1.08)
    elif action.correction_type == "reposition_text":
        current_margin = float(brief.visual_treatment.get("contrast_margin", 0.05))
        if not 0 <= current_margin <= 1:
            raise ValueError("Existing contrast margin is outside supported bounds.")
        if current_margin >= 0.95:
            raise ValueError("Contrast correction is at its configured limit.")
        visual_treatment = {
            **brief.visual_treatment,
            "contrast_margin": round(min(1.0, max(0.15, current_margin + 0.10)), 3),
            "contrast_correction": "reassess alternate placements and localized treatment",
        }
        return replace(
            brief,
            brief_id=f"{brief.brief_id}-rev-{uuid.uuid4().hex[:8]}",
            visual_treatment=visual_treatment,
        )
    else:
        raise ValueError("Unsupported typography correction type.")
    if target == current and action.correction_type != "reposition_text":
        raise ValueError("Typography correction is at its configured size limit.")
    typography = replace(
        spec,
        target_size_px=int(round(target)),
        maximum_size_px=min(spec.maximum_size_px, int(round(target)))
        if action.correction_type in {"reduce_font_size", "shrink_to_fit"}
        else spec.maximum_size_px,
        minimum_size_px=int(round(minimum))
        if action.correction_type
        in {
            "reduce_font_size",
            "shrink_to_fit",
        }
        else spec.minimum_size_px,
    )
    return replace(
        brief, brief_id=f"{brief.brief_id}-rev-{uuid.uuid4().hex[:8]}", typography=typography
    )


def recommend_music_alternative(project_root: Any, candidate: CandidateRecord) -> dict[str, Any]:
    """Return local catalog/fallback recommendations without audio or provider requests."""
    from pathlib import Path

    root = Path(project_root)
    language = candidate.language
    if language == "Roman Hindi":
        language = "Hindi"
    if language not in {"English", "Hindi", "Hinglish"}:
        language = "English"
    store = MusicStore(root)
    context = MusicContext(
        context_id=candidate.candidate_id,
        text=candidate.text,
        category=candidate.category or "life",
        language=language,  # type: ignore[arg-type]
        emotional_tone=candidate.tone or candidate.category or "reflective",
        script="Latin",
        writing_format=candidate.writing_format,
        reading_time_seconds=5,
        background_type=str(candidate.background.get("mode", "unknown")),
        visual_atmosphere=str(candidate.background.get("atmosphere", "natural")),
        source_kind="candidate",
    )
    recommendation = MusicRecommendationEngine().recommend(
        context,
        preferences=store.preferences(),
        recent_styles=store.recent_primary_styles(limit=6),
        tracks=tuple(store.tracks(curated_only=True)),
        recent_track_ids=store.recently_selected_track_ids(limit=12),
    )
    return recommendation.to_dict()


def _mapping(
    check_id: str, dimension: str, check: dict[str, Any]
) -> tuple[str, str | None, tuple[str, ...], tuple[str, ...], bool, bool, bool, bool, bool, str]:
    if (
        check_id in {"content.script", "content.language_metadata"}
        and check.get("status") == "fail"
    ):
        return (
            "content",
            "rewrite_language",
            ("content",),
            ("background", "typography"),
            True,
            False,
            True,
            False,
            True,
            "Restore the mandatory Latin-script language contract.",
        )
    if check_id == "content.length" and check.get("status") in {"warning", "review_required"}:
        return (
            "content",
            "concise_original_revision",
            ("content",),
            ("background", "music"),
            True,
            False,
            True,
            False,
            True,
            "Improve text length while preserving the underlying idea.",
        )
    if "text_bounds" in check_id or "safe_area" in check_id or "resolved_size" in check_id:
        correction = (
            "increase_font_size" if check.get("status") == "warning" else "reduce_font_size"
        )
        if "small" in str(check.get("message", "")).casefold():
            correction = "increase_font_size"
        return (
            "typography",
            correction,
            ("typography",),
            ("content", "background", "music"),
            False,
            False,
            True,
            False,
            False,
            "Adjust measured typography and rerender the same content/background.",
        )
    if "contrast" in check_id:
        return (
            "typography",
            "reposition_text",
            ("typography",),
            ("content", "background", "music"),
            False,
            False,
            True,
            False,
            False,
            "Try a better measured placement or localized treatment before "
            "changing the whole frame.",
        )
    if check_id.startswith("background.") or check_id == "production.background_eligibility":
        return (
            "background",
            "reselect_background",
            ("background",),
            ("content", "typography", "music"),
            False,
            True,
            True,
            False,
            False,
            "Search only locally available assets that pass provenance and eligibility gates.",
        )
    if check_id.startswith("music."):
        return (
            "music",
            "replace_music",
            ("music_recommendation",),
            ("content", "background", "typography", "render"),
            False,
            False,
            False,
            True,
            False,
            "Re-rank existing local named tracks; no audio is downloaded and "
            "the silent render can be reused.",
        )
    if check_id.startswith("originality."):
        return (
            "content",
            "independent_concept_revision",
            ("content",),
            ("background", "typography"),
            True,
            False,
            True,
            False,
            True,
            "Change the underlying idea, not merely a few synonyms.",
        )
    if dimension in {"content_quality", "emotional_relevance", "relatability", "compatibility"}:
        return (
            "content",
            None,
            (),
            (),
            False,
            False,
            False,
            False,
            False,
            "Human or supported semantic review is required; do not infer a correction.",
        )
    return (
        "",
        None,
        (),
        (),
        False,
        False,
        False,
        False,
        False,
        "No safe targeted correction is known for this check.",
    )
