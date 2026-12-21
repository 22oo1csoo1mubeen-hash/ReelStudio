"""Small synthetic capability suite and private local evaluation report."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from reelstudio.intelligence.contracts import Capability, IntelligenceRequest
from reelstudio.intelligence.service import IntelligenceClient

SCHEMA: dict[str, Any] = {
    "type": "object",
    "required": ["response", "language", "rationale"],
    "properties": {
        "response": {"type": "string", "minLength": 4, "maxLength": 280},
        "language": {"type": "string", "enum": ["English", "Hindi", "Hinglish"]},
        "rationale": {"type": "string", "minLength": 5, "maxLength": 180},
    },
}


@dataclass(frozen=True)
class EvaluationCase:
    case_id: str
    task: str
    prompt: str
    language: str
    capabilities: frozenset[Capability] = frozenset({Capability.TEXT, Capability.STRUCTURED})
    image_data: bytes | None = None


def synthetic_cases() -> list[EvaluationCase]:
    return [
        EvaluationCase(
            "en-original",
            "creative_expression",
            "Write one original, quiet line about choosing yourself after a difficult day.",
            "English",
        ),
        EvaluationCase(
            "hi-native",
            "creative_expression",
            (
                "देवनागरी हिंदी में एक स्वाभाविक, संक्षिप्त पंक्ति लिखें जो बारिश के बाद "
                "मिली छोटी-सी उम्मीद व्यक्त करे।"
            ),
            "Hindi",
        ),
        EvaluationCase(
            "hinglish",
            "creative_expression",
            (
                "Latin-script Hinglish mein ek natural line likho: doston ke saath simple "
                "chai wali shaam ki khushi."
            ),
            "Hinglish",
        ),
        EvaluationCase(
            "emotion",
            "emotional_interpretation",
            (
                "Explain briefly why the fictional line ‘The room felt bigger after the goodbye’ "
                "suggests grief, then write a distinct original response."
            ),
            "English",
            frozenset({Capability.TEXT, Capability.STRUCTURED, Capability.REASONING}),
        ),
        EvaluationCase(
            "humour",
            "relatable_humour",
            (
                "Write an affectionate, non-mean one-line joke about opening the fridge twice and "
                "expecting new snacks."
            ),
            "English",
        ),
        EvaluationCase(
            "visual",
            "visual_description",
            (
                "Describe this synthetic illustration in one sentence, focusing only on visible "
                "colors and shapes."
            ),
            "English",
            frozenset({Capability.TEXT, Capability.STRUCTURED, Capability.VISION}),
            _synthetic_image(),
        ),
        EvaluationCase(
            "search-query",
            "background_query",
            (
                "Create one concise stock-photo search query for a quiet nostalgic friendship "
                "reel. Avoid named people and brands."
            ),
            "English",
        ),
        EvaluationCase(
            "format-following",
            "structured_reasoning",
            (
                "Return a concise response that follows every field and length rule in the "
                "required JSON schema."
            ),
            "English",
            frozenset({Capability.TEXT, Capability.STRUCTURED, Capability.REASONING}),
        ),
        EvaluationCase(
            "culture",
            "cultural_context",
            (
                "Write a natural Hindi line about missing home during a festival; avoid literal "
                "translation and stereotypes."
            ),
            "Hindi",
        ),
        EvaluationCase(
            "variety",
            "creative_instruction",
            "Give one fresh, understated line about friendship that uses no clichés and does not rhyme.",  # noqa: E501
            "English",
        ),
    ]


def run_evaluation(
    client: IntelligenceClient,
    *,
    output_dir: Path,
    offline: bool = False,
    resume: bool = True,
    max_cases: int = 10,
) -> dict[str, Any]:
    if not 1 <= max_cases <= len(synthetic_cases()):
        raise ValueError("Evaluation case limit must be between one and ten")
    cases = synthetic_cases()[:max_cases]
    started = time.monotonic()
    output_dir.mkdir(parents=True, exist_ok=True)
    report_path = output_dir / "evaluation.json"
    prior: list[dict[str, Any]] = []
    if resume and report_path.exists():
        try:
            previous = json.loads(report_path.read_text(encoding="utf-8"))
            if previous.get("mode") == ("offline_mock" if offline else "live_provider"):
                prior = [
                    item for item in previous.get("results", []) if item.get("status") == "success"
                ]
        except (OSError, ValueError):
            prior = []
    prior_by_id = {item.get("case_id"): item for item in prior}
    results: list[dict[str, Any]] = [
        prior_by_id[case.case_id] for case in cases if case.case_id in prior_by_id
    ]
    for case in cases:
        if case.case_id in prior_by_id:
            continue
        request = IntelligenceRequest(
            task=case.task,
            prompt=case.prompt,
            capabilities=case.capabilities,
            template_id="visual_eval" if case.image_data else "creative_eval",
            language=case.language,
            response_schema=SCHEMA,
            max_output_tokens=300,
            image_data=case.image_data,
        )
        try:
            response = client.generate(request, offline=offline)
            results.append(
                {
                    "case_id": case.case_id,
                    "status": "success",
                    "provider": response.provider,
                    "model": response.model,
                    "routing_reason": response.routing_reason,
                    "latency_seconds": round(response.elapsed_seconds, 3),
                    "reported_input_tokens": response.reported_input_tokens,
                    "reported_output_tokens": response.reported_output_tokens,
                    "response": response.data,
                }
            )
        except Exception as exc:
            results.append(
                {
                    "case_id": case.case_id,
                    "status": "failed",
                    "error_code": getattr(exc, "code", "evaluation_error"),
                    "error": str(exc),
                }
            )
            report = _report(offline, results, started)
            _write_report(output_dir, report)
            return report
        report = _report(offline, results, started)
        _write_report(output_dir, report)
    return _report(offline, results, started)


def _report(offline: bool, results: list[dict[str, Any]], started: float) -> dict[str, Any]:
    return {
        "created_at": datetime.now(UTC).isoformat(),
        "mode": "offline_mock" if offline else "live_provider",
        "synthetic_only": True,
        "private_knowledge_context_included": False,
        "requested_cases": len(synthetic_cases()),
        "completed_cases": len(results),
        "successes": sum(result["status"] == "success" for result in results),
        "failures": sum(result["status"] == "failed" for result in results),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "results": results,
    }


def _write_report(output_dir: Path, report: dict[str, Any]) -> None:
    report_path = output_dir / "evaluation.json"
    temporary = report_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, report_path)
    (output_dir / "evaluation.md").write_text(_markdown(report), encoding="utf-8")


def _synthetic_image() -> bytes:
    from io import BytesIO

    image = Image.new("RGB", (320, 240), (242, 186, 142))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 145, 320, 240), fill=(68, 90, 112))
    draw.ellipse((210, 25, 270, 85), fill=(255, 228, 162))
    draw.polygon([(0, 150), (95, 78), (190, 150)], fill=(121, 130, 123))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _markdown(report: dict[str, Any]) -> str:
    rows = [
        "# Phase 9 AI capability evaluation",
        "",
        f"- Mode: `{report['mode']}`",
        f"- Synthetic cases: {report['completed_cases']} / {report['requested_cases']}",
        f"- Successful: {report['successes']}; failed: {report['failures']}",
        f"- Elapsed: {report['elapsed_seconds']} seconds",
        "- No private reference or Knowledge Base context was transmitted.",
        "",
        "| Case | Status | Latency (s) | Response |",
        "|---|---|---:|---|",
    ]
    for result in report["results"]:
        response = (
            result.get("response", {}).get("response", "")
            if isinstance(result.get("response"), dict)
            else ""
        )
        response = response.replace("|", "\\|").replace("\n", " ")
        rows.append(
            f"| {result['case_id']} | {result['status']} | {result.get('latency_seconds', '')} | "
            f"{response} |"
        )
    rows.append("")
    return "\n".join(rows)
