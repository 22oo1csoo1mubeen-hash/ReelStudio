"""Hardened, bounded, single-call batched AI critic for shortlisted Reel text candidates.

Fixes V7's Hinglish truncation/schema failure by:
  - Reserving ample output token headroom (210 tokens per candidate + 260 overhead, max 3600)
    so 15-18 reviews never truncate mid-JSON.
  - Keeping critic reasons ultra-concise (<= 12 words) to cut latency & token cost.
  - NEVER showing the critic generator self-scores, explanations, or persuasive metadata
    (prevents confirmation bias).
  - Parsing defensively: handles duplicate IDs, mismatched/missing IDs, out-of-range numbers,
    unexpected enum values, partial responses, and timeouts without crashing generation.
  - Supporting single-call cross-language batch evaluation for normal production shortlists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from reelstudio.intelligence.contracts import Capability, IntelligenceRequest

CRITIC_VERSION = "phase25-critic-v3"
_VALID_VERDICTS = frozenset({"exceptional", "strong", "acceptable", "mediocre", "weak", "reject"})
_SCORE_KEYS = (
    "semantic_clarity",
    "logical_coherence",
    "emotional_authenticity",
    "natural_language",
    "originality",
    "relatability",
    "category_accuracy",
    "meaningful_insight",
)

CRITIC_SYSTEM = """You are a demanding senior Instagram Reels editor evaluating short-form text
written in English, Roman Hindi, or Hinglish.

DISCRIMINATE HONESTLY — DO NOT dump everything into 'acceptable':
- 'exceptional' (9-10): Memorable, natural, human, save/send-worthy; zero filler.
- 'strong' (8): Genuinely engaging, crisp, original, emotionally or comedically sharp.
- 'acceptable' (6-7): Clear and publishable, though slightly familiar or safe.
- 'mediocre' (5): Technically fine but boring, generic, predictable, or slightly wordy.
- 'weak' (3-4): Forced metaphor, artificial phrasing, awkward Hinglish, mild grammar slip,
  generic self-help, or soft category mismatch.
- 'reject' (1-2): Cryptic fragment, fake profundity, wrong language, badly broken metaphor,
  major grammar error, clear category mismatch (joke tagged motivation, breakup tagged romance),
  or obvious cliché/slogan.

Also compare candidates RELATIVELY inside the batch — identify the best 1-2 lines and flag any
near-identical ideas or emotional conclusions.

Specifically catch:
- Artificial Hinglish phrases ('silent contrast', 'personal chat window', 'yaadon ka notification',
  'reality check na de de', 'effortlessly click ho jaye', 'band room ki light').
- Generic English openers/advice ('Waiting for the right mood...', 'People do not leave because...',
  'Love isn't a grand storm...').
- Unnatural Hindi gender/verb agreement (masculine 'cup/phone/room/plan' takes 'ka', not 'ki').
- Wrong language (e.g. Hindi text under English label, pure Hindi under Hinglish label).
- Category accuracy (jokes != motivation, hostel memories != romance, life != friendship).

Reward equally:
- Relatable, genuinely funny, warm, or nostalgic POVs and everyday scenarios.
- Clear, understated emotional insights, contrasts, wordplay, and accessible poetry.

Keep each reason VERY concise (at most 12 words). Return strictly valid JSON matching the schema."""

# Intentionally omits brittle tight maxLength limits on strings inside schema so a slightly
# wordier reason never wastes 4 retries; local parser truncates cleanly instead.
CRITIC_SCHEMA = {
    "type": "object",
    "required": ["reviews"],
    "properties": {
        "reviews": {
            "type": "array",
            "items": {
                "type": "object",
                "required": [
                    "id",
                    *_SCORE_KEYS,
                    "pseudo_depth_risk",
                    "verdict",
                    "reason",
                ],
                "properties": {
                    "id": {"type": "string"},
                    "semantic_clarity": {"type": "integer"},
                    "logical_coherence": {"type": "integer"},
                    "emotional_authenticity": {"type": "integer"},
                    "natural_language": {"type": "integer"},
                    "originality": {"type": "integer"},
                    "relatability": {"type": "integer"},
                    "category_accuracy": {"type": "integer"},
                    "meaningful_insight": {"type": "integer"},
                    "pseudo_depth_risk": {"type": "boolean"},
                    "suggested_category": {"type": "string"},
                    "verdict": {"type": "string"},
                    "reason": {"type": "string"},
                },
            },
        }
    },
}


@dataclass(frozen=True)
class CriticReview:
    candidate_id: str
    scores: dict[str, float]
    pseudo_depth_risk: bool
    suggested_category: str
    verdict: str
    reason: str
    normalized_notes: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.candidate_id,
            "scores": self.scores,
            "pseudo_depth_risk": self.pseudo_depth_risk,
            "suggested_category": self.suggested_category,
            "verdict": self.verdict,
            "reason": self.reason,
            "normalized_notes": list(self.normalized_notes),
        }


def parse_critic_payload(
    payload: Any,
    expected_ids: set[str],
) -> tuple[dict[str, CriticReview], list[str]]:
    """Defensively parse raw critic payload into clean CriticReview records."""
    issues: list[str] = []
    if not isinstance(payload, dict):
        return {}, ["critic_payload_not_dict"]
    raw_reviews = payload.get("reviews")
    if not isinstance(raw_reviews, list):
        return {}, ["critic_reviews_not_list"]

    out: dict[str, CriticReview] = {}
    seen_ids: set[str] = set()
    for idx, row in enumerate(raw_reviews):
        if not isinstance(row, dict):
            issues.append(f"row_{idx}_not_dict")
            continue
        cid = str(row.get("id") or "").strip()
        if not cid:
            issues.append(f"row_{idx}_missing_id")
            continue
        if cid not in expected_ids:
            issues.append(f"unexpected_id:{cid}")
            continue
        if cid in seen_ids:
            issues.append(f"duplicate_id:{cid}")
            continue
        seen_ids.add(cid)

        row_notes: list[str] = []
        scores: dict[str, float] = {}
        for key in _SCORE_KEYS:
            val = row.get(key)
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                row_notes.append(f"defaulted_{key}")
                scores[key] = 5.0
                continue
            clamped = max(1.0, min(10.0, float(val)))
            if clamped != float(val):
                row_notes.append(f"clamped_{key}")
            scores[key] = clamped

        raw_verdict = str(row.get("verdict") or "acceptable").strip().casefold()
        if raw_verdict not in _VALID_VERDICTS:
            row_notes.append(f"normalized_verdict:{raw_verdict}")
            if "reject" in raw_verdict or "bad" in raw_verdict:
                raw_verdict = "reject"
            elif "exceptional" in raw_verdict:
                raw_verdict = "exceptional"
            elif "strong" in raw_verdict or "great" in raw_verdict:
                raw_verdict = "strong"
            elif "mediocre" in raw_verdict or "avg" in raw_verdict or "flat" in raw_verdict:
                raw_verdict = "mediocre"
            elif "weak" in raw_verdict or "poor" in raw_verdict:
                raw_verdict = "weak"
            elif "usable" in raw_verdict or "ok" in raw_verdict or "good" in raw_verdict:
                raw_verdict = "acceptable"
            else:
                raw_verdict = "acceptable"

        raw_reason = " ".join(str(row.get("reason") or "").split())[:140]
        raw_suggested = str(row.get("suggested_category") or "").strip()[:48]
        pseudo = bool(row.get("pseudo_depth_risk", False))
        out[cid] = CriticReview(
            candidate_id=cid,
            scores=scores,
            pseudo_depth_risk=pseudo,
            suggested_category=raw_suggested,
            verdict=raw_verdict,
            reason=raw_reason,
            normalized_notes=tuple(row_notes),
        )

    missing = expected_ids - set(out.keys())
    if missing:
        issues.append(f"missing_ids:{len(missing)}")
    return out, issues


def critique_candidates(
    client: Any,
    items: list[dict[str, str]],
    *,
    offline: bool = False,
    max_items: int = 18,
) -> tuple[dict[str, CriticReview], dict[str, object]]:
    """Evaluate up to `max_items` candidates (single or multi-language) in ONE bounded call."""
    meta: dict[str, object] = {
        "critic_version": CRITIC_VERSION,
        "called": False,
        "requested": min(len(items), max_items),
        "reviewed": 0,
        "missing": 0,
        "input_tokens": None,
        "output_tokens": None,
        "elapsed_seconds": 0.0,
        "parse_issues": [],
        "error": None,
    }
    if offline or not items or client is None:
        return {}, meta

    shortlist = items[:max_items]
    expected_ids = {str(it["id"]).strip() for it in shortlist if str(it.get("id") or "").strip()}
    # Unbiased input: send ONLY id, target language, declared category, format, and raw text.
    # Never send generator self-scores, explanations, or central_concept claims!
    lines = ["Evaluate each candidate objectively on its actual text only:"]
    for it in shortlist:
        lines.append(
            f"- id={it['id']} | lang={it.get('language', '')} | cat={it.get('category', '')} "
            f"| text={json_escape(it.get('text', ''))}"
        )
    # Generous headroom prevents V7's 2335-token truncation failure!
    max_out = min(4096, max(768, 280 + len(shortlist) * 215))
    try:
        resp = client.generate(
            IntelligenceRequest(
                task="creative_text_critic",
                prompt="\n".join(lines),
                system_instruction=CRITIC_SYSTEM,
                capabilities=frozenset({Capability.TEXT, Capability.STRUCTURED}),
                response_schema=CRITIC_SCHEMA,
                temperature=0.15,
                max_output_tokens=max_out,
            ),
            offline=False,
        )
        meta["called"] = True
        meta["input_tokens"] = resp.reported_input_tokens
        meta["output_tokens"] = resp.reported_output_tokens
        meta["elapsed_seconds"] = round(float(resp.elapsed_seconds or 0.0), 2)
        out, issues = parse_critic_payload(resp.data, expected_ids)
        meta["reviewed"] = len(out)
        meta["missing"] = len(expected_ids - set(out.keys()))
        meta["parse_issues"] = issues
        return out, meta
    except Exception as exc:
        meta["error"] = str(exc)
        return {}, meta


def json_escape(text: str) -> str:
    return " ".join(text.replace("\n", " / ").split())
