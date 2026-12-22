"""Private Phase 10 evaluation evidence and limitations report."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from reelstudio.creativity.store import ContentStore
from reelstudio.intelligence.config import load_intelligence_client


def write_evaluation_report(root: Path) -> Path:
    store = ContentStore(root)
    path = (
        root / "references" / "reports" / "content-generation" / "phase10-review" / "evaluation.md"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    with store.connect() as db:
        runs = [
            dict(row)
            for row in db.execute(
                "SELECT run_id,created_at,task_key,status,provider,model,latency_seconds,"
                "reported_input_tokens,reported_output_tokens,error_code,metadata_json "
                "FROM content_runs WHERE task_key LIKE 'phase10-eval:%' ORDER BY created_at"
            )
        ]
        probes = [
            dict(row)
            for row in db.execute(
                "SELECT run_id,created_at,status,provider,model,latency_seconds,"
                "reported_input_tokens,reported_output_tokens,metadata_json "
                "FROM content_runs WHERE task_key LIKE 'generation:%' ORDER BY created_at"
            )
        ]
        pilot_runs = [
            dict(row)
            for row in db.execute(
                "SELECT run_id,created_at,task_key,status,provider,model,"
                "reported_input_tokens,reported_output_tokens,error_code,metadata_json "
                "FROM content_runs WHERE task_key LIKE 'phase10-pilot:live:v%' "
                "ORDER BY created_at"
            )
        ]
        calibration_runs = [
            dict(row)
            for row in db.execute(
                "SELECT run_id,created_at,task_key,status,provider,model,latency_seconds,"
                "reported_input_tokens,reported_output_tokens,error_code,metadata_json "
                "FROM content_runs WHERE task_key LIKE 'phase10-calibration:live:v4:%' "
                "ORDER BY created_at"
            )
        ]
    candidates = store.evaluation_candidates(offline=False, prompt_version="v3")
    calibration_candidates = store.candidates_for_prefix("phase10-calibration:live:v4:")
    baseline_candidates = store.evaluation_candidates(prompt_version="baseline")
    probe_candidates = [(run, store.candidates(run_id=run["run_id"])) for run in probes]
    pilot_candidates = store.candidates_for_prefix("phase10-pilot:live:v")
    client = load_intelligence_client(root)
    usage = client.ledger.summary(provider="gemini")
    local_tokens_used = usage["estimated_input_tokens"] + usage["reserved_output_tokens"]
    local_tokens_remaining = max(0, client.daily_estimated_token_limit - local_tokens_used)
    local_requests_remaining = max(0, client.daily_request_limit - usage["reservations"])
    evaluation_usable = sum(item.get("record_status") == "usable" for item in candidates)
    selected_model = (
        pilot_runs[-1].get("model")
        if pilot_runs and pilot_runs[-1].get("model")
        else "gemini-3.5-flash-lite"
    )
    lines = [
        "# Phase 10 multilingual content evaluation (private, owner-approved)",
        "",
        (
            "This report separates the preserved prompt-v1 evaluation, the prompt-v2 pilot, "
            "the targeted prompt-v3 refinement, and the future v3 evaluation. A successful API "
            "call or JSON parse is not a "
            "creative-quality pass."
        ),
        "",
        "## Plan and qualitative rubric",
        "",
        (
            "Target: 54 independently conceived candidates: 18 each in English, Devanagari Hindi, "
            "and Roman Hinglish; two each across love, sadness, heartbreak, motivation, humor, "
            "life lessons, friendship, nostalgia, and everyday relatability."
        ),
        "",
        (
            "Review each item on a 1–5 descriptive scale for linguistic naturalness, originality "
            "within this sample, emotional impact, category relevance, cultural authenticity, "
            "format-appropriate humor, Reel suitability, concise readability, concept diversity, "
            "and instruction compliance. Mark a dimension N/A when it does not apply. Scores are "
            "human qualitative judgments, not calibrated measurements. Record strengths and "
            "weaknesses; retain rejected entries."
        ),
        "",
        "## Provider and current resource state",
        "",
        (f"Configured provider/model: Gemini / `{selected_model}`."),
        (
            "No API key or private reference media is included in this report. Knowledge context, "
            "if present in a run, is limited to sanitized aggregate trait labels and "
            "unique-reference "
            "support counts."
        ),
        (
            f"Current Google quota day (midnight Pacific) local Gemini ledger: "
            f"{usage['reservations']} reservations "
            f"({usage['successful']} successful, {usage['failed']} failed), "
            f"{usage['estimated_input_tokens']} estimated input tokens and "
            f"{usage['reserved_output_tokens']} reserved output tokens. These are local "
            "conservative accounting values, not Google quota figures. "
            f"One confirmed pre-inference sandbox denial was reconciled; "
            f"{usage['reconciled_pre_inference']} such row(s) are excluded."
        ),
        (
            f"Remaining local allowance: {local_requests_remaining} reservation(s) and "
            f"{local_tokens_remaining} estimated-plus-reserved tokens; configured caps "
            f"remain {client.daily_request_limit} requests and "
            f"{client.daily_estimated_token_limit} tokens."
        ),
        (
            "Failure reservation history: retained failed-service reservations total 3,268 "
            "estimated input and 13,635 reserved output tokens. The one confirmed "
            "pre-inference sandbox denial is excluded; no other failed reservation was "
            "reconciled."
        ),
        (
            f"The separately planned prompt-v3 54-candidate evaluation was not run: "
            f"{len(candidates)}/54 records exist, {evaluation_usable} usable. The distinct v4 "
            "12-candidate pilot was owner-reviewed and approved."
        ),
        "",
        "## Evaluation runs",
        "",
    ]
    if not runs:
        lines.append("No Phase 10 live evaluation run is recorded yet.")
    for run in runs:
        try:
            metadata: dict[str, Any] = json.loads(run["metadata_json"])
        except (json.JSONDecodeError, TypeError):
            metadata = {}
        latency = run.get("latency_seconds")
        lines.extend(
            [
                f"### {run['task_key']}",
                "",
                f"- Status: `{run['status']}`; run ID: `{run['run_id']}`.",
                f"- Timestamp (UTC): {run['created_at']}.",
                (
                    f"- Provider/model: {run.get('provider') or 'not reached'} / "
                    f"{run.get('model') or 'not reached'}."
                ),
                (
                    "- Latency: "
                    f"{latency if latency is not None else 'not available'} "
                    f"seconds; reported input/output tokens: {run.get('reported_input_tokens')}/"
                    f"{run.get('reported_output_tokens')}."
                ),
                f"- Error: `{run.get('error_code') or 'none'}`.",
                (
                    f"- Request: `{metadata.get('language') or 'automatic'} / "
                    f"{metadata.get('count')} candidates / "
                    f"prompt {metadata.get('prompt_version')}`."
                ),
                "",
            ]
        )
        if metadata.get("prompt"):
            lines.extend(
                [
                    "Prompt recorded for this attempt:",
                    "",
                    "```text",
                    str(metadata["prompt"]),
                    "```",
                    "",
                ]
            )
        if metadata.get("sanitized_knowledge_context"):
            lines.extend(
                [
                    "Sanitized local aggregate context:",
                    "",
                    "```text",
                    str(metadata["sanitized_knowledge_context"]),
                    "```",
                    "",
                ]
            )
    if probe_candidates:
        lines.extend(["## Small live connectivity probe", ""])
        for run, items in probe_candidates:
            try:
                metadata = json.loads(run["metadata_json"])
            except (json.JSONDecodeError, TypeError):
                metadata = {}
            lines.extend(
                [
                    f"Run `{run['run_id']}`: {run['provider']}/{run['model']}; "
                    f"{len(items)} candidate(s), "
                    f"{sum(item.get('record_status') == 'usable' for item in items)} usable; "
                    f"reported input/output tokens {run['reported_input_tokens']}/"
                    f"{run['reported_output_tokens']}; request count "
                    f"{metadata.get('count')}.",
                    "",
                ]
            )
    lines.extend(["## Preserved prompt-v1 evaluation baseline", ""])
    lines.append(
        f"{len(baseline_candidates)} prompt-v1 evaluation candidate(s) are preserved for "
        "comparison and excluded from the new v3 evaluation target."
    )
    lines.append("")
    for item in baseline_candidates:
        lines.extend(
            [
                (
                    f"### {item.get('language')} / {item.get('primary_category')} / "
                    f"{item.get('format')} / {item.get('record_status')}"
                ),
                "",
                str(item.get("display_text", "")),
                "",
            ]
        )
    lines.extend(["## Prompt-v2 and prompt-v3 targeted creative pilots", ""])
    if pilot_runs:
        for run in pilot_runs:
            lines.append(
                f"- {run['task_key']}: {run['status']}; run {run['run_id']}; "
                f"{run.get('provider')}/{run.get('model')}; "
                f"error {run.get('error_code') or 'none'}."
            )
        lines.append("")
    if pilot_candidates:
        for item in pilot_candidates:
            lines.extend(
                [
                    (
                        f"### {item.get('prompt_version')} / {item.get('language')} / "
                        f"{item.get('primary_category')} / {item.get('format')} / "
                        f"{item.get('record_status')}"
                    ),
                    "",
                    str(item.get("display_text", "")),
                    "",
                    f"Creative intent: {item.get('creative_intent')}",
                    "Owner creative review: pending.",
                    "",
                ]
            )
    lines.extend(["## Owner-calibrated prompt-v4 focused evaluation", ""])
    lines.append(
        f"New prompt-v4 records: {len(calibration_candidates)}/12; "
        f"{sum(item.get('record_status') == 'usable' for item in calibration_candidates)} "
        "passed deterministic usability checks. Prompt v4 records are separate from v1-v3."
    )
    lines.append("")
    for run in calibration_runs:
        try:
            metadata = json.loads(run["metadata_json"])
        except (json.JSONDecodeError, TypeError):
            metadata = {}
        lines.extend(
            [
                f"### Request {run['task_key']}",
                "",
                f"- Run: `{run['run_id']}`; status: `{run['status']}`.",
                f"- Provider/model: {run.get('provider')}/{run.get('model')}; "
                f"latency: {run.get('latency_seconds')}s; reported tokens: "
                f"{run.get('reported_input_tokens')}/{run.get('reported_output_tokens')}.",
                f"- Error: `{run.get('error_code') or 'none'}`.",
                "",
                "Exact v4 request prompt:",
                "",
                "```text",
                str(metadata.get("prompt", "prompt unavailable")),
                "```",
                "",
                "Sanitized aggregate reference guidance:",
                "",
                "```text",
                str(
                    metadata.get("sanitized_knowledge_context") or "No matching aggregate profile."
                ),
                "```",
                "",
            ]
        )
    for item in calibration_candidates:
        lines.extend(
            [
                f"### {item.get('language')} / {item.get('primary_category')} / "
                f"{item.get('format')} / {item.get('record_status')}",
                "",
                str(item.get("display_text", "")),
                "",
                f"Concept: {item.get('creative_intent')}",
                f"Audience connection: {item.get('audience_hint')}",
                "Deterministic warnings/rejections: "
                f"{', '.join(item.get('warnings', [])) or 'none'}.",
                "Owner review: v4 creative direction approved; final deterministic validation "
                f"marks this candidate `{item.get('record_status')}`.",
                "",
            ]
        )
    v3_candidates = store.candidates_for_prefix("phase10-pilot:live:v3:")
    if not v3_candidates and not any(":v3:" in run["task_key"] for run in pilot_runs):
        lines.extend(
            [
                "Prompt-v3 refinement is prepared but not run: two candidates each in English, "
                "Devanagari Hindi and Roman Hinglish, targeting stock imagery and scripted humor.",
                "",
            ]
        )
    lines.extend(["## Actual candidate evidence", ""])
    if candidates:
        for item in candidates:
            lines.extend(
                [
                    (
                        f"### {item.get('language')} / {item.get('primary_category')} / "
                        f"{item.get('format')} / {item.get('record_status')}"
                    ),
                    "",
                    str(item.get("display_text", "")),
                    "",
                    (
                        f"Tone: {item.get('emotional_tone')}; script: {item.get('script')}; "
                        f"read-time estimate: {item.get('reading_time_seconds')} seconds."
                    ),
                    f"Creative intent: {item.get('creative_intent')}",
                    (
                        "Validation warnings/rejections: "
                        f"{', '.join(item.get('warnings', [])) or 'none'}."
                    ),
                    "Qualitative review: pending; no subjective score has been assigned.",
                    "",
                ]
            )
    else:
        lines.append(
            "No prompt-v3 candidates from the separately planned 54-candidate evaluation have "
            "been generated. The retained v1 baseline and probes are reported separately."
        )
    lines.extend(
        [
            "## Comparison and limitations",
            "",
            (
                "Phase 9's strongest synthetic examples included specific everyday observations, "
                "while the prompt-v1 Phase 10 baseline showed everyday-prop and decorative-"
                "metaphor bias in four of six evaluation samples; two were more directly "
                "emotional. "
                "The three separate probe samples were requested as everyday relatability. These "
                "nine samples motivated v2. V2 and v3 pilots subsequently explored direct emotion, "
                "humor and multilingual writing. V4 added selected owner examples, concept-first "
                "structure and local reference-writing shapes."
            ),
            (
                "The v1/v2/v3 candidate history is preserved, including weak or rejected samples. "
                "The owner accepted v4 as sufficient Phase 10 evidence while reserving further "
                "creative gains for later trend-intelligence, originality and quality-evaluation "
                "phases."
            ),
            (
                "The owner reviewed the v4 gallery and approved the direction as noticeably closer "
                "to the intended creative standard. This is approval of the representative pilot, "
                "not a claim that every candidate is strong. The final language gate rejected one "
                "English-only item labelled Hinglish; a previous v2 Hinglish label was also "
                "corrected. Deterministic checks do not certify idiom."
            ),
            (
                f"Current Pacific quota-day Gemini usage is {usage['reported_input_tokens']} "
                f"reported input plus {usage['reported_output_tokens']} reported output tokens; "
                f"{local_tokens_remaining} of the local {client.daily_estimated_token_limit}-token "
                f"cap remains, with {local_requests_remaining} of {client.daily_request_limit} "
                "request slots available. The previous quota day ended at 19,380/20,000 because "
                "failed HTTP 503 reservations were retained (3,268 estimated input and 13,635 "
                "reserved output tokens); one proven pre-inference denial was reconciled. These "
                "are local caps and records, not Google's account quota."
            ),
            (
                "Prompt v1 preserved six evaluation examples and three separate probes; v2 "
                "generated nine, v3 six, and v4 twelve (four per language). "
                "After final validation, "
                "v2 has eight usable, v3 six usable and v4 eleven usable; one v2 and one v4 "
                "candidate were rejected for incorrect Hinglish labels. The planned "
                "54-candidate evaluation "
                "was not run. All prompt-version records remain separate."
            ),
            (
                "Exact-reference checking is local exact-string hashing, and within-batch "
                "near-duplicate detection uses token-set Jaccard. Neither establishes worldwide "
                "originality. Language/script checks are deterministic and do not certify idiom or "
                "cultural authenticity. Creative-quality review remains manual."
            ),
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def write_gallery_with_status(root: Path) -> Path:
    from reelstudio.creativity.gallery import write_gallery

    path = write_gallery(root)
    if not ContentStore(root).candidates():
        error = ContentStore(root).latest_evaluation_error() or "no_live_result"
        if error == "provider_http_503":
            detail = (
                "Gemini returned HTTP 503 after bounded retries. The local token-budget issue "
                "is resolved; no candidate text was received. Resume the saved run with "
                "reel content evaluate --live when the provider accepts requests."
            )
        else:
            detail = f"No live candidate text is available. Latest evaluation status: {error}."
        document = path.read_text(encoding="utf-8")
        document = document.replace(
            "</main></html>",
            '<section><h2>Live evaluation pending</h2><article class="card">'
            + detail
            + "</article></section></main></html>",
        )
        path.write_text(document, encoding="utf-8")
    return path
