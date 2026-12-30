"""Search, local suitability scoring, and provider-independent discovery orchestration."""

from __future__ import annotations

import re
import sqlite3
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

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
    WikimediaCommonsProvider,
)
from reelstudio.media.background_settings import load_background_settings
from reelstudio.media.extra_providers import (
    CoverrProvider,
    InternetArchiveProvider,
    NasaMediaProvider,
    PexelsProvider,
    UnsplashProvider,
)


class BackgroundDiscovery:
    def __init__(
        self, project_root: Path, providers: list[BackgroundProvider] | None = None
    ) -> None:
        self.root = project_root
        self.library = BackgroundLibrary(project_root)
        self.settings = load_background_settings(project_root)
        self.providers = providers or [
            PixabayProvider(project_root),
            WikimediaCommonsProvider(project_root),
            NasaMediaProvider(project_root),
            InternetArchiveProvider(project_root),
            OpenverseProvider(project_root),
            CoverrProvider(project_root),
            UnsplashProvider(project_root),
            PexelsProvider(project_root),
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

    def replenish_for_queries(
        self,
        *,
        queries: tuple[str, ...],
        media_kinds: tuple[str, ...] = ("photo", "video"),
        max_requests: int | None = None,
        max_downloads: int | None = None,
        category: str = "",
        emotional_tone: str = "",
        preferred_providers: tuple[str, ...] | None = None,
    ) -> dict[str, Any]:
        """Bounded, cursor-rotating fresh acquisition with strict visual deduplication."""
        from reelstudio.media.background_download import BackgroundProviderError, download_candidate
        from reelstudio.media.background_memory import BackgroundMemory
        from reelstudio.media.background_models import BackgroundError

        memory = BackgroundMemory(
            self.root,
            cooldown_reels=self.settings.cooldown_reels,
            allow_reuse_after_cooldown=self.settings.allow_reuse_after_cooldown,
        )
        req_budget = (
            self.settings.max_search_requests_per_run
            if max_requests is None
            else max(0, max_requests)
        )
        dl_budget = (
            self.settings.max_downloads_per_run if max_downloads is None else max(0, max_downloads)
        )
        provider_order = preferred_providers or self.settings.providers
        provider_stats = memory.provider_metrics()

        def _provider_rank(prov: BackgroundProvider) -> tuple[float, str, int, str]:
            st = provider_stats.get(prov.name) or {}
            searches = int(st.get("searches", 0))
            sr = float(st.get("search_ok", 0)) / searches if searches >= 3 else 0.75
            dls = int(st.get("downloads", 0))
            dup_rate = float(st.get("dup_rejects", 0)) / max(1, dls) if dls >= 3 else 0.0
            # Higher reliability and lower duplicate rate first; rotate by oldest last_used_at.
            reliability = round(sr - (0.35 * dup_rate), 2)
            last_used = str(st.get("last_used_at") or "")
            config_idx = provider_order.index(prov.name) if prov.name in provider_order else 99
            return (-reliability, last_used, config_idx, prov.name)

        active_providers = [
            p
            for name in provider_order
            for p in self.providers
            if p.name == name and p.available() and not self.library.cooldown_remaining(p.name)
        ]
        if preferred_providers is None:
            active_providers.sort(key=_provider_rank)
        summary: dict[str, Any] = {
            "requests_made": 0,
            "cache_hits": 0,
            "candidates_seen": 0,
            "downloaded": [],
            "downloaded_by_provider": {},
            "providers_tried": [],
            "skipped_existing_or_cooldown": 0,
            "rejected_duplicates": 0,
            "quality_rejected": 0,
            "failures": [],
        }
        if not active_providers or not queries or req_budget <= 0 or dl_budget <= 0:
            return summary

        existing_assets = self.library.list()
        known_ids = {item.asset_id for item in existing_assets if item.file_path}
        recent_creators = memory.recent_creators(limit=12)
        requests_used = 0
        downloads_used = 0
        candidate_pool: list[BackgroundCandidate] = []
        seen_in_batch: set[str] = set()
        providers_tried: set[str] = set()
        video_unsupported = {"openverse", "unsplash"}
        photo_unsupported = {"archive", "coverr"}
        other_photo_providers = {
            p.name
            for p in active_providers
            if p.name not in photo_unsupported and p.name != "pixabay"
        }

        # Phase 1: Plan bounded search tasks in exact deterministic cursor order,
        # then execute the network I/O concurrently (zero change to search rules or scoring).
        search_tasks: list[tuple[BackgroundProvider, str, str, int, str, BackgroundSearch]] = []
        for query in queries:
            if len(search_tasks) >= req_budget:
                break
            for kind in media_kinds:
                if len(search_tasks) >= req_budget:
                    break
                for provider in active_providers:
                    if len(search_tasks) >= req_budget:
                        break
                    if kind == "video" and provider.name in video_unsupported:
                        continue
                    if kind == "photo" and provider.name in photo_unsupported:
                        continue
                    # Standard Pixabay keys cap photos at 1280px (below 1080x1920 crop gate).
                    if kind == "photo" and provider.name == "pixabay" and other_photo_providers:
                        continue
                    page_num, order = memory.next_search_cursor(
                        provider=provider.name, query=query, media_kind=kind
                    )
                    request = BackgroundSearch(
                        query=query,
                        media_kind=kind,  # type: ignore[arg-type]
                        page=page_num,
                        per_page=self.settings.per_query_limit,
                        orientation="vertical",
                        order=order,  # type: ignore[arg-type]
                    )
                    providers_tried.add(provider.name)
                    search_tasks.append((provider, query, kind, page_num, order, request))

        def _run_search(
            task: tuple[BackgroundProvider, str, str, int, str, BackgroundSearch],
        ) -> tuple[ProviderPage | None, int, str | None]:
            prov, _q, _k, _p, _o, req = task
            t0 = time.perf_counter()
            try:
                pg = self.search(req, provider_name=prov.name)
                return pg, int((time.perf_counter() - t0) * 1000), None
            except (OSError, RuntimeError, ValueError) as exc:
                return None, int((time.perf_counter() - t0) * 1000), str(exc)[:240]

        search_results: list[tuple[ProviderPage | None, int, str | None]] = []
        if len(search_tasks) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(search_tasks))) as pool:
                search_results = list(pool.map(_run_search, search_tasks))
        else:
            search_results = [_run_search(t) for t in search_tasks]

        for (provider, query, kind, page_num, order, _request), (
            page,
            elapsed_ms,
            err_msg,
        ) in zip(search_tasks, search_results, strict=True):
            if err_msg is not None or page is None:
                memory.record_provider_metric(
                    provider.name,
                    searches=1,
                    latency_ms=elapsed_ms,
                    error=err_msg or "search_failed",
                )
                summary["failures"].append(
                    {
                        "provider": provider.name,
                        "query": query,
                        "kind": kind,
                        "error": err_msg or "search_failed",
                    }
                )
                continue
            if page.cached:
                summary["cache_hits"] += 1
            else:
                requests_used += 1
                memory.record_provider_metric(
                    provider.name,
                    searches=1,
                    search_ok=1,
                    latency_ms=elapsed_ms,
                )
            memory.record_search_history(
                provider=provider.name,
                media_kind=kind,
                query=query,
                page=page_num,
                sort_order=order,
                result_count=len(page.candidates),
            )
            memory.advance_search_cursor(
                provider=provider.name,
                query=query,
                media_kind=kind,
                page_used=page_num,
                order_used=order,
                total_hits=page.total_results,
                per_page=self.settings.per_query_limit,
            )
            for item in page.candidates:
                summary["candidates_seen"] += 1
                if item.asset_id in seen_in_batch or item.asset_id in known_ids:
                    summary["skipped_existing_or_cooldown"] += 1
                    continue
                seen_in_batch.add(item.asset_id)
                eligibility = memory.check_eligibility(
                    asset_id=item.asset_id,
                    provider=item.provider,
                    provider_asset_id=item.provider_asset_id,
                    source_url=item.listing_url,
                )
                if not eligibility.eligible:
                    summary["skipped_existing_or_cooldown"] += 1
                    continue
                # Quick crop resolution gate before spending bandwidth.
                cw, ch = portrait_crop_resolution(item.width, item.height)
                if (
                    cw < self.settings.minimum_portrait_width
                    or ch < self.settings.minimum_portrait_height
                ):
                    summary["quality_rejected"] += 1
                    memory.record_provider_metric(provider.name, quality_rejects=1)
                    continue
                candidate_pool.append(
                    replace(
                        item,
                        category=category or item.category,
                        emotional_tone=emotional_tone or item.emotional_tone,
                    )
                )

        # Diversify downloads & prefer aestheticness: native portrait, cinematic/candid cues,
        # quality engagement signals, unseen creators, and balanced provider spread.
        def _rank_key(cand: BackgroundCandidate) -> tuple[int, int, float, str]:
            kind_pref = 0 if cand.media_kind in media_kinds else 1
            creator_repeat = 1 if cand.creator.casefold() in recent_creators else 0
            aesthetic = _aesthetic_candidate_score(cand)
            return (kind_pref, creator_repeat, -aesthetic, cand.asset_id)

        candidate_pool.sort(key=_rank_key)
        used_creators_now: set[str] = set()
        used_providers_now: dict[str, int] = {}
        # Phase 2: Select diversified candidates first, then download bounded waves concurrently.
        eligible_download_queue: list[BackgroundCandidate] = []
        distinct_provider_count = len({c.provider for c in candidate_pool})
        for cand in candidate_pool:
            ck = cand.creator.casefold()
            if ck and ck in used_creators_now and len(candidate_pool) > dl_budget:
                continue
            if used_providers_now.get(cand.provider, 0) >= 2 and distinct_provider_count > 1:
                continue
            if ck:
                used_creators_now.add(ck)
            used_providers_now[cand.provider] = used_providers_now.get(cand.provider, 0) + 1
            eligible_download_queue.append(cand)

        def _run_download(
            cand: BackgroundCandidate,
        ) -> tuple[BackgroundCandidate, Any, Exception | None]:
            try:
                dl = download_candidate(
                    self.root,
                    cand,
                    library=self.library,
                    reject_near_duplicates=True,
                )
                return cand, dl, None
            except Exception as exc:
                return cand, None, exc

        q_idx = 0
        rate_limited = False
        while (
            downloads_used < dl_budget and q_idx < len(eligible_download_queue) and not rate_limited
        ):
            wave_size = min(4, dl_budget - downloads_used, len(eligible_download_queue) - q_idx)
            wave = eligible_download_queue[q_idx : q_idx + wave_size]
            q_idx += wave_size
            if len(wave) > 1:
                with ThreadPoolExecutor(max_workers=len(wave)) as pool:
                    wave_results = list(pool.map(_run_download, wave))
            else:
                wave_results = [_run_download(wave[0])]
            for cand, downloaded, exc in wave_results:
                if exc is not None:
                    if isinstance(exc, BackgroundProviderError):
                        memory.record_provider_metric(
                            cand.provider, downloads=1, error=str(exc)[:240]
                        )
                        summary["failures"].append(
                            {
                                "provider": cand.provider,
                                "asset_id": cand.asset_id,
                                "error": str(exc)[:240],
                            }
                        )
                        if exc.status == 429:
                            rate_limited = True
                    elif isinstance(exc, BackgroundError):
                        msg = str(exc)
                        if "duplicate" in msg.casefold():
                            summary["rejected_duplicates"] += 1
                            memory.record_provider_metric(
                                cand.provider, downloads=1, dup_rejects=1, error=msg[:240]
                            )
                        else:
                            summary["quality_rejected"] += 1
                            memory.record_provider_metric(
                                cand.provider, downloads=1, quality_rejects=1, error=msg[:240]
                            )
                            summary["failures"].append(
                                {
                                    "provider": cand.provider,
                                    "asset_id": cand.asset_id,
                                    "error": msg[:240],
                                }
                            )
                    else:
                        summary["failures"].append(
                            {
                                "provider": cand.provider,
                                "asset_id": cand.asset_id,
                                "error": str(exc)[:240],
                            }
                        )
                    continue
                downloads_used += 1
                memory.record_provider_metric(cand.provider, downloads=1, download_ok=1)
                known_ids.add(downloaded.asset_id)
                summary["downloaded"].append(downloaded.asset_id)
                summary["downloaded_by_provider"][cand.provider] = (
                    summary["downloaded_by_provider"].get(cand.provider, 0) + 1
                )

        summary["requests_made"] = requests_used
        summary["providers_tried"] = sorted(providers_tried)
        return summary


_AESTHETIC_POS_TERMS = {
    "aesthetic",
    "rain",
    "rainy",
    "window",
    "light",
    "sunlight",
    "shadow",
    "morning",
    "evening",
    "dusk",
    "twilight",
    "night",
    "street",
    "alley",
    "train",
    "bus",
    "railway",
    "cafe",
    "coffee",
    "sky",
    "clouds",
    "fog",
    "mist",
    "reflection",
    "balcony",
    "corridor",
    "vintage",
    "film",
    "quiet",
    "minimal",
    "calm",
    "bokeh",
    "silhouette",
    "sunset",
    "sunrise",
    "horizon",
    "empty",
    "candid",
    "cinematic",
    "moody",
}
_AESTHETIC_NEG_TERMS = {
    "corporate",
    "office",
    "meeting",
    "business",
    "handshake",
    "logo",
    "banner",
    "sale",
    "poster",
    "infographic",
    "chart",
    "diagram",
    "screenshot",
    "meme",
    "cartoon",
    "illustration",
    "vector",
    "clipart",
    "icon",
    "watermark",
    "selfie",
    "conference",
    "lecture",
    "news",
    "advertisement",
    "promo",
}


def _aesthetic_candidate_score(cand: BackgroundCandidate) -> float:
    """Rank candidates by aesthetic suitability: portrait framing, mood cues & engagement."""
    score = 0.0
    if cand.height >= cand.width:
        score += 2.0
    cw, ch = portrait_crop_resolution(cand.width, cand.height)
    if cw >= 1080 and ch >= 1920:
        score += 1.0
    if cw >= 1440 and ch >= 2560:
        score += 0.4
    words = set(_words(" ".join((cand.title, *cand.tags))))
    pos_hits = len(words & _AESTHETIC_POS_TERMS)
    neg_hits = len(words & _AESTHETIC_NEG_TERMS)
    score += min(2.0, pos_hits * 0.35)
    score -= neg_hits * 1.25
    tech = cand.technical if isinstance(cand.technical, dict) else {}
    likes = tech.get("likes")
    if isinstance(likes, (int, float)) and likes > 0:
        import math

        score += min(1.5, math.log10(likes + 1) * 0.45)
    d2v = tech.get("d2v_ratio")
    if isinstance(d2v, (int, float)) and d2v > 0:
        score += min(0.8, float(d2v) * 2.0)
    return score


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
