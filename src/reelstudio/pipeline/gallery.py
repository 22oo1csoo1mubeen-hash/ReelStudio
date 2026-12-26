"""Private, concise Phase 19 end-to-end review gallery."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from reelstudio.pipeline.engine import PipelineEngine
from reelstudio.pipeline.store import PipelineStore


def write_pipeline_gallery(project_root: Path, session_id: str) -> Path:
    root = project_root.resolve()
    store = PipelineStore(root)
    session = store.session(session_id)
    if session is None:
        raise ValueError("Pipeline session was not found for the private gallery.")
    events = store.events(session_id)
    history = store.history(session_id) or events
    state = session.get("state", {})
    detail = PipelineEngine(root).session_status(session_id) or {}
    lifecycle = detail.get("candidate_lifecycle", [])
    lifecycle_by_id = {item["candidate_id"]: item for item in lifecycle}
    output = root / "references" / "reports" / "pipeline" / "phase19-review"
    output.mkdir(parents=True, exist_ok=True)
    cards = []
    selected_ids: set[str] = set()
    package_event = store.event(session_id, "package")
    package_dirs = package_event.get("payload", {}).get("packages", []) if package_event else []
    for folder_value in package_dirs:
        folder = Path(str(folder_value))
        manifest_path = folder / "manifest.json"
        if not manifest_path.is_file():
            continue
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        candidate_id = str(manifest.get("candidate_id", ""))
        selected_ids.add(candidate_id)
        video = folder / "reel.mp4"
        preview = folder / "preview.jpg"
        warnings = manifest.get("warnings", [])
        music = manifest.get("music_recommendation", {}).get("options", [])
        primary = music[0] if music and isinstance(music[0], dict) else {}
        alternatives = music[1:3] if isinstance(music, list) else []
        checks = manifest.get("quality_assessment", {}).get("checks", [])
        failed = [row for row in checks if row.get("status") == "fail"]
        production_failed = [row for row in failed if row.get("dimension") == "production"]
        technical_failed = [row for row in failed if row.get("dimension") == "technical"]
        creative_failed = [
            row for row in failed if row.get("dimension") not in {"technical", "production"}
        ]
        creative_warnings = [
            row
            for row in checks
            if row.get("status") in {"warning", "review_required"}
            and row.get("dimension") not in {"technical", "production"}
        ]
        missing_evidence = manifest.get("quality_assessment", {}).get("missing_evidence", [])
        bg = manifest.get("background", {})
        bg_title = html.escape(str(bg.get("title", "local asset")))
        bg_mode = html.escape(str(bg.get("mode", "unknown")))
        bg_provenance = html.escape(
            "; ".join(
                str(bg.get(key))
                for key in (
                    "asset_id",
                    "asset_sha256",
                    "provider",
                    "creator",
                    "license_name",
                    "source_page",
                    "authorization_status",
                )
                if bg.get(key)
            )
            or "source provenance unavailable"
        )
        music_title = html.escape(
            str(primary.get("track_title", primary.get("title", "not available")))
        )
        music_artist = html.escape(str(primary.get("artist_name", "artist unknown")))
        originality_status = html.escape(
            str(manifest.get("originality", {}).get("decision", "not assessed"))
        )
        warning_text = html.escape(
            "; ".join(str(item) for item in warnings) or "No additional gate warnings."
        )
        manifest_uri = html.escape((folder / "manifest.json").as_uri())
        cards.append(
            "<article class='reel'>"
            f"<div class='preview'><video controls muted playsinline preload='metadata' "
            f"src='{html.escape(video.as_uri())}' "
            f"poster='{html.escape(preview.as_uri())}'></video></div>"
            f"<div><p class='eyebrow'>{html.escape(str(manifest.get('language')))} · "
            f"{html.escape(str(manifest.get('category')))} · evaluation selected</p>"
            f"<h2>{html.escape(str(manifest.get('text', '')))}</h2>"
            f"<p><b>Background:</b> {bg_title} · {bg_mode}"
            f" · production eligible: {'yes' if manifest.get('production_eligible') else 'no'}</p>"
            f"<p><b>Music:</b> {music_title} — {music_artist}"
            f"<br><b>Alternatives:</b> {html.escape(_track_list(alternatives))}</p>"
            f"<p><b>Quality:</b> {len(checks)} checks; technical failures "
            f"{len(technical_failed)}; creative failures {len(creative_failed)}; "
            f"creative warnings/review items {len(creative_warnings)}; "
            f"originality {originality_status}; missing evidence "
            f"{html.escape(', '.join(str(item) for item in missing_evidence) or 'none recorded')}; "
            f"production blockers {len(production_failed)}; "
            f"aggregate technical/creative decision {html.escape(_quality_decision(manifest))}; "
            "selection is evaluation-only.</p>"
            f"<p><b>Provenance:</b> {bg_provenance}</p>"
            f"<p class='warn'>{warning_text}</p>"
            f"<a href='{manifest_uri}'>Package manifest</a></div></article>"
        )

    render_cards = []
    for event in events:
        if event["stage"] != "render_assess" or not event["operation_key"].startswith("render:"):
            continue
        payload = event.get("payload", {})
        candidate_id = event["operation_key"].removeprefix("render:")
        path = Path(str(payload.get("path", "")))
        status = str(event.get("status", "unknown"))
        correction = payload.get("correction") or {}
        if path.is_file():
            video = (
                f"<video controls muted playsinline preload='metadata' "
                f"src='{html.escape(path.as_uri())}'></video>"
            )
            error = ""
        else:
            video = "<p class='warn'>No encoded preview was produced.</p>"
            error = html.escape(str(payload.get("reason", "render failed")))
        correction_html = ""
        before_path = Path(str(correction.get("before_path", "")))
        after_path = Path(str(correction.get("after_path", "")))
        if correction and before_path.is_file() and after_path.is_file():
            before_uri = html.escape(before_path.as_uri())
            after_uri = html.escape(after_path.as_uri())
            correction_html = (
                "<details><summary>Before and after correction</summary><div class='compare'>"
                f"<video controls muted playsinline src='{before_uri}'></video>"
                f"<video controls muted playsinline src='{after_uri}'></video>"
                f"</div><p>Issue {html.escape(str(correction.get('issue_id')))}; "
                f"outcome {html.escape(str(correction.get('status')))}; "
                f"renders {correction.get('render_count', 0)}; provider requests 0.</p></details>"
            )
        render_cards.append(
            "<article class='render-card'>"
            f"<p class='eyebrow'>{html.escape(candidate_id)} · {html.escape(status)}"
            f"{' · selected' if candidate_id in selected_ids else ''}</p>"
            f"{video}<p class='warn'>{error}</p>{correction_html}</article>"
        )

    stage_rows = []
    for event in history:
        payload = event.get("payload", {})
        stage_rows.append(
            f"<tr><td>{event['event_id']}</td><td>{html.escape(str(event['stage']))}</td>"
            f"<td>{html.escape(str(event['status']))}</td>"
            f"<td>{html.escape(str(event['operation_key']))}</td>"
            f"<td>{html.escape(_brief_payload(payload))}</td></tr>"
        )
    warnings = state.get("warnings", [])
    warnings_html = "".join(f"<li>{html.escape(str(item))}</li>" for item in warnings)
    counts = (
        f"generated {state.get('generated', 0)}; rejected {state.get('rejected', 0)}; "
        f"validated {sum(bool(item.get('validated')) for item in lifecycle)}; "
        f"shortlisted {sum(bool(item.get('shortlisted')) for item in lifecycle)}; "
        f"rendered {sum(bool(item.get('rendered')) for item in lifecycle)}; "
        f"corrected {sum(bool(item.get('corrected')) for item in lifecycle)}; "
        f"evaluation selected {sum(bool(item.get('evaluation_selected')) for item in lifecycle)}; "
        f"production eligible {sum(bool(item.get('production_eligible')) for item in lifecycle)}"
    )
    selected_html = "".join(cards) or "<p>No candidates passed all required pipeline stages.</p>"
    rendered_html = "".join(render_cards) or "<p>No shortlisted candidates were rendered.</p>"
    mode_cards = []
    mode_events = [
        event
        for recent in store.recent_sessions()
        for event in store.events(str(recent["session_id"]))
        if event["stage"] == "mode_validation"
    ]
    seen_modes: set[str] = set()
    for event in mode_events:
        payload = event.get("payload", {})
        mode_name = str(payload.get("mode", "unknown"))
        if mode_name in seen_modes:
            continue
        seen_modes.add(mode_name)
        render_payload = payload.get("render", {})
        video_path = Path(str(render_payload.get("path", "")))
        if not video_path.is_file():
            continue
        bg_text = "; ".join(
            str(payload.get(key))
            for key in (
                "asset_id",
                "asset_sha256",
                "provider",
                "creator",
                "license_name",
                "source_page",
                "authorization_status",
            )
            if payload.get(key)
        )
        gate_status = payload.get("ranking", {}).get("gate", {}).get("status", "unknown")
        mode_cards.append(
            "<article class='render-card'>"
            f"<p class='eyebrow'>{html.escape(mode_name)}; explicit mode "
            f"evaluation; session {html.escape(str(event['session_id']))}</p>"
            f"<video controls muted playsinline preload='metadata' "
            f"src='{html.escape(video_path.as_uri())}'></video>"
            f"<p>Quality {html.escape(str(payload.get('quality', {}).get('decision')))}; "
            "originality "
            f"{html.escape(str(payload.get('originality', {}).get('decision', 'not recorded')))}; "
            "manifest/hash verified "
            f"{'yes' if payload.get('manifest_integrity_verified') else 'no'}; "
            f"rank gate {html.escape(str(gate_status))}; "
            f"production eligible {'yes' if payload.get('production_eligible') else 'no'}.</p>"
            f"<p>{html.escape(bg_text)}</p></article>"
        )
    mode_html = "".join(mode_cards) or "<p>No explicit three-mode validation has been recorded.</p>"
    correction_cards = []
    all_events = [
        event
        for recent in store.recent_sessions()
        for event in store.events(str(recent["session_id"]))
    ]
    seen_correction_cases: set[str] = set()
    for event in all_events:
        payload = event.get("payload", {})
        if event["stage"] == "render_assess" and payload.get("correction"):
            correction = payload["correction"]
            if correction.get("status") != "verified":
                continue
            after_path = Path(str(correction.get("after_path", "")))
            media = (
                f"<video controls muted playsinline preload='metadata' "
                f"src='{html.escape(after_path.as_uri())}'></video>"
                if after_path.is_file()
                else "<p>No corrected encoded output exists.</p>"
            )
            before = (
                "Initial placement was rejected during layout planning before encoding; "
                "there is no defective MP4 to compare."
                if correction.get("initial_error")
                else "Before artifact unavailable."
            )
            correction_cards.append(
                "<article class='render-card'><p class='eyebrow'>"
                "Case A · controlled layout fixture</p>"
                f"<p>Status {html.escape(str(correction.get('status')))}; "
                f"issue {html.escape(str(correction.get('issue_id')))}; "
                f"render attempts {correction.get('render_count', 0)}.</p>"
                f"<p>{html.escape(before)}</p>{media}</article>"
            )
        elif event["stage"] == "correction_validation":
            case_name = str(payload.get("case", "controlled"))
            if case_name in seen_correction_cases:
                continue
            seen_correction_cases.add(case_name)
            if case_name == "B":
                options = payload.get("replacement", {}).get("options", [])
                track = options[0] if options and isinstance(options[0], dict) else {}
                after_text = (
                    f"{track.get('track_title', track.get('title', 'unknown'))} — "
                    f"{track.get('artist_name', 'artist unknown')} "
                    f"({track.get('mood', 'mood unknown')})"
                )
                before_options = payload.get("before_recommendation", {}).get("options", [])
                before_track = (
                    before_options[0]
                    if before_options and isinstance(before_options[0], dict)
                    else {}
                )
                before_text = (
                    f"{before_track.get('track_title', 'Controlled mismatch fixture')} "
                    f"({before_track.get('mood', 'unknown mood')}; "
                    f"{before_track.get('energy', 'unknown energy')})"
                )
                details = (
                    f"Before: {before_text}. After: {after_text}. MP4 reused: "
                    f"{payload.get('render_path_reused') or 'no prior package found'}; "
                    f"rerendered: {payload.get('rerendered', False)}; provider requests: 0."
                )
            else:
                details = (
                    "Authorized alternatives: "
                    f"{', '.join(payload.get('eligible_alternatives', [])) or 'none'}. "
                    "No render or export was attempted."
                )
            correction_cards.append(
                f"<article class='render-card'><p class='eyebrow'>Case {html.escape(case_name)} · "
                f"{html.escape(str(payload.get('fixture', 'controlled fixture')))}</p>"
                f"<p>Status {html.escape(str(event.get('status')))}.</p>"
                f"<p>{html.escape(details)}</p></article>"
            )
    correction_html = "".join(correction_cards) or "<p>No controlled corrections were recorded.</p>"
    research = store.event(session_id, "knowledge_research")
    research_data = research.get("payload", {}) if research else {}
    status_line = (
        f"{html.escape(str(session['mode']).title())} run · "
        f"{html.escape(str(session['status']))} · {html.escape(counts)}"
    )
    research_status = html.escape(str(research_data.get("knowledge_base_status", "not recorded")))
    research_count = len(research_data.get("corroborated_cached_research_signals", []))
    provider_usage = state.get("provider_usage", {})
    reported_tokens = int(provider_usage.get("reported_input_tokens", 0)) + int(
        provider_usage.get("reported_output_tokens", 0)
    )
    evidence_json = html.escape(
        json.dumps(
            {"chronological_history": history, "current_operation_state": events},
            ensure_ascii=False,
            indent=2,
        )
    )
    warnings_markup = warnings_html or "<li>No additional session-level warnings.</li>"
    document = "".join(
        [
            "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
            "<meta name='viewport' content='width=device-width,initial-scale=1'>",
            "<title>ReelStudio Phase 19 review</title><style>",
            ":root{color-scheme:dark;--ink:#eee8df;--muted:#b8afa4;--line:#423b34;",
            "--panel:#191a1b;--gold:#d9b885}",
            "*{box-sizing:border-box}body{margin:0;background:#101112;color:var(--ink);",
            "font:16px/1.55 system-ui,sans-serif}",
            "main{max-width:1280px;margin:auto;padding:28px}",
            "h1,h2{font-family:Georgia,serif;font-weight:500}",
            ".hero{padding:28px;border:1px solid var(--line);",
            "background:linear-gradient(135deg,#252321,#151617);border-radius:14px}",
            ".eyebrow{text-transform:uppercase;letter-spacing:.08em;color:var(--gold);",
            "font-size:.78rem}",
            ".status{color:#fff0ce;border-left:3px solid var(--gold);padding:12px;",
            "background:#2a251e}.grid{display:grid;gap:20px}",
            ".reel{display:grid;grid-template-columns:minmax(240px,350px) 1fr;gap:22px;",
            "background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:18px}",
            ".preview video{display:block;width:100%;max-height:620px;background:#000}",
            ".render-card{background:var(--panel);padding:16px;border:1px solid var(--line)}",
            ".render-card video{width:min(100%,360px);max-height:540px;background:#000}",
            ".compare{display:flex;gap:12px;flex-wrap:wrap}.compare video{width:min(48%,340px)}",
            "p{max-width:78ch}.muted,.warn{color:var(--muted)}",
            "table{width:100%;border-collapse:collapse}",
            "th,td{padding:9px;text-align:left;border-bottom:1px solid var(--line);",
            "vertical-align:top}details{margin:18px 0}",
            "summary{cursor:pointer;color:var(--gold)}a{color:#e5c895}",
            "@media(max-width:750px){.reel{grid-template-columns:1fr}main{padding:16px}}",
            "</style></head><body><main><header class='hero'>",
            "<p class='eyebrow'>Private local review · Phase 19</p>",
            "<h1>From candidate pool to reviewed Reel packages</h1>",
            f"<p class='status'>{status_line}</p>",
            f"<p>Session <code>{html.escape(session_id)}</code>; elapsed "
            f"wall time {state.get('elapsed_seconds', 0)} s; measured stage time "
            f"{state.get('active_stage_seconds', 0)} s; provider requests "
            f"{state.get('provider_requests', 0)}; reported tokens "
            f"{reported_tokens}; "
            "additional expenditure ₹0.</p>",
            "<p>Evaluation selections are not production-ready. No Instagram posting is done. "
            "Every MP4 is silent; music is a named manual recommendation.</p></header>",
            "<section><h2>Selected local packages</h2><div class='grid'>",
            selected_html,
            "</div></section><section><h2>Shortlisted render previews</h2>",
            "<div class='grid'>",
            rendered_html,
            "</div></section><section><h2>Explicit background-mode validation</h2>",
            "<p>Mode was explicitly requested for each validation Reel; these runs do not prove "
            "autonomous selection across all modes.</p><div class='grid'>",
            mode_html,
            "</div></section><section><h2>Controlled correction and blocker cases</h2>",
            "<p>Case A is a controlled evaluation fixture. B uses only local named-song metadata; "
            "C confirms production background eligibility fails closed.</p><div class='grid'>",
            correction_html,
            "</div></section><section><h2>Chronological pipeline operation history</h2>",
            "<p>Rows show operation transitions in append-only event order. Resume attempts can "
            "therefore appear after later logical stages; the logical dependency order is stored "
            "in the preflight plan and documented separately.</p>",
            "<table><thead><tr><th>Stage</th><th>Status</th><th>Operation</th><th>Summary</th>",
            "</tr></thead><tbody>",
            "".join(stage_rows),
            "</tbody></table></section>",
            "<section><h2>Research and creative grounding</h2><p>Knowledge Base: ",
            f"{research_status}; profiles {research_data.get('knowledge_profiles', 0)}.</p>",
            f"<p>Corroborated, unexpired non-Meta research signals available: {research_count}. ",
            "Without supported fresh evidence, generation uses evergreen Knowledge Base guidance. ",
            "Generic web mentions are not Instagram trends. Meta analytics were not used.</p>",
            "</section><section><h2>Candidate lifecycle</h2><table><thead><tr>"
            "<th>Candidate</th><th>Content</th><th>Brief/validation</th><th>Rank</th>"
            "<th>Render/correction</th><th>Selection</th><th>Reason</th></tr></thead><tbody>",
            "".join(_lifecycle_rows(lifecycle_by_id.values())),
            "</tbody></table></section><section><h2>Warnings and limits</h2><ul>",
            warnings_markup,
            "</ul><p>Phase 18 has limited content/music score differentiation, incomplete ",
            "originality/research/owner-preference evidence and an outstanding six-case ",
            "correction benchmark. Quality checks use measured renderer evidence and sampled ",
            "frames, not continuous semantic or aesthetic understanding. Background rights and ",
            "music availability require separate verification.</p></section>",
            "<details><summary>Expand stage evidence</summary><pre>",
            evidence_json,
            "</pre></details></main></body></html>",
        ]
    )
    path = output / "index.html"
    temp = path.with_suffix(".html.partial")
    temp.write_text(document, encoding="utf-8")
    temp.replace(path)
    session_path = Path(str(session.get("state", {}).get("output_directory", "")))
    if session_path.is_dir():
        (session_path / "index.html").write_text(document, encoding="utf-8")
    return path


def _track_list(items: list[dict[str, Any]]) -> str:
    values = [
        f"{item.get('track_title', item.get('title', 'unknown'))} — "
        f"{item.get('artist_name', 'artist unknown')}"
        for item in items
    ]
    return "; ".join(values) if values else "none attached"


def _brief_payload(payload: dict[str, Any]) -> str:
    if "scores" in payload:
        selected = sum(bool(row.get("selected")) for row in payload["scores"])
        excluded = [
            f"rank {row.get('rank')}: {', '.join(row.get('rationale', [])) or 'lower pair score'}"
            for row in payload["scores"]
            if not row.get("selected")
        ]
        return (
            f"{len(payload['scores'])} ranked; {selected} shortlisted; "
            + "; ".join(excluded)
            + f"; {payload.get('elapsed_seconds', 0)} s"
        )
    if "quality_assessment" in payload and "path" in payload:
        assessment = payload["quality_assessment"]
        return (
            f"{payload.get('mode', 'unknown')} render {payload.get('render_seconds', 0)} s; "
            f"quality {assessment.get('decision', 'unknown')}"
        )
    if "candidate_ids" in payload:
        return f"{len(payload['candidate_ids'])} candidates recorded"
    if "plan" in payload:
        return "config and resource plan persisted"
    if "assessment" in payload:
        assessment = payload["assessment"]
        return (
            f"{assessment.get('decision', 'unknown')} · {len(assessment.get('checks', []))} checks"
        )
    if "packages" in payload:
        return f"{len(payload['packages'])} package(s)"
    if "gallery_path" in payload:
        return "private review page generated"
    if "provider" in payload:
        return (
            f"{payload.get('provider')}/{payload.get('model')} · {payload.get('usable', 0)} usable"
        )
    if "elapsed_seconds" in payload:
        return f"{payload.get('elapsed_seconds')} s; {payload.get('status', 'complete')}"
    if "reason" in payload:
        return str(payload["reason"])
    return str(payload.get("status", "completed"))


def _lifecycle_rows(items: Any) -> list[str]:
    rows = []
    for item in items:
        render = "rendered" if item.get("rendered") else str(item.get("render_status", "not run"))
        if item.get("corrected"):
            render += "; correction verified"
        selected = "evaluation selected" if item.get("evaluation_selected") else "not selected"
        if item.get("evaluation_selected"):
            selected += (
                "; production eligible"
                if item.get("production_eligible")
                else "; production blocked"
            )
        rank = item.get("rank")
        rank_text = f"#{rank} ({item.get('rank_score')})" if rank is not None else "not ranked"
        reason = item.get("failure") or "; ".join(item.get("rejection_reasons", []))
        if not reason and not item.get("shortlisted"):
            reason = (
                "; ".join(item.get("selection_reason", [])) or "lower pair score / diversity choice"
            )
        rows.append(
            "<tr>"
            f"<td>{html.escape(str(item.get('candidate_id')))}</td>"
            f"<td>{html.escape(str(item.get('content_status')))}</td>"
            f"<td>{'validated' if item.get('validated') else 'not validated'}</td>"
            f"<td>{html.escape(rank_text)}</td>"
            f"<td>{html.escape(render)}</td>"
            f"<td>{html.escape(selected)}</td>"
            f"<td>{html.escape(str(reason or ''))}</td></tr>"
        )
    return rows


def _quality_decision(manifest: dict[str, Any]) -> str:
    return str(manifest.get("quality_assessment", {}).get("decision", "unknown"))
