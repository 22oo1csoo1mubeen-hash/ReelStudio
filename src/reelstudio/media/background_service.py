"""Search, local suitability scoring, and provider-independent discovery orchestration."""

from __future__ import annotations

import re
import sqlite3
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

from reelstudio.knowledge.base import KnowledgeError, query_knowledge
from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.media.background_models import (
    BackgroundBrief,
    BackgroundCandidate,
    BackgroundSearch,
)
from reelstudio.media.background_providers import (
    BackgroundProvider,
    OpenverseProvider,
    PixabayProvider,
    ProviderPage,
    ProviderRequestError,
)
from reelstudio.media.background_settings import load_background_settings


class BackgroundDiscovery:
    def __init__(
        self, project_root: Path, providers: list[BackgroundProvider] | None = None
    ) -> None:
        self.root = project_root
        self.library = BackgroundLibrary(project_root)
        self.settings = load_background_settings(project_root)
        self.providers = providers or [
            PixabayProvider(project_root),
            OpenverseProvider(project_root),
        ]
        self.last_failures: list[dict[str, str]] = []
        self._last_network_request = 0.0

    def provider(self, name: str | None = None) -> BackgroundProvider:
        name = name or self.settings.provider
        for provider in self.providers:
            if provider.name == name:
                return provider
        raise ValueError(f"Background provider {name!r} is not configured.")

    def search(
        self, request: BackgroundSearch, *, provider_name: str | None = None
    ) -> ProviderPage:
        provider_name = provider_name or self.settings.provider
        provider = self.provider(provider_name)
        cached = self.library.get_search(request, provider=provider_name)
        if cached is not None:
            self.library.save_candidates(cached)
            return ProviderPage(
                provider_name, tuple(cached), len(cached), request.page, request.per_page, {}, True
            )
        remaining = self.library.cooldown_remaining(provider_name)
        if remaining:
            raise ProviderRequestError(
                f"Provider cooldown active; wait about {remaining}s before another live search.",
                status=429,
                cooldown_seconds=remaining,
            )
        elapsed = time.monotonic() - self._last_network_request
        interval = self.settings.minimum_request_interval_seconds
        if self._last_network_request and elapsed < interval:
            time.sleep(interval - elapsed)
        self._last_network_request = time.monotonic()
        try:
            page = provider.search(request)
        except ProviderRequestError as exc:
            self.library.record_provider_event(
                provider=provider_name,
                request_kind=request.media_kind,
                query=request.query,
                status=exc.status,
                rate_headers=exc.rate_headers,
                message=str(exc),
            )
            if exc.cooldown_seconds:
                self.library.set_cooldown(provider_name, exc.cooldown_seconds, str(exc))
            raise
        except RuntimeError as exc:
            self.library.record_provider_event(
                provider=provider_name,
                request_kind=request.media_kind,
                query=request.query,
                status=None,
                message=str(exc),
            )
            raise
        self.library.record_provider_event(
            provider=provider_name,
            request_kind=request.media_kind,
            query=request.query,
            status=200,
            rate_headers=page.rate_limit,
            message=f"results={len(page.candidates)}; total={page.total_results}",
        )
        self.library.save_search(
            request,
            page.candidates,
            ttl_hours=self.settings.search_cache_hours,
            provider=provider_name,
        )
        self.library.save_candidates(list(page.candidates))
        return page

    def local_search(self, text: str) -> list[BackgroundCandidate]:
        terms = set(_words(text))
        if not terms:
            return []
        ranked: list[tuple[int, BackgroundCandidate]] = []
        for candidate in self.library.list():
            haystack = " ".join(
                (
                    candidate.query,
                    candidate.creator,
                    *candidate.tags,
                    *candidate.suitability_reasons,
                )
            )
            score = len(terms & set(_words(haystack)))
            if score:
                ranked.append((score, candidate))
        ranked.sort(key=lambda item: (-item[0], item[1].asset_id))
        return [item[1] for item in ranked]

    def discover(
        self,
        brief: BackgroundBrief,
        *,
        queries: tuple[str, ...],
        per_query: int = 20,
        provider_name: str | None = None,
    ) -> list[BackgroundCandidate]:
        if not queries:
            raise ValueError("At least one generated query is required.")
        traits = local_reference_traits(self.root, brief.category, brief.emotional_tone)
        ranked: dict[str, BackgroundCandidate] = {}
        self.last_failures = []
        if provider_name == "openverse" and brief.media_kind == "mixed":
            kinds = ("photo",)
        else:
            kinds = (brief.media_kind,) if brief.media_kind != "mixed" else ("photo", "video")
        for query in queries:
            for kind in kinds:
                request = BackgroundSearch(
                    query=query,
                    media_kind=kind,
                    per_page=min(per_query, self.settings.per_query_limit),
                )
                try:
                    page = self.search(request, provider_name=provider_name)
                except (OSError, RuntimeError, ValueError) as exc:
                    self.last_failures.append(
                        {"query": query, "media_kind": kind, "error": str(exc)[:400]}
                    )
                    continue
                for candidate in page.candidates:
                    if not _matches_essential_subject(candidate, brief):
                        required = ", ".join(brief.essential_subjects)
                        self.library.record_rejection(
                            candidate.asset_id,
                            query,
                            "Provider title/tags do not contain an essential subject phrase: "
                            f"{required}.",
                        )
                        continue
                    evaluated = score_candidate(candidate, brief, traits)
                    existing = ranked.get(evaluated.asset_id)
                    if existing is None or evaluated.suitability_score > existing.suitability_score:
                        ranked[evaluated.asset_id] = evaluated
        values = sorted(ranked.values(), key=lambda item: (-item.suitability_score, item.asset_id))
        self.library.save_candidates(values)
        return values


def score_candidate(
    candidate: BackgroundCandidate,
    brief: BackgroundBrief,
    reference_traits: tuple[str, ...] = (),
) -> BackgroundCandidate:
    reasons: list[str] = []
    warnings: list[str] = []
    tags = {_canonical_word(item) for item in _words(" ".join((candidate.title, *candidate.tags)))}
    subject_terms = {
        _canonical_word(item)
        for item in _words(" ".join((*brief.essential_subjects, brief.subject)))
    }
    soft_terms = {
        _canonical_word(item)
        for item in _words(
            " ".join(
                (brief.category, brief.emotional_tone, brief.concept, *brief.aesthetic_preferences)
            )
        )
    }
    subject_overlap = len(subject_terms & tags)
    soft_overlap = len(soft_terms & tags)
    relevance = min(1.0, subject_overlap / max(1, len(subject_terms)))
    preference_relevance = min(1.0, soft_overlap / max(1, len(soft_terms)))
    overlap = subject_overlap + soft_overlap
    score = 0.55 * relevance + 0.12 * preference_relevance
    if overlap:
        reasons.append(
            f"Provider title/tags share {subject_overlap} subject terms and "
            f"{soft_overlap} optional mood/category terms."
        )
    else:
        warnings.append("No provider-tag match; review visual relevance manually.")
    crop_width, crop_height = portrait_crop_resolution(candidate.width, candidate.height)
    if crop_width >= 1080 and crop_height >= 1920:
        score += 0.35
        reasons.append(f"Portrait crop can retain {crop_width}x{crop_height} source pixels.")
    else:
        warnings.append(
            f"Expected 9:16 crop is about {crop_width}x{crop_height}; "
            "1080x1920 output would upscale."
        )
    if candidate.height >= candidate.width:
        score += 0.08
        reasons.append("Portrait source orientation reduces crop loss.")
    else:
        warnings.append("Landscape crop may remove important subjects; inspect composition.")
    if candidate.media_kind == "video":
        if candidate.duration_seconds is None or not 3 <= candidate.duration_seconds <= 60:
            warnings.append("Duration is outside the preferred 3–60 second evaluation range.")
        else:
            score += 0.07
            reasons.append(f"Usable source duration: {candidate.duration_seconds:g}s.")
    trait_overlap = len(
        set(_words(" ".join(reference_traits))) & set(_words(" ".join(candidate.tags)))
    )
    if trait_overlap:
        score += min(0.05, 0.01 * trait_overlap)
        reasons.append(f"Soft local reference-guidance tag overlap: {trait_overlap}.")
    if reference_traits:
        warnings.append(
            "Reference traits are collection-specific soft guidance, not popularity evidence."
        )
    warnings.append("Text-safe negative space and subject placement need human visual review.")
    return replace(
        candidate,
        creative_concept=(
            brief.concept
            or brief.subject
            or (brief.essential_subjects[0] if brief.essential_subjects else "")
            or " ".join(brief.category.split())
        ),
        category=brief.category,
        emotional_tone=brief.emotional_tone,
        suitability_score=round(min(1.0, score), 3),
        suitability_reasons=tuple(reasons),
        warnings=tuple(dict.fromkeys(warnings)),
        technical={
            "metadata_only": True,
            "expected_portrait_crop_width": crop_width,
            "expected_portrait_crop_height": crop_height,
        },
    )


def _matches_essential_subject(candidate: BackgroundCandidate, brief: BackgroundBrief) -> bool:
    if not brief.essential_subjects:
        return True
    metadata = {
        _subject_class(item) for item in _words(" ".join((candidate.title, *candidate.tags)))
    }
    return any(
        bool(required := {_subject_class(item) for item in _words(phrase)}) and required <= metadata
        for phrase in brief.essential_subjects
    )


def portrait_crop_resolution(width: int, height: int) -> tuple[int, int]:
    """Pixels retained by the largest centered 9:16 crop without upscaling."""
    if width <= 0 or height <= 0:
        return 0, 0
    if height / width >= 16 / 9:
        crop_width = min(width, int(height * 9 / 16))
        return crop_width, min(height, int(crop_width * 16 / 9))
    crop_height = min(height, int(width * 16 / 9))
    return min(width, int(crop_height * 9 / 16)), crop_height


def local_reference_traits(root: Path, category: str, tone: str) -> tuple[str, ...]:
    filters = {key: value for key, value in (("category", category), ("emotion", tone)) if value}
    if not filters:
        return ()
    try:
        result = query_knowledge(root, filters, limit=4)
    except (KnowledgeError, OSError, ValueError, sqlite3.Error):
        return ()
    if result.get("status") != "matches":
        return ()
    traits: list[str] = []
    for item in result.get("results", []):
        profile = item.get("profile", {})
        for trait in (*profile.get("signature", []), *profile.get("shared_features", [])):
            if isinstance(trait, dict) and isinstance(trait.get("value"), str):
                traits.append(trait["value"])
    return tuple(dict.fromkeys(traits))


def _words(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(item for item in normalized if not unicodedata.combining(item))
    return [item for item in re.findall(r"[\w'-]+", normalized, re.UNICODE) if len(item) > 2]


def _canonical_word(value: str) -> str:
    if value.endswith("ies") and len(value) > 4:
        return value[:-3] + "y"
    if value.endswith("ves") and len(value) > 4:
        return value[:-3] + "f"
    if value.endswith("ches") or value.endswith("shes") or value.endswith("xes"):
        return value[:-2]
    if value.endswith("ing") and len(value) > 5:
        return value[:-3]
    if value.endswith("s") and not value.endswith("ss") and len(value) > 3:
        return value[:-1]
    return value


_SUBJECT_EQUIVALENTS: tuple[frozenset[str], ...] = (
    frozenset({"friend", "friendship", "buddy", "pal", "companion"}),
    frozenset({"laugh", "laughter", "chuckle", "giggle"}),
    frozenset({"cafe", "coffee", "coffeehouse"}),
    frozenset({"window", "windshield", "glass"}),
    frozenset({"train", "railway", "railroad", "locomotive", "railcar", "rail"}),
    frozenset({"bus", "coach", "minibus"}),
    frozenset({"car", "automobile", "vehicle"}),
    frozenset({"rain", "rainy", "raining", "drizzle", "rainfall"}),
    frozenset({"city", "urban", "downtown", "metropolis"}),
    frozenset({"street", "road", "avenue", "lane"}),
    frozenset({"river", "riverside", "riverbank", "waterfront"}),
    frozenset({"walk", "stroll", "pedestrian"}),
    frozenset({"person", "people", "human"}),
)


def _subject_class(value: str) -> str:
    normalized = _canonical_word(value)
    for equivalents in _SUBJECT_EQUIVALENTS:
        if normalized in equivalents:
            return min(equivalents)
    return normalized
