"""Local creative direction and private Phase 12 render gallery."""

from __future__ import annotations

import hashlib
import html
import json
import re
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from PIL import Image

from reelstudio.creativity.knowledge import retrieve_sanitized_context
from reelstudio.creativity.store import ContentStore
from reelstudio.direction.models import (
    BackgroundDirection,
    ContentDirection,
    CreativeBrief,
    DirectionError,
    PlaybackDirection,
    ReferenceGuidance,
    TypographyDirection,
    composition_request,
)
from reelstudio.knowledge.base import query_knowledge
from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.rendering.tools import resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer
from reelstudio.rendering.validation import decode_frame

_THEME = {
    "heartbreak": ("melancholic", "serif", "minimal", "quiet reflection"),
    "romance": ("warm", "serif", "minimal", "gentle intimacy"),
    "friendship": ("warm", "sans", "balanced", "natural connection"),
    "humor": ("playful", "sans", "expressive", "light candid energy"),
    "nostalgia": ("nostalgic", "serif", "minimal", "soft memory"),
    "motivation": ("hopeful", "sans", "balanced", "quiet resolve"),
    "shayari": ("contemplative", "serif", "minimal", "poetic stillness"),
    "pov": ("intimate", "sans", "balanced", "observant closeness"),
    "life": ("reflective", "serif", "balanced", "grounded reflection"),
}
_TRAIT_LABEL = re.compile(r"[^a-z0-9]+")
_SUBJECT_TERMS = {
    "heartbreak": {"heartbreak", "breakup", "loss", "rain", "alone", "sad"},
    "romance": {"romance", "romantic", "couple", "love", "intimate", "date"},
    "friendship": {"friends", "friendship", "people", "laughing", "together"},
    "humor": {"humor", "humour", "funny", "comedy", "playful", "cat", "dog"},
    "nostalgia": {"nostalgia", "memory", "memories", "old", "vintage", "street", "school"},
    "motivation": {"motivation", "hope", "journey", "walking", "work", "morning", "train"},
    "shayari": {"shayari", "poetry", "poetic", "romance", "couple", "quiet", "nature"},
    "pov": {"pov", "study", "desk", "window", "moment", "intimate", "person"},
    "life": {"life", "reflective", "city", "walking", "nature", "person"},
}
_AESTHETIC_TERMS = {
    # These are soft, category-specific cues. They can distinguish a quiet, composed
    # scene from a visually busier one but never satisfy essential-subject matching.
    "heartbreak": {"window", "rain", "reflection", "quiet", "empty"},
    "romance": {"warm", "intimate", "soft", "couple", "golden"},
    "friendship": {"candid", "together", "natural", "warm", "street"},
    "humor": {"playful", "expressive", "candid", "bright", "natural"},
    "nostalgia": {"vintage", "old", "warm", "street", "neighborhood"},
    "motivation": {"journey", "open", "natural", "morning", "movement"},
    "shayari": {"quiet", "soft", "calm", "gentle", "nature"},
    "pov": {"intimate", "close", "quiet", "window", "natural"},
    "life": {"natural", "grounded", "street", "open", "quiet"},
}
_SYNONYMS = {
    "humour": "humor",
    "funny": "humor",
    "friends": "friendship",
    "friendship": "friendship",
    "romantic": "romance",
    "couple": "romance",
    "memories": "memory",
    "nostalgic": "nostalgia",
    "urban": "city",
    "walking": "walk",
    "laughing": "laugh",
    "people": "person",
    "poetry": "shayari",
    "poetic": "shayari",
    "journey": "travel",
    "train": "travel",
}


class CreativeDirectionEngine:
    """Build explainable local briefs from saved content, KB aggregates and local assets."""

    def __init__(self, project_root: Path) -> None:
        self.root = project_root.resolve()
        self.content = ContentStore(self.root)
        self.backgrounds = BackgroundLibrary(self.root)

    def create_brief(
        self,
        candidate_id: str,
        *,
        mode: str | None = None,
        asset_id: str | None = None,
        evaluation_mode: bool = False,
        overrides: dict[str, object] | None = None,
        exclude_asset_ids: set[str] | None = None,
        exclude_asset_hashes: set[str] | None = None,
        learned_background_preferences: tuple[str, ...] = (),
        learned_font_families: tuple[str, ...] = (),
    ) -> CreativeBrief:
        """Resolve one previously accepted Phase 10 candidate into a safe local brief."""
        candidate = self.content.get_candidate(candidate_id)
        if candidate is None:
            raise DirectionError(f"Saved candidate {candidate_id!r} was not found.")
        if candidate.get("record_status") not in {"accepted", "usable"} or candidate.get(
            "validation_status"
        ) not in {"accepted", "usable"}:
            raise DirectionError("Rejected or unvalidated content cannot enter creative direction.")
        language = str(candidate["language"])
        category = str(candidate["primary_category"]).casefold()
        tone, font_style, aesthetic, visual = _THEME.get(
            category,
            (
                str(candidate.get("emotional_tone", "reflective")),
                "serif",
                "balanced",
                "quietly expressive",
            ),
        )
        selected_mode, selected_asset, match_score, reason = self._select_background(
            candidate,
            mode,
            asset_id,
            exclude_asset_ids=exclude_asset_ids,
            exclude_asset_hashes=exclude_asset_hashes,
            learned_background_preferences=learned_background_preferences,
        )
        if selected_asset is None:
            raise DirectionError(
                "No local background meets the requested media and provenance requirements."
            )
        if not evaluation_mode and not selected_asset.production_eligible:
            raise DirectionError("Selected background is evaluation-only or not owner-accepted.")

        guidance = _retrieve_guidance(
            self.root,
            category=category,
            tone=tone,
            language=language,
            aesthetic=aesthetic,
            background=selected_asset.desired_subject,
            typography=font_style,
            mode=selected_mode,
            writing_format=str(candidate.get("format", "one-liner")),
        )
        warnings: list[str] = []
        if selected_asset.evaluation_only:
            warnings.append("Evaluation-only asset: not cleared for production use.")
        if match_score < 0.60:
            warnings.append(
                "Low or uncertain metadata subject match; verify the actual scene visually."
            )
        if guidance.status != "matched":
            warnings.append(
                "Creative Knowledge Base returned insufficient evidence for the requested tone."
            )
        if selected_asset.provider == "openverse" and selected_asset.license_name.startswith(
            "CC BY "
        ):
            warnings.append(
                "Attribution is required; verify creator and source details before production use."
            )
        if selected_asset.provider == "pixabay":
            warnings.append(
                "Review current Pixabay restrictions and third-party rights before production use."
            )

        reading = max(2, min(12, int(candidate.get("reading_time_seconds", 4))))
        text = str(candidate["display_text"])
        char_count = len(text)
        target_size = _target_typography_size(language, category, char_count)
        family = (
            "Inter"
            if category in {"friendship", "humor", "motivation", "pov"}
            else "Caveat"
            if category == "romance" and char_count <= 48
            else "Cormorant Garamond"
        )
        learned_family = next(
            (
                item
                for item in learned_font_families
                if item in {"Inter", "Caveat", "Cormorant Garamond", "Georgia", "Book Antiqua"}
            ),
            None,
        )
        if learned_family:
            family = learned_family
        font_style = (
            "sans" if family == "Inter" else "handwritten" if family == "Caveat" else "serif"
        )
        italic = family == "Cormorant Garamond" and category in {"romance", "shayari"}
        weight = 550 if category == "humor" else 500
        typography = TypographyDirection(
            style=font_style,
            font_family=family,
            target_size_px=target_size,
            minimum_size_px=48,
            maximum_size_px=100,
            alignment="auto",
            font_weight=weight,
            italic=italic,
            line_height=1.34 if "\n" in text or category == "shayari" else 1.24,
            preferred_anchor="auto",
            line_breaking="Preserve natural phrase boundaries; renderer measures layout.",
            text_color_preference="warm white with measured contrast support",
            contrast_treatment="subtle renderer-selected shadow or scrim only when needed",
            composition_aesthetic=aesthetic,
        )
        duration = min(9.0, max(5.0, reading + 1.2))
        playback = PlaybackDirection(
            duration_seconds=duration,
            trim_start_seconds=0.0,
            trim_end_seconds=(duration if selected_mode == "moving_footage" else None),
            playback_speed=1.0,
            photo_motion="zoom_in" if selected_mode == "animated_photo" else "static",
            motion_start_scale=1.0,
            motion_end_scale=1.055,
        )
        content = ContentDirection(
            candidate_id=candidate_id,
            display_text=str(candidate["display_text"]),
            language=language,
            script=str(candidate.get("script", "unknown")),
            category=category,
            emotional_tone=str(candidate.get("emotional_tone", tone)),
            writing_format=str(candidate.get("format", "one-liner")),
            creative_intent=str(
                candidate.get("creative_intent", "Share a concise relatable thought.")
            ),
            audience_context=str(candidate.get("audience_hint", "Instagram Reels audience")),
            reading_time_seconds=reading,
            word_count=len(str(candidate["display_text"]).split()),
            presentation=str(candidate.get("presentation", "")),
        )
        recorded_overrides = dict(overrides or {})
        if learned_family:
            recorded_overrides["learned_font_family"] = learned_family
        if mode is not None:
            recorded_overrides["background_mode"] = mode
        if asset_id is not None:
            recorded_overrides["background_asset_id"] = asset_id
        decision_method = "local deterministic creative-direction rules"
        if learned_family:
            decision_method += " with a supported owner typography preference"
        if mode is not None or asset_id is not None:
            decision_method += " with explicit gallery mode/asset input"
        visual_grade, visual_effects = _visual_treatment(category, tone)
        return CreativeBrief(
            brief_id=str(uuid.uuid4()),
            schema_version=1,
            created_at=datetime.now(UTC).isoformat(timespec="seconds"),
            content=content,
            creative_intent=content.creative_intent,
            emotional_visual_direction=visual,
            reference_guidance=guidance,
            background=selected_asset,
            typography=typography,
            playback=playback,
            visual_treatment={
                "color_grade": "restrained context grade" if visual_grade else "neutral",
                "grade": visual_grade,
                "effects": visual_effects,
                "selection_basis": "theme and tone rules; no pixel-level scene understanding",
            },
            validation={
                "candidate_accepted": True,
                "asset_exists": True,
                "metadata_subject_score": round(match_score, 3),
            },
            warnings=tuple(warnings),
            overrides=recorded_overrides,
            decision_method=decision_method,
            model_used=None,
            evaluation_mode=evaluation_mode,
        )

    def apply_overrides(self, brief: CreativeBrief, changes: dict[str, object]) -> CreativeBrief:
        """Apply validated human choices while retaining the original decision record."""
        allowed = {
            "alignment",
            "font_family",
            "style",
            "target_size_px",
            "minimum_size_px",
            "maximum_size_px",
            "duration_seconds",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise DirectionError(f"Unsupported creative overrides: {sorted(unknown)}")
        typography_changes = {
            key: value for key, value in changes.items() if key != "duration_seconds"
        }
        typography = replace(brief.typography, **typography_changes)
        playback = (
            replace(brief.playback, duration_seconds=float(changes["duration_seconds"]))
            if "duration_seconds" in changes
            else brief.playback
        )
        return replace(
            brief,
            typography=typography,
            playback=playback,
            overrides={**brief.overrides, **changes},
        )

    def _select_background(
        self,
        candidate: dict[str, Any],
        mode: str | None,
        asset_id: str | None,
        *,
        exclude_asset_ids: set[str] | None = None,
        exclude_asset_hashes: set[str] | None = None,
        learned_background_preferences: tuple[str, ...] = (),
    ) -> tuple[str, BackgroundDirection | None, float, str]:
        blocked_ids = exclude_asset_ids or set()
        blocked_hashes = {value.casefold() for value in exclude_asset_hashes or set()}
        assets = []
        for asset in self._local_assets():
            if asset.asset_id in blocked_ids:
                continue
            asset_hash = str(getattr(asset, "sha256", "") or "").casefold()
            if not asset_hash and getattr(asset, "file_path", None):
                asset_hash = str(_file_sha256(Path(asset.file_path)) or "").casefold()
            if asset_hash and asset_hash in blocked_hashes:
                continue
            assets.append(asset)
        if asset_id:
            assets = [x for x in assets if x.asset_id == asset_id]
        requested_mode = mode
        if requested_mode not in {None, "static_photo", "animated_photo", "moving_footage"}:
            raise DirectionError("Mode must be static_photo, animated_photo, or moving_footage.")
        category = str(candidate.get("primary_category", "")).casefold()
        mode_order = (
            [requested_mode]
            if requested_mode
            else _MODE_BY_CATEGORY.get(
                category, ["static_photo", "moving_footage", "animated_photo"]
            )
        )
        for mode_index, wanted in enumerate(mode_order):
            matches: list[tuple[float, BackgroundDirection]] = []
            for asset in assets:
                actual_mode = (
                    "moving_footage"
                    if asset.media_kind == "video"
                    else ("animated_photo" if wanted == "animated_photo" else "static_photo")
                )
                if actual_mode != wanted:
                    continue
                score, subject_match = _asset_relevance(candidate, asset)
                if asset_id or (subject_match and score >= 0.38):
                    cue_bonus, cue_label = _background_preference_bonus(
                        asset, learned_background_preferences
                    )
                    adjusted = min(1.0, score + cue_bonus)
                    direction = _direction_from_asset(asset, wanted, adjusted)
                    if cue_label:
                        direction = replace(
                            direction,
                            selection_reason=(
                                direction.selection_reason
                                + f" Soft owner-feedback cue: {cue_label}."
                            ),
                        )
                    matches.append((adjusted, direction))
            if matches:
                score, result = max(matches, key=lambda item: item[0])
                if mode_index:
                    result = replace(
                        result,
                        fallback_used=True,
                        selection_reason=(
                            f"Preferred mode unavailable; used {wanted}. "
                            f"Metadata-only score {score:.2f}; no visual subject detection."
                        ),
                    )
                return (
                    wanted,
                    result,
                    score,
                    result.selection_reason,
                )
        return requested_mode or "static_photo", None, 0.0, "No local eligible match."

    def _local_assets(self) -> list[Any]:
        assets = [
            item
            for item in self.backgrounds.list()
            if item.file_path and Path(item.file_path).is_file()
        ]
        gallery = (
            self.root
            / "references"
            / "reports"
            / "static-renderer-gallery"
            / "creative-review"
            / "gallery.json"
        )
        if gallery.is_file():
            for record in json.loads(gallery.read_text(encoding="utf-8")).get("records", []):
                path = gallery.parent / "sources" / str(record["source_path"])
                if not path.is_file():
                    continue
                width, height = (int(x) for x in record["download_dimensions"])
                assets.append(
                    SimpleNamespace(
                        asset_id=str(record["id"]),
                        provider="pexels",
                        provider_asset_id=str(record["id"]),
                        media_kind="photo",
                        query=str(record.get("aesthetic", "")),
                        listing_url=str(record["page"]),
                        creator=str(record["author"]),
                        license_name=str(record["license"]),
                        license_url="https://www.pexels.com/license/",
                        width=width,
                        height=height,
                        duration_seconds=None,
                        tags=tuple(_terms(str(record.get("aesthetic", "")))),
                        title=str(record["title"]),
                        creative_concept=str(record["aesthetic"]),
                        emotional_tone=str(record["aesthetic"]),
                        category=_aesthetic_category(str(record["aesthetic"])),
                        file_path=str(path.resolve()),
                        suitability_score=0.55,
                        review_status="downloaded",
                        production_eligible=False,
                    )
                )
        return assets


_MODE_BY_CATEGORY: dict[str, list[str]] = {
    "heartbreak": ["moving_footage", "static_photo", "animated_photo"],
    "romance": ["moving_footage", "static_photo", "animated_photo"],
    "friendship": ["moving_footage", "animated_photo", "static_photo"],
    "humor": ["static_photo", "animated_photo", "moving_footage"],
    "nostalgia": ["static_photo", "moving_footage", "animated_photo"],
    "motivation": ["moving_footage", "static_photo", "animated_photo"],
    "shayari": ["static_photo", "animated_photo", "moving_footage"],
    "pov": ["animated_photo", "moving_footage", "static_photo"],
}


def _background_preference_bonus(
    asset: Any, preferences: tuple[str, ...]
) -> tuple[float, str | None]:
    if not preferences:
        return 0.0, None
    metadata = " ".join(
        str(value)
        for value in (
            getattr(asset, "title", ""),
            getattr(asset, "creative_concept", ""),
            getattr(asset, "category", ""),
            getattr(asset, "emotional_tone", ""),
            *getattr(asset, "tags", ()),
        )
        if value
    ).casefold()
    tokens = set(_TRAIT_LABEL.sub(" ", metadata).split())
    for preference in preferences:
        cue_tokens = set(_TRAIT_LABEL.sub(" ", preference.casefold()).split())
        cue_tokens -= {"scene", "background", "video", "photo", "the", "and", "with"}
        if len(cue_tokens) >= 2 and len(cue_tokens.intersection(tokens)) >= 2:
            return 0.035, preference
    return 0.0, None


def _asset_relevance(candidate: dict[str, Any], asset: Any) -> tuple[float, bool]:
    category = _canonical_category(str(candidate.get("primary_category", "")))
    asset_category = _canonical_category(str(getattr(asset, "category", "")))
    if asset_category and asset_category != category:
        generic_pairs = {
            ("life", "pov"),
            ("pov", "life"),
            ("life", "motivation"),
            ("romance", "shayari"),
            ("shayari", "romance"),
        }
        if (asset_category, category) not in generic_pairs:
            return 0.0, False
    tone = str(candidate.get("emotional_tone", "")).casefold()
    text_terms = {
        _SYNONYMS.get(x, x)
        for x in _terms(
            " ".join(
                (
                    category,
                    tone,
                    str(candidate.get("creative_intent", "")),
                    str(candidate.get("display_text", "")),
                )
            )
        )
    }
    asset_source_terms = {
        _SYNONYMS.get(x, x)
        for x in _terms(
            " ".join(
                (
                    str(getattr(asset, "title", "")),
                    str(getattr(asset, "category", "")),
                    str(getattr(asset, "emotional_tone", "")),
                    *tuple(getattr(asset, "tags", ())),
                )
            )
        )
    }
    asset_intent_terms = {
        _SYNONYMS.get(x, x)
        for x in _terms(
            " ".join(
                (str(getattr(asset, "query", "")), str(getattr(asset, "creative_concept", "")))
            )
        )
    }
    subject_terms = {_SYNONYMS.get(x, x) for x in _SUBJECT_TERMS.get(category, {category})}
    subject_overlap = subject_terms & asset_source_terms
    context_overlap = text_terms & asset_source_terms
    query_overlap = text_terms & asset_intent_terms
    aesthetic_overlap = {_SYNONYMS.get(x, x) for x in _AESTHETIC_TERMS.get(category, set())} & (
        asset_source_terms | asset_intent_terms
    )
    # Provider quality is only a small tie breaker. It cannot rescue a subject mismatch.
    score = min(
        1.0,
        0.68 * min(1.0, len(subject_overlap) / 2)
        + 0.17 * min(1.0, len(context_overlap) / 2)
        + 0.10 * min(1.0, len(query_overlap) / 2)
        + 0.02 * min(1.0, len(aesthetic_overlap) / 2)
        + 0.05 * min(1.0, float(getattr(asset, "suitability_score", 0))),
    )
    return score, bool(subject_overlap)


def _terms(text: str) -> list[str]:
    return [x for x in _TRAIT_LABEL.sub(" ", text.casefold()).split() if len(x) > 2]


def _canonical_category(value: str) -> str:
    normalized = _SYNONYMS.get(value.casefold().strip(), value.casefold().strip())
    return {
        "romantic": "romance",
        "humorous": "humor",
        "humour": "humor",
        "nostalgic": "nostalgia",
        "reflective": "life",
        "student": "pov",
    }.get(normalized, normalized)


def _aesthetic_category(value: str) -> str:
    normalized = value.casefold()
    for word, category in (
        ("friend", "friendship"),
        ("romantic", "romance"),
        ("humor", "humor"),
        ("humour", "humor"),
        ("nostalg", "nostalgia"),
        ("student", "pov"),
        ("first-person", "pov"),
        ("relatable", "life"),
        ("reflective", "life"),
        ("solitary", "life"),
        ("peaceful", "life"),
        ("travel", "motivation"),
        ("lonely", "heartbreak"),
    ):
        if word in normalized:
            return category
    first = re.split(r"[/|,]", normalized, maxsplit=1)[0]
    return _canonical_category(first.strip().split(" ", 1)[0])


def _retrieve_guidance(
    root: Path,
    *,
    category: str,
    tone: str,
    language: str,
    aesthetic: str,
    background: str,
    typography: str,
    mode: str,
    writing_format: str,
) -> ReferenceGuidance:
    retrieval: dict[str, dict[str, object]] = {}
    groups = (
        ("content_emotion", {"category": category, "emotion": tone}),
        ("language", {"language": language}),
        ("aesthetic_composition", {"aesthetic": aesthetic, "composition": aesthetic}),
        ("typography", {"typography": typography}),
        ("background_motion", {"background": background, "motion": mode}),
    )
    for group, filters in groups:
        try:
            result = query_knowledge(root, dict(filters), limit=4)
        except (OSError, ValueError, RuntimeError):
            continue
        for row in result.get("results", []):
            profile = row.get("profile", {})
            support = int(profile.get("support_count", 0))
            labels = []
            for item in profile.get("signature", []) + profile.get("shared_features", []):
                count = int(item.get("support_count", support))
                if count >= 3:
                    labels.append(
                        f"{item.get('dimension')}:{item.get('attribute')}={item.get('value')}"
                    )
            if support >= 3 and labels:
                current = retrieval.setdefault(
                    group,
                    {
                        "group": group,
                        "matched_filters": [],
                        "support_count": 0,
                        "traits": [],
                        "confidence": 0.0,
                    },
                )
                current["matched_filters"] = sorted(
                    set(current["matched_filters"]) | set(row.get("matched_filters", []))
                )
                current["support_count"] = max(int(current["support_count"]), support)
                current["traits"] = list(dict.fromkeys([*current["traits"], *labels]))[:8]
                current["confidence"] = round(
                    len(current["matched_filters"]) / max(1, len(filters)), 3
                )
    writing = retrieve_sanitized_context(
        root, category=category, emotional_tone=tone, language=language, format=writing_format
    )
    if writing:
        retrieval["writing_structure"] = {
            "group": "writing_structure",
            "matched_filters": ["language", "category"],
            "support_count": max(int(x["support_count"]) for x in writing),
            "traits": [str(x["trait"]) for x in writing],
            "confidence": 0.0,
            "scope": "category-specific"
            if not any(str(x["trait"]).startswith("language-level ") for x in writing)
            else "language-level fallback",
        }
    retrieval_items = list(retrieval.values())
    combined = tuple(dict.fromkeys(trait for item in retrieval_items for trait in item["traits"]))
    support = max((int(item["support_count"]) for item in retrieval_items), default=0)
    status = "matched" if retrieval_items else "insufficient_evidence"
    return ReferenceGuidance(
        status=status,
        filters={
            "category": category,
            "emotion": tone,
            "language": language,
            "aesthetic": aesthetic,
            "background": background,
            "typography": typography,
            "motion": mode,
        },
        support_count=max(3, support) if retrieval else 0,
        traits=combined[:16],
        note=(
            "Sanitized local aggregate traits; descriptive evidence, not an effectiveness claim."
            if retrieval
            else "No recurring profile met the three-reference support threshold."
        ),
        retrieval=tuple(retrieval_items),
    )


def _direction_from_asset(asset: Any, mode: str, score: float) -> BackgroundDirection:
    path = Path(str(asset.file_path)).resolve()
    is_video = asset.media_kind == "video"
    if is_video:
        dimensions = (int(asset.width), int(asset.height))
    else:
        try:
            with Image.open(path) as image:
                dimensions = image.size
        except (OSError, ValueError) as exc:
            raise DirectionError(f"Cannot inspect local background {asset.asset_id}.") from exc
    evaluation_only = asset.review_status != "accepted"
    asset_hash = getattr(asset, "sha256", None) or _file_sha256(path)
    authorization_status = (
        "production_authorized"
        if bool(asset.production_eligible)
        else "rejected"
        if asset.review_status == "rejected"
        else "not_authorized_pending_owner_acceptance"
    )
    restrictions = tuple(str(value) for value in getattr(asset, "warnings", ()) if value)
    reason = (
        f"Metadata-only score {score:.2f}; visual content and text-safe regions "
        "require human review."
    )
    return BackgroundDirection(
        mode=mode,
        desired_subject=asset.creative_concept or asset.title or asset.query,
        atmosphere=asset.emotional_tone or "natural",
        search_concepts=tuple(asset.tags[:8]),
        asset_id=asset.asset_id,
        provider=asset.provider,
        source_path=str(path),
        source_page=asset.listing_url,
        creator=asset.creator,
        license_name=asset.license_name,
        license_url=asset.license_url,
        dimensions=(int(dimensions[0]), int(dimensions[1])),
        source_duration_seconds=asset.duration_seconds,
        relevance_score=score,
        selection_reason=reason,
        evaluation_only=evaluation_only,
        production_eligible=bool(asset.production_eligible),
        asset_sha256=str(asset_hash) if asset_hash else None,
        review_status=str(asset.review_status),
        authorization_status=authorization_status,
        usage_restrictions=restrictions,
    )


def _file_sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        return digest.hexdigest()
    except OSError:
        return None


def run_phase12_gallery(project_root: Path) -> Path:
    """Autonomously direct and render nine saved candidates for private visual review."""
    root = project_root.resolve()
    output = root / "references" / "reports" / "creative-direction" / "phase12-review"
    output.mkdir(parents=True, exist_ok=True)
    candidate_ids = [
        "bbfcb1c9-a3be-4300-8231-4cdbf515c0cb",
        "aff817ea-50d3-4dbb-b9ee-71bec8f0903e",
        "bc84691f-62ed-403f-8a2c-31f66d9d3b81",
        "5130b1aa-b1f9-48db-8ccb-087a9841165c",
        "84e9f8bf-8c8e-4fc3-b301-362ab05164bc",
        "287928b9-73ff-474d-8a49-6389db46e2bf",
        "3a8b72e0-a2e7-4035-bf18-c66053697ab7",
        "05981d60-9bbf-41ca-bf31-5c4a0186a31b",
        "af3f1af2-62fd-4342-a180-531e955d38aa",
    ]
    engine = CreativeDirectionEngine(root)
    records: list[dict[str, Any]] = []
    used_assets: set[str] = set()
    media_tools = resolve_media_tools()
    with ReelRenderer(root, media_tools) as renderer:
        for index, candidate_id in enumerate(candidate_ids, 1):
            brief = engine.create_brief(
                candidate_id, evaluation_mode=True, exclude_asset_ids=used_assets
            )
            used_assets.add(brief.background.asset_id)
            brief_path = output / f"brief-{index:02}.json"
            brief_path.write_text(brief.to_json(), encoding="utf-8")
            refined = output / "refined"
            refined.mkdir(exist_ok=True)
            video_path = refined / f"reel-{index:02}.mp4"
            request = composition_request(
                brief,
                video_path,
                diagnostics_dir=refined / "diagnostics" / f"{index:02}",
                overwrite=True,
            )
            result = renderer.render(request)
            midpoint = decode_frame(video_path, brief.playback.duration_seconds / 2, media_tools)
            full_frame_name = f"reel-{index:02}-frame-1080x1920.jpg"
            mobile_name = f"reel-{index:02}-mobile-360x640.jpg"
            midpoint.save(refined / full_frame_name, quality=94, subsampling=0)
            midpoint.resize((360, 640), Image.Resampling.LANCZOS).save(
                refined / mobile_name, quality=92, subsampling=0
            )
            previous = output / f"reel-{index:02}-cover.jpg"
            comparison_name = f"comparison-{index:02}-before-after.jpg"
            if previous.is_file():
                old = (
                    Image.open(previous).convert("RGB").resize((540, 960), Image.Resampling.LANCZOS)
                )
                new = midpoint.resize((540, 960), Image.Resampling.LANCZOS)
                comparison = Image.new("RGB", (1080, 1000), "#111419")
                comparison.paste(old, (0, 40))
                comparison.paste(new, (540, 40))
                from PIL import ImageDraw

                draw = ImageDraw.Draw(comparison)
                draw.text((16, 12), "Previous", fill="white")
                draw.text((556, 12), "Autonomous refinement", fill="white")
                comparison.save(refined / comparison_name, quality=93, subsampling=0)
            comp = result.get("composition", {})
            selected = comp.get("selected", {})
            readability = selected.get("readability", {})
            if isinstance(readability, list):
                readability = readability[0] if readability else {}
            render_data = result.get("render", result)
            validation = render_data.get("validation", {}) if isinstance(render_data, dict) else {}
            records.append(
                {
                    "index": index,
                    "candidate_id": candidate_id,
                    "mode": brief.background.mode,
                    "brief": brief_path.name,
                    "video": f"refined/{video_path.name}",
                    "frame_1080": f"refined/{full_frame_name}",
                    "mobile_360": f"refined/{mobile_name}",
                    "comparison": f"refined/{comparison_name}" if previous.is_file() else None,
                    "candidate": brief.content.to_dict()
                    if hasattr(brief.content, "to_dict")
                    else {
                        "language": brief.content.language,
                        "category": brief.content.category,
                        "display_text": brief.content.display_text,
                    },
                    "background": brief.background.__dict__,
                    "typography": brief.typography.__dict__,
                    "guidance": brief.reference_guidance.__dict__,
                    "warnings": list(brief.warnings),
                    "autonomous": not brief.overrides,
                    "contrast": {
                        "ratio_10th_percentile": readability.get("contrast_ratio_10th_percentile"),
                        "target": readability.get("threshold"),
                        "passes": (
                            isinstance(
                                readability.get("contrast_ratio_10th_percentile"), (int, float)
                            )
                            and isinstance(readability.get("threshold"), (int, float))
                            and readability["contrast_ratio_10th_percentile"]
                            >= readability["threshold"]
                        ),
                        "temporal_sample_seconds": comp.get("temporal_sampling", {}).get(
                            "output_seconds", []
                        ),
                    },
                    "selected_composition": {
                        "position": selected.get("position"),
                        "alignment": selected.get("alignment"),
                        "font_family": selected.get("font_family"),
                        "font_size": selected.get("actual_font_size"),
                        "text_bounds": selected.get("normalized_bounds"),
                    },
                    "render": {
                        "validation": validation,
                        "full_decode": validation.get("full_decode"),
                    },
                }
            )
    (output / "gallery.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "rendered_count": len(records),
                "autonomous_asset_count": len(used_assets),
                "records": records,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_html(output, records)
    return output / "index.html"


def _write_html(output: Path, records: list[dict[str, Any]]) -> None:
    cards = []
    for item in records:
        content = item["candidate"]
        background = item["background"]
        guidance = item["guidance"]
        validation = item["render"].get("validation", {})
        warnings = "".join(f"<li>{html.escape(str(value))}</li>" for value in item["warnings"])
        card = (
            "<article>"
            f"<video controls playsinline preload='metadata' "
            f"src='{html.escape(item['video'])}'></video>"
            f"<h2>{item['index']:02} | {html.escape(content['language'])} | "
            f"{html.escape(content['category'])}</h2>"
            f"<p class='copy'>{html.escape(content['display_text'])}</p>"
            f"<img class='mobile' src='{html.escape(item['mobile_360'])}' "
            "alt='360 by 640 encoded frame'>"
        )
        card += (
            "<details><summary>1080 × 1920 encoded midpoint</summary>"
            f"<img class='full-resolution' src='{html.escape(item['frame_1080'])}' "
            "alt='Full-resolution encoded midpoint'></details>"
        )
        if item.get("comparison"):
            card += (
                f"<img class='comparison' src='{html.escape(item['comparison'])}' "
                "alt='Previous versus autonomous refinement'>"
            )
        guidance_groups = ", ".join(str(x.get("group")) for x in guidance.get("retrieval", []))
        card += (
            f"<p>{html.escape(item['mode'])} | {html.escape(background['asset_id'])} | "
            f"{html.escape(item['typography']['font_family'])} | "
            f"metadata match {background['relevance_score']:.2f}</p>"
            f"<p>Source: <a href='{html.escape(background['source_page'])}'>"
            f"{html.escape(background['creator'])}</a> | "
            f"{html.escape(background['license_name'])} | "
            f"{background['dimensions'][0]}x{background['dimensions'][1]}</p>"
            f"<p>Direction: {html.escape(background['selection_reason'])} "
            f"Knowledge Base: {html.escape(guidance['status'])} "
            f"({guidance['support_count']} supporting references).</p>"
            f"<p>FFprobe/decode: {html.escape(str(validation.get('valid', 'see report')))} | "
            f"{html.escape(str(validation.get('width', '?')))}x"
            f"{html.escape(str(validation.get('height', '?')))} | "
            f"{html.escape(str(validation.get('duration_seconds', '?')))} s | "
            f"contrast p10 {html.escape(str(item['contrast'].get('ratio_10th_percentile')))}:1 "
            f"target {html.escape(str(item['contrast'].get('target')))} across samples "
            f"{html.escape(str(item['contrast'].get('temporal_sample_seconds')))}</p>"
            f"<p>Layout: {html.escape(str(item['selected_composition']))}</p>"
            f"<p>Guidance groups: {html.escape(guidance_groups)}. "
            f"Automated metadata matching only; confirm background subject visually.</p>"
            f"<ul>{warnings}</ul></article>"
        )
        cards.append(card)
    (output / "index.html").write_text(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ReelStudio Phase 12 creative direction</title><style>"
        "body{margin:0;background:#101216;color:#f5f1e9;font:16px/1.5 system-ui}"
        "main{max-width:1500px;margin:auto;padding:24px}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:20px}"
        "article{padding:16px;background:#1b1f24;border-radius:12px}"
        "video{width:100%;aspect-ratio:9/16;background:#08090a}"
        ".copy{font:20px/1.5 Georgia,serif}"
        ".mobile{display:block;width:min(100%,360px);height:auto;margin:12px auto}"
        ".full-resolution{display:block;width:min(100%,540px);height:auto;margin:12px auto}"
        ".comparison{display:block;width:100%;height:auto;margin:12px auto}"
        "a{color:#a9dfd0}li{color:#e8c58c}"
        "</style></head><body><main><h1>Phase 12: local creative direction</h1>"
        "<p>Nine saved candidates directed locally with no supplied background, mode, typography, "
        "or layout overrides. The previous covers are compared with new encoded midpoints. "
        "Each card includes a mobile preview, technical validation, contrast summary and retrieval "
        "groups. Metadata matching is not semantic vision; "
        "evaluation assets are not production-cleared.</p>"
        "<section class='grid'>" + "".join(cards) + "</section></main></body></html>",
        encoding="utf-8",
    )


def _visual_treatment(category: str, tone: str) -> tuple[dict[str, float], dict[str, float]]:
    """Choose a restrained context grade without claiming visual scene understanding."""
    key = f"{category} {tone}".casefold()
    if any(word in key for word in ("nostalgia", "nostalgic", "memory")):
        return (
            {"warmth": 0.12, "saturation": 0.91, "contrast": 1.03, "highlights": -0.06},
            {"vignette": 0.055},
        )
    if any(word in key for word in ("heartbreak", "melancholic", "sadness")):
        return (
            {"warmth": -0.05, "saturation": 0.90, "contrast": 1.04, "highlights": -0.04},
            {"vignette": 0.035},
        )
    if any(word in key for word in ("romance", "romantic", "intimacy")):
        return ({"warmth": 0.09, "saturation": 0.96, "contrast": 1.03}, {})
    if any(word in key for word in ("humor", "playful", "pov")):
        return ({"saturation": 1.05, "contrast": 1.03}, {})
    if any(word in key for word in ("reflective", "life", "friendship")):
        return ({"saturation": 0.94, "contrast": 1.02}, {})
    return {}, {}


def _target_typography_size(language: str, category: str, char_count: int) -> int:
    """Keep adaptive targets inside the brief's measured renderer bounds."""
    target = 82 if char_count <= 36 else 74 if char_count <= 66 else 60 if char_count <= 102 else 50
    if category == "shayari" and char_count <= 110:
        target = 62
    elif category == "motivation" and char_count <= 80:
        target = 68
    elif language == "Hindi":
        target = round(target * 0.94)
    return max(48, min(100, target))
