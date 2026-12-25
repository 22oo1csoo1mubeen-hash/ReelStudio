"""Private, local-only review page for persisted Phase 18 ranking sessions."""

from __future__ import annotations

import html
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from reelstudio.direction.models import CreativeBrief, composition_request
from reelstudio.music.store import MusicStore
from reelstudio.quality.engine import QualityEngine
from reelstudio.quality.evidence import build_evidence
from reelstudio.quality.models import AssessmentInput
from reelstudio.quality.store import QualityStore
from reelstudio.ranking.adapters import load_brief_candidate
from reelstudio.ranking.corrections import (
    adjust_brief_typography,
    apply_revision,
    plan_corrections,
    recommend_music_alternative,
)
from reelstudio.ranking.models import CandidateRecord
from reelstudio.ranking.store import RankingStore
from reelstudio.rendering.tools import resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer


def write_ranking_gallery(root: Path) -> Path:
    store = RankingStore(root)
    session = store.latest_session()
    output = (
        root / "references" / "reports" / "ranking-regeneration" / "phase18-review" / "index.html"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    if session is None:
        body = (
            "<p>No persisted ranking sessions are available. Run "
            "<code>reel rank pool</code> first.</p>"
        )
    else:
        _record_music_correction(root, store, session)
        _record_typography_correction(root, store, session)
        _record_blocked_background_correction(store, session)
        body = _session_html(session, store)
    document = (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ReelStudio Phase 18 - Private ranking review</title><style>"
        "body{margin:0;background:#111;color:#eee;font:16px/1.55 system-ui,sans-serif}"
        "main{max-width:1200px;margin:auto;padding:30px}h1,h2{font-family:Georgia,serif}"
        ".notice{padding:14px;background:#28251e;border-left:4px solid #d1ad68}"
        "section{margin:30px 0}.grid{display:grid;"
        "grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}"
        "article{background:#1d1d1d;border:1px solid #393939;"
        "padding:18px;border-radius:9px}"
        "video{display:block;width:100%;max-height:560px;background:#050505}"
        ".muted{color:#aaa}.pass{color:#a6d5aa}.fail{color:#f29d96}"
        ".frames{display:flex;gap:8px;overflow:auto;margin:10px 0}"
        ".frames img{object-fit:cover;border-radius:5px}"
        "table{border-collapse:collapse;width:100%;font-size:.94rem}"
        "td,th{border-bottom:1px solid #444;text-align:left;padding:8px;vertical-align:top}"
        "code{overflow-wrap:anywhere}</style></head><body><main>"
        "<h1>Phase 18 - Candidate ranking and correction review</h1>"
        "<p class='notice'>Private local evaluation. A selection in evaluation mode is not "
        "production authorization. Rights, eligibility and owner review remain separate gates.</p>"
        f"{body}<p class='muted'>No external inference or media transmission is performed "
        "by this report writer.</p></main></body></html>"
    )
    output.write_text(document, encoding="utf-8")
    return output


def _session_html(session: dict[str, Any], store: RankingStore) -> str:
    ranked = session.get("ranked_candidates", [])
    records = {item.get("revision_id"): item for item in session.get("candidate_records", [])}
    selected = set(session.get("selected_revision_ids", []))
    cards: list[str] = []
    for row in ranked:
        record = records.get(row.get("revision_id"), {})
        gate = row.get("gate", {})
        dims = row.get("dimensions", [])
        dimension_rows = "".join(
            f"<tr><td>{html.escape(str(item.get('name')))}</td>"
            f"<td>{'—' if item.get('score') is None else html.escape(str(item.get('score')))}</td>"
            f"<td>{float(item.get('weight', 0)):.0%}</td>"
            f"<td>{float(item.get('confidence', 0)):.0%}</td></tr>"
            for item in dims
        )
        render = record.get("render", {})
        video = Path(str(render.get("path", ""))) if render.get("path") else None
        video_uri = html.escape(video.as_uri()) if video and video.is_file() else ""
        preview = (
            f'<video controls muted playsinline preload="metadata" src="{video_uri}"></video>'
            if video and video.is_file()
            else '<p class="muted">No linked local render for this revision.</p>'
        )
        frames = "".join(
            f'<img loading="lazy" width="120" height="213" alt="Mobile frame" '
            f'src="{html.escape(Path(frame).as_uri())}">'
            for frame in render.get("preview_frames", [])
            if Path(frame).is_file()
        )
        status = str(gate.get("status", "unknown"))
        reasons = "".join(f"<li>{html.escape(str(item))}</li>" for item in row.get("rationale", []))
        music = record.get("music_recommendation", {}).get("options", [])
        primary = music[0] if music and isinstance(music[0], dict) else {}
        font_family = html.escape(str(record.get("typography", {}).get("font_family", "unknown")))
        track_title = html.escape(
            str(primary.get("track_title", primary.get("title", "not attached")))
        )
        artist_name = html.escape(str(primary.get("artist_name", "artist unknown")))
        context = (
            f"<p><b>Creative context:</b> {html.escape(str(record.get('language', '')))} · "
            f"{html.escape(str(record.get('category', '')))} · "
            f"{html.escape(str(record.get('writing_format', '')))} · "
            f"{html.escape(str(record.get('background', {}).get('mode', 'unknown')))} background · "
            f"font {font_family} · song {track_title} — {artist_name}</p>"
        )
        cards.append(
            f"<article><h3>#{row.get('rank')} · "
            f"{html.escape(str(record.get('candidate_id', row.get('candidate_id'))))}</h3>"
            f"{preview}<div class='frames'>{frames}</div>"
            f"<p><b>Score:</b> {row.get('score'):.2f} / 100 · "
            f"<b>Coverage:</b> {float(row.get('evidence_coverage', 0)):.0%} · "
            f"<b>Upper bound:</b> {row.get('score_upper_bound'):.2f}</p>"
            f'<p><b>Gate:</b> <span class="{html.escape(status)}">'
            f"{html.escape(status)}</span> · "
            f"<b>Selection:</b> "
            f"{'selected' if row.get('revision_id') in selected else 'not selected'} "
            f"({html.escape(str(row.get('selection_mode')))})</p>"
            f"{context}<p><b>Text:</b> {html.escape(str(record.get('text', '')))}</p>"
            f"<table><thead><tr><th>Dimension</th><th>Score</th><th>Weight</th><th>Confidence</th></tr></thead>"
            f"<tbody>{dimension_rows}</tbody></table><ul>{reasons}</ul></article>"
        )
    correction_cards = []
    for action in store.session_corrections(str(session.get("session_id"))):
        verification = action.get("verification", {})
        before, after = verification.get("before"), verification.get("after")
        comparison = (
            f"<p><b>Before:</b> {html.escape(str(before))}<br>"
            f"<b>After:</b> {html.escape(str(after))}</p>"
            if before or after
            else ""
        )
        before_path = Path(str(before)) if before else None
        after_path = Path(str(after)) if after else None
        before_uri = (
            html.escape(before_path.as_uri()) if before_path and before_path.is_file() else ""
        )
        after_uri = html.escape(after_path.as_uri()) if after_path and after_path.is_file() else ""
        video_comparison = (
            "<div class='grid'>"
            f"<div><b>Before</b><video controls muted playsinline "
            f'preload="metadata" src="{before_uri}"></video></div>'
            f"<div><b>After</b><video controls muted playsinline "
            f'preload="metadata" src="{after_uri}"></video></div>'
            "</div>"
            if before_path and after_path and before_path.is_file() and after_path.is_file()
            else ""
        )
        correction_cards.append(
            f"<article><h3>{html.escape(str(action.get('issue_id')))} · "
            f"{html.escape(str(action.get('status')))}</h3>"
            f"<p>Candidate: <code>{html.escape(str(action.get('candidate_id')))}</code>; "
            f"action: {html.escape(str(action.get('correction_type')))}; "
            f"attempt {action.get('attempt')}/{action.get('max_attempts')}.</p>"
            f"{comparison}{video_comparison}"
            f"<details><summary>Verification record</summary><pre>"
            f"{html.escape(json.dumps(verification, ensure_ascii=False, indent=2))}</pre></details>"
            f"<p>Expected: {html.escape(str(action.get('expected_improvement')))}</p>"
            f"<p>Uncertainty: {html.escape(str(action.get('uncertainty')))}</p></article>"
        )
    shortage = session.get("shortage_reason")
    shortage_html = f"<p class='fail'>{html.escape(str(shortage))}</p>" if shortage else ""
    corrections_html = "".join(correction_cards) or (
        "<p>No corrective actions were persisted in this session.</p>"
    )
    pairs_html = html.escape(
        json.dumps(session.get("pair_evaluations", []), ensure_ascii=False, indent=2)
    )
    return (
        f"<section><h2>Ranking overview</h2><p>Session "
        f"<code>{html.escape(str(session.get('session_id')))}</code>; "
        f"mode {html.escape(str(session.get('mode')))}; requested {session.get('target_count')}; "
        f"selected {len(selected)} of {len(session.get('candidate_records', []))} candidates.</p>"
        f"{shortage_html}</section>"
        f'<section><h2>Candidate decisions</h2><div class="grid">{"".join(cards)}</div></section>'
        f'<section><h2>Correction history</h2><div class="grid">'
        f"{corrections_html}"
        "</div></section>"
        f"<section><h2>Diversity pair evidence</h2><pre>{pairs_html}</pre></section>"
    )


def _record_music_correction(root: Path, store: RankingStore, session: dict[str, Any]) -> None:
    """Compare a contradictory catalog track with a local alternative; never handle audio."""
    session_id = str(session.get("session_id", ""))
    brief_path = (
        root
        / "references"
        / "reports"
        / "quality-assessment"
        / "phase17-review"
        / "reels"
        / "reel-03.brief.json"
    )
    if not session_id or not brief_path.is_file():
        return
    base = load_brief_candidate(root, brief_path)
    tracks = MusicStore(root).tracks(curated_only=True)
    melancholic = next(
        (
            track
            for track in tracks
            if any("melanchol" in mood.casefold() for mood in track.mood_tags)
        ),
        None,
    )
    if melancholic is None:
        return
    before = {
        "options": [
            {
                "track_title": melancholic.title,
                "artist_name": melancholic.artist,
                "mood": ", ".join(melancholic.mood_tags),
                "energy": melancholic.energy,
                "availability_status": "unknown",
                "licensing_note": "unknown",
            }
        ]
    }
    candidate = replace(
        base,
        candidate_id="phase18-music-humor-correction",
        revision_id="phase18-music-humor-correction:r0",
        category="humor",
        tone="lighthearted humor",
        text="My friends and I planning a trip with no money and no permission.",
        music_recommendation=before,
    )
    initial = QualityEngine().assess_pre_render(
        AssessmentInput(
            candidate.candidate_id,
            candidate.text,
            language="English",
            category="humor",
            tone="lighthearted humor",
            duration_seconds=7,
            music_recommendation=before,
        )
    )
    candidate = replace(
        candidate,
        quality_assessment={**initial.to_dict(), "revision_id": candidate.revision_id},
    )
    action_data = next(
        (
            item
            for item in plan_corrections(candidate, session_id=session_id)
            if item.issue_id == "music.named_recommendation"
        ),
        None,
    )
    if action_data is None:
        return
    action = replace(
        action_data,
        action_id=f"{session_id}:phase18-music-humor-correction:attempt-1",
    )
    previous = store.get_action(action.action_id)
    if previous and previous.get("status") == "verified":
        return
    store.record_action(action.to_dict())
    alternative = recommend_music_alternative(root, candidate)
    revised = apply_revision(candidate, action, music_recommendation=alternative)
    reassessment = QualityEngine().assess_pre_render(
        AssessmentInput(
            revised.candidate_id,
            revised.text,
            language="English",
            category="humor",
            tone="lighthearted humor",
            duration_seconds=7,
            music_recommendation=alternative,
        )
    )
    revised = replace(
        revised,
        quality_assessment={**reassessment.to_dict(), "revision_id": revised.revision_id},
    )
    check = next(row for row in reassessment.checks if row.check_id == action.issue_id)
    primary = alternative.get("options", [{}])[0]
    store.save_revision(session_id, revised)
    store.record_action(
        {
            **action.to_dict(),
            "status": "verified" if check.status == "pass" else "failed",
            "result_revision_id": revised.revision_id,
            "verification": {
                "observed_status": check.status,
                "before": (
                    f"{melancholic.title} — {melancholic.artist} "
                    f"({', '.join(melancholic.mood_tags)})"
                ),
                "after": f"{primary.get('track_title', primary.get('title', 'unknown'))} — "
                f"{primary.get('artist_name', 'artist unknown')} "
                f"({primary.get('mood', 'unrated')})",
                "render_reused": True,
                "audio_downloaded": False,
                "external_requests": 0,
            },
        }
    )


def _record_blocked_background_correction(store: RankingStore, session: dict[str, Any]) -> None:
    """Record an honest stop when this pool has no authorized local replacement asset."""
    records = [CandidateRecord.from_dict(item) for item in session.get("candidate_records", [])]
    eligible = [
        item
        for item in records
        if item.source_authorized is True
        and item.background.get("production_eligible") is True
        and item.background.get("authorized") is True
    ]
    if eligible or not records:
        return
    session_id = str(session.get("session_id", ""))
    candidate = records[0]
    action = next(
        (
            item
            for item in plan_corrections(candidate, session_id=session_id)
            if item.component == "background"
        ),
        None,
    )
    action_id = f"{session_id}:background-reselection-blocked"
    if action is None or store.get_action(action_id):
        return
    store.record_action(
        {
            **action.to_dict(),
            "action_id": action_id,
            "status": "blocked",
            "verification": {
                "eligible_local_alternatives": 0,
                "reason": (
                    "Every linked pool background is evaluation-only or lacks "
                    "production authorization."
                ),
                "downloads": 0,
                "provider_requests": 0,
            },
        }
    )


def _record_typography_correction(root: Path, store: RankingStore, session: dict[str, Any]) -> None:
    """Rerender an actual clipped-text control through the existing renderer and verify it."""
    session_id = str(session.get("session_id", ""))
    action_id = f"{session_id}:phase18-clipped-text-correction:attempt-1"
    if not session_id or store.get_action(action_id):
        return
    quality_store = QualityStore(root)
    original_assessment = quality_store.latest("phase17-clipped-text")
    if not original_assessment:
        return
    source_video = (
        root
        / "references"
        / "reports"
        / "quality-assessment"
        / "phase17-review"
        / "defects"
        / "clipped-text.mp4"
    )
    source_brief = (
        root
        / "references"
        / "reports"
        / "quality-assessment"
        / "phase17-review"
        / "reels"
        / "reel-01.brief.json"
    )
    if not source_video.is_file() or not source_brief.is_file():
        return
    candidate = CandidateRecord(
        candidate_id="phase17-clipped-text",
        revision_id="phase17-clipped-text:r0",
        text="This line extends beyond the frame",
        language="English",
        script="Latin",
        category="life",
        tone="reflective",
        writing_format="controlled correction fixture",
        lifecycle="evaluated",
        quality_assessment=original_assessment,
        background={"production_eligible": False, "evaluation_only": True},
        source_authorized=False,
        render={"path": str(source_video)},
    )
    action_data = next(
        (
            item
            for item in plan_corrections(candidate, session_id=session_id)
            if item.issue_id == "visual.text_bounds"
        ),
        None,
    )
    if action_data is None:
        return
    action = replace(action_data, action_id=action_id)
    store.record_action(action.to_dict())
    brief = CreativeBrief.from_json(source_brief.read_text(encoding="utf-8"))
    out_dir = (
        root / "references" / "reports" / "ranking-regeneration" / "phase18-review" / "revisions"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    clean_background = out_dir / "phase18-clipped-correction-background.jpg"
    if not clean_background.is_file():
        from PIL import Image

        Image.new("RGB", (1080, 1920), "#202020").save(clean_background, quality=92)
    content = replace(
        brief.content,
        candidate_id=candidate.candidate_id,
        display_text=candidate.text,
        language="English",
        script="Latin",
        category="life",
        emotional_tone="reflective",
        writing_format="controlled correction fixture",
        creative_intent="Keep the short line inside the mobile safe area.",
        audience_context="Synthetic local layout verification.",
        reading_time_seconds=5,
        word_count=len(candidate.text.split()),
        presentation="",
    )
    background = replace(
        brief.background,
        asset_id="phase18-synthetic-clean-background",
        provider="synthetic-fixture",
        source_path=str(clean_background.resolve()),
        source_page="local synthetic evaluation fixture",
        creator="ReelStudio fixture",
        license_name="synthetic evaluation fixture",
        license_url="local only",
        dimensions=(1080, 1920),
        evaluation_only=True,
        production_eligible=False,
    )
    brief = replace(brief, content=content, background=background, evaluation_mode=True)
    revised_brief = adjust_brief_typography(brief, action)
    output = out_dir / "phase18-clipped-text-corrected.mp4"
    brief_path = output.with_suffix(".brief.json")
    brief_path.write_text(revised_brief.to_json(), encoding="utf-8")
    with ReelRenderer(root) as renderer:
        render_result = renderer.render(composition_request(revised_brief, output, overwrite=True))
    composition_path = output.with_suffix(".composition.json")
    manifest_path = output.with_suffix(".render.json")
    evidence = build_evidence(brief_path, composition_path, manifest_path, output)
    after = QualityEngine().assess_post_render(
        output,
        resolve_media_tools(),
        candidate_id=candidate.candidate_id,
        expected_size=(1080, 1920),
        expected_duration=revised_brief.playback.duration_seconds,
        evidence=evidence.to_dict(),
        background_mode=revised_brief.background.mode,
        reading_seconds=revised_brief.content.reading_time_seconds,
    )
    quality_store.save(after)
    after_check = next(row for row in after.checks if row.check_id == action.issue_id)
    revised = apply_revision(candidate, action)
    measurements = render_result.get("composition", {}).get("selected", {})
    revised = replace(
        revised,
        background={
            "mode": revised_brief.background.mode,
            "production_eligible": False,
            "authorized": False,
            "evaluation_only": True,
        },
        typography=measurements,
        render={"path": str(output), "composition_path": str(composition_path)},
        quality_assessment={**after.to_dict(), "revision_id": revised.revision_id},
    )
    store.save_revision(session_id, revised)
    store.record_action(
        {
            **action.to_dict(),
            "status": "verified" if after_check.status == "pass" else "failed",
            "result_revision_id": revised.revision_id,
            "verification": {
                "before": str(source_video),
                "after": str(output),
                "observed_status": after_check.status,
                "technical_validity_status": after.technical_validity_status,
                "safe_area_check": next(
                    (row.status for row in after.checks if row.check_id == "visual.safe_area"),
                    "not_assessed",
                ),
                "full_decode": next(
                    (row.status for row in after.checks if row.check_id == "render.full_decode"),
                    "not_assessed",
                ),
                "render_count": 1,
                "provider_requests": 0,
                "elapsed_seconds": round(after.elapsed_seconds, 3),
            },
        }
    )
