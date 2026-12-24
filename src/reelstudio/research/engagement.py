"""Small-sample-safe engagement comparison, deliberately gated by provider permission."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from statistics import median
from typing import Any


def compare_within_creator(
    observations: list[dict[str, Any]],
    *,
    provider: str,
    provider_analysis_authorized: bool = False,
    minimum_comparison_posts: int = 5,
) -> dict[str, Any]:
    """Compare per-follower interactions only when explicit provider use is allowed.

    The routine is not wired to Meta records. With permission absent, it returns before
    reading metric values. Test fixtures can exercise the math without real platform data.
    """
    if provider == "meta_business_discovery" and not provider_analysis_authorized:
        return {
            "state": "disabled_pending_provider_permission",
            "comparisons": [],
            "reason": "Meta Platform Data use for derived performance comparisons is unverified.",
        }
    if minimum_comparison_posts < 5:
        raise ValueError("Performance comparisons require at least five baseline posts.")
    grouped: dict[tuple[str, str, int], list[tuple[str, float]]] = {}
    for item in observations:
        try:
            creator = str(item["creator_key"])
            media_type = str(item["media_type"])
            published = _parse_time(item["published_at"])
            observed = _parse_time(item["observed_at"])
            followers = _positive_number(item.get("followers"))
            likes = _nonnegative_number(item.get("likes"))
            comments = _nonnegative_number(item.get("comments"))
        except (KeyError, TypeError, ValueError):
            continue
        if not creator or not media_type or followers is None or likes is None or comments is None:
            continue
        age_days = (observed - published).total_seconds() / 86400
        if age_days < 0 or age_days > 365:
            continue
        # Cohorts use one-week publication-age buckets; missing counters never become zero.
        cohort = (creator, media_type, int(age_days // 7))
        per_follower = (likes + comments) / followers
        grouped.setdefault(cohort, []).append((str(item.get("item_key", "")), per_follower))

    comparisons: list[dict[str, Any]] = []
    for (creator, media_type, age_bucket), values in sorted(grouped.items()):
        if len(values) < minimum_comparison_posts + 1:
            continue
        for item_key, ratio in values:
            baseline = [value for other_key, value in values if other_key != item_key]
            if len(baseline) < minimum_comparison_posts:
                continue
            center = median(baseline)
            deviations = [abs(value - center) for value in baseline]
            mad = median(deviations)
            robust_delta = None if mad == 0 else (ratio - center) / (1.4826 * mad)
            comparisons.append(
                {
                    "item_key": item_key,
                    "creator_key": creator,
                    "media_type": media_type,
                    "age_bucket_days": age_bucket * 7,
                    "observed_interactions_per_follower": ratio,
                    "creator_median": center,
                    "robust_deviation": robust_delta,
                    "relative_signal": (
                        "insufficient_mad_variation"
                        if robust_delta is None
                        else "unusual_relative_signal"
                        if abs(robust_delta) >= 3.5
                        else "within_baseline"
                    ),
                    "baseline_n": len(baseline),
                    "interpretation": (
                        "within-creator relative signal; not organic virality or causation"
                    ),
                }
            )
    return {
        "state": "computed" if comparisons else "insufficient_evidence",
        "comparisons": comparisons,
        "reason": (
            "Age-matched baseline unavailable, missing metrics, or too few same-creator posts."
            if not comparisons
            else "Robust median/MAD comparisons are within creator and publication-age cohort only."
        ),
    }


def _parse_time(value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError
    return parsed.astimezone(UTC)


def _positive_number(value: Any) -> float | None:
    number = _nonnegative_number(value)
    return number if number is not None and number > 0 else None


def _nonnegative_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) and number >= 0 else None
