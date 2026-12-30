"""Deterministic gate-before-ranking and diverse batch selection."""

from __future__ import annotations

import re
import uuid
from difflib import SequenceMatcher
from typing import Any

from reelstudio.ranking.models import (
    CandidateRecord,
    DimensionResult,
    GateOutcome,
    PairEvaluation,
    RankedCandidate,
    RankingPolicy,
    RankingSession,
    SelectionMode,
    utc_now,
)

_STATUS_SCORE = {"pass": 85.0, "warning": 55.0, "review_required": 35.0, "fail": 0.0}


class RankingEngine:
    """Rank only after hard gates; never convert unknown evidence into full credit."""

    def __init__(self, policy: RankingPolicy | None = None) -> None:
        self.policy = policy or RankingPolicy()

    def rank(
        self,
        candidates: tuple[CandidateRecord, ...] | list[CandidateRecord],
        *,
        mode: SelectionMode = "evaluation",
        target_count: int = 2,
        session_id: str | None = None,
        provider_usage: dict[str, Any] | None = None,
    ) -> RankingSession:
        if not 1 <= target_count <= self.policy.max_selected:
            raise ValueError(
                f"Target selection count must be between 1 and {self.policy.max_selected}."
            )
        records = tuple(candidates)
        if len(records) > self.policy.max_candidates:
            raise ValueError(
                f"Candidate pool exceeds the configured "
                f"{self.policy.max_candidates}-candidate limit."
            )
        if len({item.revision_id for item in records}) != len(records):
            raise ValueError("A ranking pool cannot contain duplicate revision IDs.")
        prelim: list[
            tuple[
                CandidateRecord,
                tuple[DimensionResult, ...],
                GateOutcome,
                float,
                float,
                float,
                float,
            ]
        ] = []
        for item in records:
            dimensions = self._dimensions(item)
            gate = self._gate(item, mode)
            score, upper, coverage, confidence = self._aggregate(dimensions)
            prelim.append((item, dimensions, gate, score, upper, coverage, confidence))

        order = sorted(
            range(len(prelim)),
            key=lambda i: (
                prelim[i][2].status == "fail",
                prelim[i][2].status == "ineligible",
                prelim[i][2].status == "review_required",
                -prelim[i][3],
                -prelim[i][5],
                prelim[i][0].candidate_id,
                prelim[i][0].revision_id,
            ),
        )
        pair_rows: list[PairEvaluation] = []
        best_selection: tuple[int, ...] = ()
        best_total = float("-inf")
        selection_pool = [i for i, row in enumerate(prelim) if self._may_select(row[2], mode)]
        if target_count == 1:
            if selection_pool:
                best_selection = (
                    min(
                        selection_pool,
                        key=lambda i: (
                            -prelim[i][3],
                            -prelim[i][5],
                            prelim[i][0].candidate_id,
                        ),
                    ),
                )
        elif selection_pool:
            # Exact pair search bounded by 20 candidates. Prefer distinct categories whenever
            # multiple categories pass the gate so daily pairs stay genuinely varied.
            from itertools import combinations

            combo_size = min(target_count, len(selection_pool))
            distinct_total = -1.0
            distinct_selection: tuple[int, ...] = ()
            for combo in combinations(selection_pool, combo_size):
                total = sum(prelim[i][3] for i in combo)
                pair_values: list[PairEvaluation] = []
                blocked = False
                for left_pos in range(len(combo)):
                    for right_pos in range(left_pos + 1, len(combo)):
                        left, right = combo[left_pos], combo[right_pos]
                        pair = self._pair(prelim[left][0], prelim[right][0])
                        pair_rows.append(pair)
                        pair_values.append(pair)
                        if pair.duplicate_blocked:
                            blocked = True
                        total += (
                            pair.diversity_score
                            * self.policy.diversity_pair
                            / max(1, target_count - 1)
                        )
                if blocked:
                    continue
                key = tuple(prelim[i][0].candidate_id for i in combo)
                best_key = tuple(prelim[i][0].candidate_id for i in best_selection)
                if total > best_total or (total == best_total and key < best_key):
                    best_total, best_selection = total, combo
                cats = {prelim[i][0].category.casefold().strip() for i in combo}
                if len(cats) == combo_size:
                    d_key = tuple(prelim[i][0].candidate_id for i in distinct_selection)
                    if total > distinct_total or (total == distinct_total and key < d_key):
                        distinct_total, distinct_selection = total, combo
            if distinct_selection:
                best_selection = distinct_selection

        if not best_selection and selection_pool:
            best_selection = (
                min(
                    selection_pool,
                    key=lambda i: (-prelim[i][3], -prelim[i][5], prelim[i][0].candidate_id),
                ),
            )
        selected_revisions = tuple(prelim[i][0].revision_id for i in best_selection)
        selected_indices = set(best_selection)
        selected_pair = [
            self._pair(prelim[a][0], prelim[b][0])
            for p, a in enumerate(best_selection)
            for b in best_selection[p + 1 :]
        ]
        ranked: list[RankedCandidate] = []
        for position, index in enumerate(order, start=1):
            item, dims, gate, score, upper, coverage, confidence = prelim[index]
            pair_bonuses = [
                pair.diversity_score
                for pair in selected_pair
                if item.revision_id in {pair.first_revision_id, pair.second_revision_id}
            ]
            rationale = self._rationale(
                item, dims, gate, score, coverage, index in selected_indices
            )
            ranked.append(
                RankedCandidate(
                    item.candidate_id,
                    item.revision_id,
                    round(score, 2),
                    round(upper, 2),
                    round(coverage, 3),
                    round(confidence, 3),
                    dims,
                    gate,
                    position,
                    index in selected_indices,
                    mode,
                    round(max(pair_bonuses, default=0.0), 2),
                    rationale,
                )
            )
        shortage = None
        if len(selected_revisions) < target_count:
            shortage = (
                f"Requested {target_count} candidate(s), but only {len(selected_revisions)} "
                f"candidate(s) passed the {mode} selection gates. No failed candidate was added."
            )
        return RankingSession(
            session_id or str(uuid.uuid4()),
            utc_now(),
            mode,
            target_count,
            self.policy,
            records,
            tuple(ranked),
            selected_revisions,
            tuple(_unique_pairs(pair_rows)),
            shortage,
            provider_usage or {"requests": 0, "tokens": 0, "external_calls": 0},
        )

    def _gate(self, item: CandidateRecord, mode: SelectionMode) -> GateOutcome:
        hard: list[str] = []
        uncertain: list[str] = []
        reasons: list[str] = []
        if not item.text.strip():
            hard.append("content is empty")
        if item.script.casefold() != "latin" or not _latin(item.text):
            hard.append("production language contract requires Latin-script text")
        if item.privacy_restricted:
            hard.append("candidate has a privacy restriction")
        assessment = item.quality_assessment
        if not assessment:
            uncertain.append("no linked Phase 17 quality assessment")
        else:
            if assessment.get("candidate_id") not in {None, item.candidate_id}:
                hard.append("quality assessment belongs to another candidate")
            binding = assessment.get("revision_binding")
            if isinstance(binding, dict) and binding.get("matched") is False:
                uncertain.append("quality evidence does not match the exact text/render revision")
            elif assessment.get("revision_id") != item.revision_id:
                uncertain.append(
                    "quality assessment is not explicitly bound to this candidate revision"
                )
            if assessment.get("stage") not in {"pre_render", "post_render"}:
                uncertain.append("quality assessment stage is invalid or missing")
            critical = [
                check
                for check in assessment.get("checks", [])
                if isinstance(check, dict)
                and check.get("critical")
                and check.get("status") == "fail"
            ]
            critical_integrity = [
                check
                for check in critical
                if not (
                    mode == "evaluation"
                    and (
                        check.get("check_id") == "background.eligibility"
                        or str(check.get("dimension", "")).casefold() == "production"
                    )
                )
            ]
            if critical_integrity:
                hard.append(
                    "critical quality defect: "
                    + ", ".join(c.get("check_id", "unknown") for c in critical_integrity)
                )
            mandatory_failures = [
                check
                for check in assessment.get("checks", [])
                if isinstance(check, dict)
                and check.get("status") == "fail"
                and check.get("applicability") == "required"
                and (
                    str(check.get("dimension", "")).casefold() == "technical"
                    or str(check.get("check_id", "")).startswith("content.script")
                    or any(
                        token in str(check.get("check_id", "")).casefold()
                        for token in ("text_bounds", "safe_area", "clipping", "decode", "integrity")
                    )
                )
            ]
            already_listed = {check.get("check_id") for check in critical}
            mandatory_failures = [
                c for c in mandatory_failures if c.get("check_id") not in already_listed
            ]
            if mandatory_failures:
                hard.append(
                    "mandatory integrity/readability failure: "
                    + ", ".join(c.get("check_id", "unknown") for c in mandatory_failures)
                )
            if assessment.get("technical_validity_status") == "fail":
                hard.append("technical integrity assessment failed")
            if assessment.get("originality_status") == "fail":
                hard.append("confirmed originality violation")
            if assessment.get("stage") != "post_render":
                uncertain.append("post-render media evidence is missing")
            coverage = assessment.get("coverage", {})
            if isinstance(coverage, dict) and coverage.get("required_unassessed", 0):
                uncertain.append("required quality evidence is unassessed")
        orig_status = _orig_status(item)
        if orig_status == "fail":
            hard.append("confirmed duplicate/originality violation")
        elif orig_status in {"review_required", "not_assessed"}:
            uncertain.append("originality is uncertain or lacks eligible comparison history")
        if item.source_authorized is not True:
            uncertain.append("source authorization is not verified")
        bg_eligible = item.background.get("production_eligible") is True
        bg_authorized = item.background.get("authorized") is True
        if not bg_eligible or not bg_authorized:
            reasons.append("background is not verified for production use")
        if item.background.get("provenance") in (None, ""):
            uncertain.append("background provenance is missing")
        production_eligible = (
            not hard
            and not uncertain
            and bg_eligible
            and bg_authorized
            and item.source_authorized is True
        )
        if hard:
            status = "fail"
        elif mode == "production" and (uncertain or not production_eligible):
            status = "review_required" if uncertain else "ineligible"
        elif mode == "evaluation" and uncertain:
            status = "review_required"
        elif not production_eligible:
            status = "ineligible"
        else:
            status = "pass"
        return GateOutcome(
            status, production_eligible, tuple(reasons), tuple(uncertain), tuple(hard)
        )

    def _dimensions(self, item: CandidateRecord) -> tuple[DimensionResult, ...]:
        weights = self.policy.dimension_weights
        checks = [row for row in item.quality_assessment.get("checks", []) if isinstance(row, dict)]
        result: list[DimensionResult] = []
        for name in (
            "content",
            "visual",
            "originality",
            "music",
            "owner_preference",
            "research_support",
        ):
            score, confidence, evidence, limitation = self._dimension(item, name, checks)
            result.append(
                DimensionResult(name, score, weights[name], confidence, evidence, limitation)
            )
        return tuple(result)

    def _dimension(
        self, item: CandidateRecord, name: str, checks: list[dict[str, Any]]
    ) -> tuple[float | None, float, dict[str, Any], str | None]:
        if name == "content":
            from reelstudio.creativity.quality import evaluate_writing_quality

            chosen = [
                c for c in checks if c.get("dimension") in {"content", "language", "readability"}
            ]
            values = [
                _status_points(c.get("status")) for c in chosen if c.get("status") != "not_assessed"
            ]
            if not values:
                return None, 0.0, {}, "No measurable content or language checks."
            density = _reading_density(chosen)
            if density is not None:
                values.append(density)
            base_score = sum(values) / len(values)
            craft = evaluate_writing_quality(
                item.text,
                language=item.language,
                category=item.category,
                format_label=item.writing_format,
            )
            # Blend measurable readability/integrity (40%) with honest textual craft (60%)
            # so clear, natural writing outranks cryptic pseudo-depth fragments.
            blended = 0.40 * base_score + 0.60 * craft.score
            return (
                blended,
                0.60,
                {
                    "measured_checks": len(values),
                    "reading_density_proxy": density,
                    "writing_craft_score": round(craft.score, 2),
                    "length_bucket": craft.length_bucket,
                    "writing_technique": craft.technique,
                    "direction_group": craft.direction_group,
                    "pseudo_depth_flags": list(craft.pseudo_depth_flags),
                    "category_flags": list(craft.category_flags),
                    "craft_signals": {k: round(v, 3) for k, v in craft.signals.items()},
                    "craft_flags": list(craft.negative_flags),
                },
                "Heuristic textual craft signals only; resonance remains a human judgment.",
            )
        if name == "visual":
            evidence = {}
            values: list[float] = []
            contrast = _find_number(
                item.typography, ("contrast_ratio_10th_percentile", "contrast_ratio", "p10_ratio")
            )
            if contrast is None:
                for check in checks:
                    contrast = _find_number(
                        check.get("evidence", {}),
                        ("contrast_ratio_10th_percentile", "ratio", "contrast_ratio"),
                    )
                    if contrast is not None:
                        break
            if contrast is not None:
                values.append(_contrast_points(contrast))
                evidence["text_region_contrast_ratio"] = contrast
            font_size = _find_number(item.typography, ("actual_font_size", "font_size", "size_px"))
            if font_size is None:
                for check in checks:
                    font_size = _find_number(
                        check.get("evidence", {}), ("actual_font_size", "font_size", "size_px")
                    )
                    if font_size is not None:
                        break
            if font_size is not None:
                values.append(_size_points(font_size))
                evidence["resolved_font_size_px"] = font_size
            bounds = item.typography.get("normalized_bounds")
            if isinstance(bounds, (list, tuple)) and len(bounds) == 4:
                area = max(
                    0.0,
                    (float(bounds[2]) - float(bounds[0])) * (float(bounds[3]) - float(bounds[1])),
                )
                values.append(max(0.0, min(100.0, 100.0 - area * 90.0)))
                evidence["normalized_text_area"] = round(area, 4)
            safe = item.typography.get("safe_area_ok")
            if isinstance(safe, bool):
                values.append(100.0 if safe else 0.0)
                evidence["safe_area_ok"] = safe
            if not values:
                return None, 0.0, {}, "No renderer-measured visual evidence is attached."
            return (
                sum(values) / len(values),
                0.7,
                evidence,
                "Background semantic fit and aesthetic quality are not inferred.",
            )
        if name == "originality":
            status = _orig_status(item)
            if status == "not_assessed":
                return None, 0.0, {}, "No eligible comparison history was supplied."
            status_value = {
                "pass": 75.0,
                "warning": 50.0,
                "review_required": 35.0,
                "fail": 0.0,
            }.get(status)
            signals = item.originality.get("signals", [])
            exact = bool(item.originality.get("confirmed_exact_duplicate"))
            if exact:
                status_value = 0.0
            similarity = _find_number(item.originality, ("max_similarity", "similarity_score"))
            if similarity is not None:
                status_value = min(status_value or 100.0, max(0.0, 100.0 * (1.0 - similarity)))
            if status_value is None:
                return None, 0.0, {}, "Originality decision is unavailable."
            return (
                status_value,
                0.35,
                {
                    "decision": status,
                    "signals": signals,
                    "exact_duplicate": exact,
                    "similarity": similarity,
                },
                "Phase 16 similarities are heuristic; pass is not proof of global uniqueness.",
            )
        if name == "music":
            recommendation = item.music_recommendation
            if not recommendation:
                return None, 0.0, {}, "No named-song metadata is attached."
            options = recommendation.get("options", [])
            primary = (
                options[0]
                if isinstance(options, list) and options and isinstance(options[0], dict)
                else {}
            )
            factors = primary.get("score_factors", {})
            known = [
                _find_number(factors, (key,))
                for key in ("emotional_compatibility", "energy_fit", "background_atmosphere")
            ]
            known = [value for value in known if value is not None]
            status = next(
                (c.get("status") for c in checks if c.get("check_id") == "music.compatibility"),
                None,
            )
            if status == "fail":
                return (
                    0.0,
                    0.8,
                    {"check_status": status, "primary": primary.get("track_title")},
                    None,
                )
            if status in {"warning", "review_required"}:
                known.append(35.0)
            elif status == "pass":
                known.append(80.0)
            if not known:
                return None, 0.0, {}, "Named track exists but suitability metadata is insufficient."
            return (
                sum(known) / len(known),
                0.55,
                {
                    "primary_track": primary.get("track_title"),
                    "score_factors": factors,
                    "check_status": status,
                },
                "Editorial music tags are subjective; availability and rights are unknown.",
            )
        if name == "owner_preference":
            raw = _find_number(item.owner_preference, ("alignment_score", "score"))
            if raw is None:
                return None, 0.0, {}, "No explicit owner preference evidence was supplied."
            confidence = _find_number(item.owner_preference, ("confidence",))
            return (
                raw,
                confidence if confidence is not None else 0.6,
                {
                    "source": item.owner_preference.get("source", "owner-provided"),
                    "evidence_count": item.owner_preference.get("evidence_count", 0),
                    "explanation": item.owner_preference.get("explanation", ""),
                },
                None,
            )
        raw = _find_number(item.research_support, ("verified_score", "score"))
        if raw is None:
            return (
                None,
                0.0,
                {},
                "No verified, relevant research evidence was supplied; "
                "evergreen content is not rejected.",
            )
        return (
            raw,
            0.55,
            {
                "verified_sources": item.research_support.get("verified_sources", 0),
                "freshness": item.research_support.get("freshness"),
            },
            None,
        )

    def _aggregate(
        self, dimensions: tuple[DimensionResult, ...]
    ) -> tuple[float, float, float, float]:
        score = sum((item.score or 0.0) * item.weight / 100 for item in dimensions)
        missing_weight = sum(item.weight for item in dimensions if item.score is None)
        coverage = sum(item.weight for item in dimensions if item.score is not None)
        conf = sum(item.confidence * item.weight for item in dimensions if item.score is not None)
        # Scores are lower-bound evidence scores, not normalized over only known dimensions.
        return score * 100, min(100.0, score * 100 + missing_weight * 100), coverage, min(1.0, conf)

    def _pair(self, first: CandidateRecord, second: CandidateRecord) -> PairEvaluation:
        a, b = _normalize(first.text), _normalize(second.text)
        same_text = bool(a and b and a == b)
        ratio = SequenceMatcher(None, a, b).ratio() if a and b else 0.0
        comparable_language = first.language.casefold() == second.language.casefold()
        same_concept = bool(first.concept_id and first.concept_id == second.concept_id)
        blocked = (
            same_text
            or (comparable_language and ratio >= 0.96)
            or bool(first.originality.get("confirmed_exact_duplicate"))
        )
        score = 0.0
        reasons: list[str] = []
        if blocked:
            reasons.append(
                "Exact text or near-exact same-language text is a mandatory pair exclusion."
            )
        else:
            score = 0.0
            for left, right, points, label in (
                (first.language, second.language, 1.0, "language"),
                (first.category, second.category, 1.5, "theme"),
                (first.writing_format, second.writing_format, 1.0, "writing structure"),
                (
                    first.background.get("scene_category"),
                    second.background.get("scene_category"),
                    2.0,
                    "background scene",
                ),
                (
                    first.background.get("mode"),
                    second.background.get("mode"),
                    1.0,
                    "background mode",
                ),
                (_artist(first), _artist(second), 1.0, "music artist"),
                (
                    first.typography.get("font_family"),
                    second.typography.get("font_family"),
                    0.5,
                    "typography",
                ),
            ):
                if left and right and str(left).casefold() != str(right).casefold():
                    score += points
                    reasons.append(f"Different {label} adds pair diversity.")
            from reelstudio.creativity.categories import emotional_cluster, uses_discovery_frame
            from reelstudio.creativity.techniques import (
                direction_group_for,
                infer_technique_from_text,
            )
            from reelstudio.originality.engine import extract_sentence_skeleton

            c1 = emotional_cluster(first.text, first.category)
            c2 = emotional_cluster(second.text, second.category)
            if c1 == c2:
                score -= 3.2
                reasons.append(f"Shared emotional cluster ({c1}) reduces pair variety.")
            else:
                score += 1.2
                reasons.append("Distinct emotional clusters strengthen pair variety.")
            g1 = direction_group_for(
                infer_technique_from_text(
                    first.text, format_label=first.writing_format, category=first.category
                )
            )
            g2 = direction_group_for(
                infer_technique_from_text(
                    second.text, format_label=second.writing_format, category=second.category
                )
            )
            if g1 != g2:
                score += 0.9
                reasons.append("Pairs an experience Reel with an insight Reel.")
            if uses_discovery_frame(first.text) and uses_discovery_frame(second.text):
                score -= 3.0
                reasons.append("Both Reels reuse the 'finding an old X' discovery frame.")
            s1, s2 = extract_sentence_skeleton(first.text), extract_sentence_skeleton(second.text)
            if s1 and s1 == s2:
                score -= 3.5
                reasons.append(f"Repeated sentence skeleton ({s1}) reduces pair diversity.")
            if same_concept:
                score -= 4.0
                reasons.append("Shared concept identifier reduces pair diversity.")
            score = max(0.0, min(8.0, score))
        return PairEvaluation(first.revision_id, second.revision_id, score, blocked, tuple(reasons))

    def _may_select(self, gate: GateOutcome, mode: SelectionMode) -> bool:
        return (
            gate.status != "fail"
            if mode == "evaluation"
            else gate.status == "pass" and gate.production_eligible
        )

    def _rationale(
        self,
        item: CandidateRecord,
        dims: tuple[DimensionResult, ...],
        gate: GateOutcome,
        score: float,
        coverage: float,
        selected: bool,
    ) -> tuple[str, ...]:
        rationale = [f"Evidence score {score:.2f}/100; dimension coverage {coverage:.0%}."]
        if gate.hard_failures:
            rationale.extend(f"Hard gate: {reason}." for reason in gate.hard_failures)
        if gate.reasons:
            rationale.extend(gate.reasons)
        if gate.uncertain:
            rationale.extend(f"Uncertain: {reason}." for reason in gate.uncertain)
        if selected:
            rationale.append(
                "Selected within the requested mode after mandatory gates and pair comparison."
            )
            if gate.status != "pass":
                rationale.append(
                    "This is an evaluation selection only; it is not production-ready."
                )
        missing = [row.name for row in dims if row.score is None]
        if missing:
            rationale.append("Unassessed dimensions receive no score: " + ", ".join(missing) + ".")
        return tuple(rationale)


def _unique_pairs(rows: list[PairEvaluation]) -> list[PairEvaluation]:
    unique: dict[tuple[str, str], PairEvaluation] = {}
    for row in rows:
        key = tuple(sorted((row.first_revision_id, row.second_revision_id)))
        unique[key] = row
    return list(unique.values())


def _status_points(status: object) -> float:
    return _STATUS_SCORE.get(str(status), 0.0)


def _find_number(value: object, keys: tuple[str, ...]) -> float | None:
    if not isinstance(value, dict):
        return None
    for key in keys:
        raw = value.get(key)
        if isinstance(raw, bool):
            continue
        try:
            number = float(raw)
        except (TypeError, ValueError):
            continue
        if number == number and abs(number) != float("inf"):
            # Editorial/music factors are 0..1; measurement fields are not.
            if (
                key
                in {
                    "emotional_compatibility",
                    "energy_fit",
                    "background_atmosphere",
                    "alignment_score",
                    "score",
                    "verified_score",
                }
                and 0 <= number <= 1
            ):
                number *= 100
            return number
    return None


def _reading_density(checks: list[dict[str, Any]]) -> float | None:
    for check in checks:
        evidence = check.get("evidence")
        if not isinstance(evidence, dict):
            continue
        words = _find_number(evidence, ("words", "word_count"))
        seconds = _find_number(
            evidence, ("reading_seconds", "reading_time_seconds", "duration_seconds")
        )
        if words is not None and seconds and seconds > 0:
            rate = words / seconds
            # A transparent, conservative reading-density proxy; not a readability judgement.
            return max(0.0, min(100.0, 100.0 - abs(rate - 2.2) * 26.0))
    return None


def _contrast_points(ratio: float) -> float:
    return max(0.0, min(100.0, 62.0 + (ratio - 4.5) * 2.8))


def _size_points(size: float) -> float:
    if size < 48:
        return max(0.0, size * 1.35)
    if size <= 96:
        return 100.0
    return max(0.0, 100.0 - (size - 96.0) * 1.8)


def _orig_status(item: CandidateRecord) -> str:
    if item.originality:
        return str(item.originality.get("decision", item.originality.get("status", "not_assessed")))
    return str(item.quality_assessment.get("originality_status", "not_assessed"))


def _normalize(text: str) -> str:
    return " ".join(re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE))


def _latin(text: str) -> bool:
    import unicodedata

    return all(not char.isalpha() or "LATIN" in unicodedata.name(char, "") for char in text)


def _artist(item: CandidateRecord) -> str | None:
    options = item.music_recommendation.get("options", [])
    if isinstance(options, list) and options and isinstance(options[0], dict):
        return str(options[0].get("artist_name") or "") or None
    return None
