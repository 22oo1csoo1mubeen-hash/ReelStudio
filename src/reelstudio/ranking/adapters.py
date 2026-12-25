"""Read existing local candidate, brief, assessment and recommendation records."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from reelstudio.creativity.integrity import load_reference_text_hashes
from reelstudio.creativity.store import ContentStore
from reelstudio.originality.engine import OriginalityEngine
from reelstudio.originality.fingerprinting import fingerprint_from_record
from reelstudio.originality.store import CreativeMemory
from reelstudio.quality.store import QualityStore
from reelstudio.ranking.models import CandidateRecord


def load_candidate_record(project_root: Path, candidate_id: str) -> CandidateRecord:
    """Join existing local stores by stable identity; never infer missing provenance."""
    record = ContentStore(project_root).get_candidate(candidate_id)
    if record is None:
        raise ValueError("Saved candidate was not found.")
    text = str(record.get("display_text") or record.get("text") or "")
    assessment_rows = _assessments(QualityStore(project_root), candidate_id)
    assessment = _merge_assessments(assessment_rows)
    brief_path = _find_brief(project_root, candidate_id)
    brief: dict[str, Any] = {}
    composition: dict[str, Any] = {}
    if brief_path is not None:
        brief = json.loads(brief_path.read_text(encoding="utf-8"))
        composition_path = _composition_path(brief_path)
        if composition_path.is_file():
            composition = json.loads(composition_path.read_text(encoding="utf-8"))
    content = brief.get("content", {})
    bg = brief.get("background", {})
    playback = brief.get("playback", {})
    selected = composition.get("selected", {})
    assessment_evidence = assessment.get("evidence", {}) if assessment else {}
    music = assessment_evidence.get("music_recommendation", {})
    if not music:
        music_check = (
            next(
                (
                    check
                    for check in assessment.get("checks", [])
                    if check.get("check_id") == "music.named_recommendation"
                ),
                {},
            )
            if assessment
            else {}
        )
        if music_check.get("evidence", {}).get("title"):
            music = {
                "options": [
                    {
                        "track_title": music_check["evidence"].get("title"),
                        "artist_name": music_check["evidence"].get("artist"),
                        "mood": music_check["evidence"].get("editorial_mood", ""),
                        "availability_status": music_check["evidence"].get(
                            "availability_status", "unknown"
                        ),
                        "licensing_note": music_check["evidence"].get("rights_status", "unknown"),
                    }
                ]
            }
    originality_check = (
        next(
            (
                check
                for check in assessment.get("checks", [])
                if check.get("check_id") == "originality.history"
            ),
            {},
        )
        if assessment
        else {}
    )

    originality = dict(originality_check.get("evidence", {}))
    fingerprint = fingerprint_from_record(record)
    eligible_history = [
        previous
        for previous in CreativeMemory(project_root).history(
            limit=100, states=("selected", "exported", "published")
        )
        if previous.fingerprint_id not in {candidate_id, fingerprint.fingerprint_id}
    ]
    if eligible_history:
        evaluation = OriginalityEngine().evaluate(
            fingerprint,
            eligible_history,
            reference_text_hashes=load_reference_text_hashes(project_root),
        )
        originality = {
            "decision": evaluation.decision,
            "comparison_count": len(evaluation.matches),
            "signal_count": sum(len(match.signals) for match in evaluation.matches),
            "comparisons": [
                {
                    "compared_id": match.compared_id,
                    "decision": match.decision,
                    "reasons": list(match.reasons),
                    "signals": [
                        {
                            "dimension": signal.dimension,
                            "score": signal.score,
                            "confidence": signal.confidence,
                        }
                        for signal in match.signals
                    ],
                }
                for match in evaluation.matches
            ],
            "history_scope": "selected_exported_published",
        }
    else:
        originality = {
            "decision": "not_assessed",
            "comparison_count": 0,
            "reason": "No selected, exported or owner-confirmed published comparison exists.",
        }
    rendered_path = str(composition.get("render", {}).get("video", ""))
    render = {"path": rendered_path, "composition_path": str(brief_path) if brief_path else None}
    revision_material = json.dumps(
        {
            "candidate_id": candidate_id,
            "text": text,
            "brief_id": brief.get("brief_id"),
            "render": rendered_path,
            "render_sha256": _file_hash(Path(rendered_path))
            if rendered_path and Path(rendered_path).is_file()
            else None,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    revision_id = (
        f"{candidate_id}:r-{hashlib.sha256(revision_material.encode('utf-8')).hexdigest()[:12]}"
    )
    assessment = _bind_assessment(assessment, revision_id, text, rendered_path)
    return CandidateRecord(
        candidate_id=candidate_id,
        revision_id=revision_id,
        text=text,
        language=str(record.get("language", content.get("language", ""))),
        script=str(record.get("script", content.get("script", "Latin"))).title(),
        category=str(record.get("primary_category", content.get("category", ""))),
        tone=str(record.get("emotional_tone", content.get("emotional_tone", ""))),
        writing_format=str(record.get("format", content.get("writing_format", ""))),
        concept_id=str(record.get("concept_id", "")) or None,
        lifecycle="rejected" if record.get("record_status") == "rejected" else "evaluated",
        quality_assessment=assessment,
        originality=originality,
        background={
            "asset_id": bg.get("asset_id"),
            "mode": bg.get("mode"),
            "scene_category": bg.get("subject_category"),
            "description": bg.get("desired_subject"),
            "sha256": bg.get("sha256"),
            "provider": bg.get("provider"),
            "provenance": bg.get("source_page"),
            "license": bg.get("license_name"),
            "production_eligible": bg.get("production_eligible") is True,
            "authorized": bg.get("production_eligible") is True
            and not bg.get("evaluation_only", False),
            "evaluation_only": bool(bg.get("evaluation_only", False)),
            "atmosphere": bg.get("atmosphere"),
        },
        typography={
            **selected,
            "font_family": brief.get("typography", {}).get("font_family"),
            "safe_area_ok": composition.get("validation", {}).get("safe_area_ok"),
            "background_mode": bg.get("mode"),
            "contrast_ratio": selected.get("readability", {}).get("contrast_ratio_10th_percentile"),
            "duration_seconds": playback.get("duration_seconds"),
        },
        music_recommendation=music if isinstance(music, dict) else {},
        render=render,
        source_authorized=(
            bg.get("production_eligible") is True and not bg.get("evaluation_only", False)
        ),
    )


def load_brief_candidate(project_root: Path, brief_path: Path) -> CandidateRecord:
    """Load an existing private evaluation brief as a clearly ineligible snapshot."""
    brief = json.loads(brief_path.read_text(encoding="utf-8"))
    content = brief.get("content", {})
    candidate_id = str(content.get("candidate_id", ""))
    if not candidate_id or not content.get("display_text"):
        raise ValueError("Evaluation brief lacks its candidate identity or text.")
    composition_path = _composition_path(brief_path)
    composition = (
        json.loads(composition_path.read_text(encoding="utf-8"))
        if composition_path.is_file()
        else {}
    )
    assessment = _merge_assessments(_assessments(QualityStore(project_root), candidate_id))
    checks = assessment.get("checks", []) if assessment else []
    originality_check = next(
        (row for row in checks if row.get("check_id") == "originality.history"), {}
    )
    selected = composition.get("selected", {})
    background = brief.get("background", {})
    video = str(composition.get("render", {}).get("video", ""))
    cover = str(composition.get("render", {}).get("cover", ""))
    reel_stem = brief_path.name.removesuffix(".brief.json")
    preview_frames = [
        str(brief_path.with_name(f"{reel_stem}-{label}-mobile.jpg"))
        for label in ("early", "middle", "late")
    ]
    revision_source = f"{candidate_id}\0{content['display_text']}\0{video}"
    revision_id = (
        f"{candidate_id}:r-{hashlib.sha256(revision_source.encode('utf-8')).hexdigest()[:12]}"
    )
    assessment = _bind_assessment(assessment, revision_id, str(content["display_text"]), video)
    return CandidateRecord(
        candidate_id=candidate_id,
        revision_id=revision_id,
        text=str(content["display_text"]),
        language=str(content.get("language", "")),
        script=str(content.get("script", "Latin")).title(),
        category=str(content.get("category", "")),
        tone=str(content.get("emotional_tone", "")),
        writing_format=str(content.get("writing_format", "")),
        lifecycle="evaluated",
        quality_assessment=assessment,
        originality=dict(originality_check.get("evidence", {})),
        music_recommendation=(
            assessment.get("evidence", {}).get("music_recommendation", {})
            if isinstance(assessment.get("evidence", {}), dict)
            else {}
        ),
        background={
            "asset_id": background.get("asset_id"),
            "mode": background.get("mode"),
            "scene_category": background.get("subject_category"),
            "description": background.get("desired_subject"),
            "provenance": background.get("source_page"),
            "production_eligible": background.get("production_eligible") is True,
            "authorized": False,
            "evaluation_only": True,
            "atmosphere": background.get("atmosphere"),
        },
        typography={
            **selected,
            "font_family": brief.get("typography", {}).get("font_family"),
            "safe_area_ok": composition.get("validation", {}).get("safe_area_ok"),
            "contrast_ratio": selected.get("readability", {}).get("contrast_ratio_10th_percentile"),
        },
        render={
            "path": video,
            "cover": cover,
            "preview_frames": preview_frames,
            "composition_path": str(composition_path),
        },
        source_authorized=False,
    )


def _assessments(store: QualityStore, candidate_id: str) -> list[dict[str, Any]]:
    with store._connect() as db:
        rows = db.execute(
            "SELECT payload_json FROM quality_assessments WHERE candidate_id=? "
            "ORDER BY assessed_at,assessment_id",
            (candidate_id,),
        ).fetchall()
    return [json.loads(row[0]) for row in rows]


def _merge_assessments(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if not rows:
        return {}
    # Keep latest stage-specific checks, without treating an older assessment as fresh for a
    # different rendered asset. A matching asset can contribute both pre and post checks.
    latest_post = next((row for row in reversed(rows) if row.get("stage") == "post_render"), None)
    latest_pre = next((row for row in reversed(rows) if row.get("stage") == "pre_render"), None)
    if latest_post is None:
        return latest_pre or rows[-1]
    post_asset = latest_post.get("rendered_asset_id")
    if latest_pre and latest_pre.get("rendered_asset_id") in {None, post_asset}:
        checks = list(latest_pre.get("checks", [])) + [
            check
            for check in latest_post.get("checks", [])
            if check.get("check_id")
            not in {row.get("check_id") for row in latest_pre.get("checks", [])}
        ]
        return {
            **latest_post,
            "checks": checks,
            "overall_score": latest_pre.get("overall_score"),
            "coverage": latest_pre.get("coverage", {}),
            "pre_assessment_id": latest_pre.get("assessment_id"),
            "post_assessment_id": latest_post.get("assessment_id"),
        }
    return latest_post


def _find_brief(root: Path, candidate_id: str) -> Path | None:
    for base in (
        root / "references" / "reports" / "quality-assessment" / "phase17-review" / "reels",
        root / "references" / "reports" / "creative-direction" / "phase12-review",
    ):
        for path in sorted(base.glob("*.brief.json")) + sorted(base.glob("brief-*.json")):
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if raw.get("content", {}).get("candidate_id") == candidate_id:
                    return path
            except (OSError, json.JSONDecodeError):
                continue
    return None


def _composition_path(brief_path: Path) -> Path:
    """Resolve Phase 12 and Phase 17 naming without guessing unrelated files."""
    if brief_path.name.endswith(".brief.json"):
        return brief_path.with_name(
            brief_path.name.removesuffix(".brief.json") + ".composition.json"
        )
    if brief_path.name.startswith("brief-") and brief_path.suffix == ".json":
        return brief_path.with_name(
            "reel-"
            + brief_path.name.removeprefix("brief-").removesuffix(".json")
            + ".composition.json"
        )
    return brief_path.with_suffix(".composition.json")


def _bind_assessment(
    assessment: dict[str, Any], revision_id: str, text: str, render_path: str
) -> dict[str, Any]:
    """Use linked evidence hashes to associate checks with the exact text/render revision."""
    if not assessment:
        return {}
    evidence = assessment.get("evidence", {})
    expected_text = evidence.get("text_sha256") if isinstance(evidence, dict) else None
    expected_render = evidence.get("encoded_sha256") if isinstance(evidence, dict) else None
    text_matches = expected_text == hashlib.sha256(text.encode("utf-8")).hexdigest()
    render_hash = (
        _file_hash(Path(render_path)) if render_path and Path(render_path).is_file() else None
    )
    render_matches = bool(render_hash and expected_render == render_hash)
    is_post_render = assessment.get("stage") == "post_render"
    matched = text_matches and (render_matches if is_post_render else True)
    if not matched and is_post_render:
        return {
            "candidate_id": assessment.get("candidate_id"),
            "stage": assessment.get("stage"),
            "checks": [],
            "coverage": {"ratio": 0.0, "required_unassessed": 1},
            "revision_binding": {
                "revision_id": revision_id,
                "matched": False,
                "text_hash_matched": text_matches,
                "render_hash_matched": render_matches if is_post_render else None,
                "reason": (
                    "Stored post-render evidence does not hash-match this exact "
                    "content/render revision."
                ),
            },
        }
    return {
        **assessment,
        "revision_id": revision_id,
        "revision_binding": {
            "revision_id": revision_id,
            "matched": matched,
            "text_hash_matched": text_matches,
            "render_hash_matched": render_matches if is_post_render else None,
            "evidence_id": evidence.get("evidence_id") if isinstance(evidence, dict) else None,
            "reason": None if matched else "Pre-render assessment lacks a linked text hash.",
        },
    }


def _file_hash(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None
