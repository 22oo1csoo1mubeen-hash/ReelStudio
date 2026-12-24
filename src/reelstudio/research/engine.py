"""Sequential, cache-aware research orchestration and persistent run summaries."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from reelstudio.research.meta import DEFAULT_META_MEDIA_FIELDS, MetaBusinessDiscoveryProvider
from reelstudio.research.models import (
    ResearchRunSummary,
    SourceItem,
    utc_now,
)
from reelstudio.research.providers import (
    YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED,
    ResearchProviderError,
    YouTubeDataAPIProvider,
    get_google_trends_rss,
    get_youtube_blog_rss,
    normalize_google_trends,
    normalize_youtube_blog,
)
from reelstudio.research.queries import build_queries
from reelstudio.research.store import ResearchStore, add_days, add_seconds
from reelstudio.research.trends import (
    TavilyProvider,
    TrendMemory,
    build_evergreen_recommendations,
    build_query_intents,
    build_recommendations,
    classify_trend_signals,
    prioritize_query_intents,
    reclassify_tavily_item,
    reserve_tavily_credit,
    settle_tavily_credit,
    tavily_usage,
)
from reelstudio.research.watchlist import CreatorWatchlist

_NORMALIZER_VERSION = "v2"
# The current Phase 13 use case classifies and combines public video results into
# creative research. YouTube's developer guidance prohibits inferring content
# category/type and creating derived data from API Data, so no key or policy URL
# can make this use case eligible. Keep the adapter inert unless the use case is
# redesigned and the owner has independently verified permission.


class ResearchEngine:
    """Collect small, sourced metadata batches without AI or media downloads."""

    def __init__(self, project_root: Path) -> None:
        self.root = project_root.resolve()
        self.store = ResearchStore(self.root)
        self.settings = _load_settings(self.root)
        self.youtube = YouTubeDataAPIProvider(
            self.root,
            timeout_seconds=float(self.settings["timeout_seconds"]),
        )
        self.meta = MetaBusinessDiscoveryProvider(
            self.root,
            timeout_seconds=float(self.settings["timeout_seconds"]),
            media_fields=tuple(self.settings.get("meta_media_fields", DEFAULT_META_MEDIA_FIELDS)),
        )
        self.watchlist = CreatorWatchlist(self.root)
        self.tavily = TavilyProvider(
            self.root, timeout_seconds=float(self.settings["timeout_seconds"])
        )
        self.trend_memory = TrendMemory(self.store)
        self._last_request = 0.0
        self.store.expire_provider_data("meta_business_discovery")
        self.store.refresh_meta_caption_labels()
        self.store.expire_provider_data("google_trends_rss")
        self.store.refresh_search_interest_labels()
        self.store.expire_provider_data("tavily_search")
        self.store.expire_provider_data("youtube_blog_rss")
        default_report = (
            self.root
            / "references"
            / "reports"
            / "internet-research"
            / "phase13-review"
            / "index.html"
        )
        if default_report.exists():
            age = datetime.now(UTC).timestamp() - default_report.stat().st_mtime
            if age >= 30 * 86400:
                default_report.unlink(missing_ok=True)

    def sources(self) -> list[dict[str, Any]]:
        return [
            {
                "id": "meta_business_discovery",
                "source_type": "direct_instagram_evidence",
                "configured": self.meta.configured(),
                "access": "Read-only Instagram professional-account Business Discovery.",
                "evidence": (
                    "Accessible public professional-account metadata, captions and supported "
                    "point-in-time metrics."
                ),
                "limitations": [
                    "This is a curated-account sample, not platform-wide discovery.",
                    "Captions do not establish on-screen text or visual composition.",
                    "No media URLs, thumbnails, or Reel downloads are requested.",
                    "Token type and expiry are not inspectable without same-app debug credentials.",
                ],
                "url": "https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery",
            },
            {
                "id": "tavily_search",
                "source_type": "cultural_editorial",
                "configured": self.tavily.configured(),
                "access": "Optional third-party web search; no Meta Platform Data may be sent.",
                "evidence": ("Search snippets and canonical URLs, as public editorial evidence."),
                "url": "https://docs.tavily.com/sdk/python/quick-start",
                "pricing_url": "https://www.tavily.com/pricing",
                "limitations": [
                    "Search snippets are editorial leads, not Instagram engagement evidence.",
                    "The owner must verify pay-as-you-go is off; the app never enables it.",
                    "Query intents exclude Meta captions, metrics and derived labels.",
                ],
            },
            {
                "id": "google_trends_rss",
                "source_type": "search_interest",
                "configured": True,
                "access": "Public Google Trends Trending Now RSS export; country scoped.",
                "evidence": "Google Search query and approximate traffic bucket when present.",
                "url": "https://trends.google.com/trending?geo=IN",
            },
            {
                "id": "youtube_blog_rss",
                "source_type": "creator_editorial",
                "configured": True,
                "access": "Public official YouTube Blog RSS feed.",
                "evidence": "Editorial title, bounded summary, date and canonical URL.",
                "url": "https://blog.youtube/rss/",
            },
            {
                "id": "youtube_data_api",
                "source_type": "adjacent_short_form_api",
                "configured": False,
                "credentials_present": self.youtube.configured(),
                "policy_urls_ready": False,
                "expiry_cleanup_enabled": False,
                "access": "Official API key required; the value is never shown or persisted.",
                "evidence": "Disabled for derived creative research from API Data.",
                "url": "https://developers.google.com/youtube/data",
                "terms_url": "https://www.youtube.com/t/terms",
                "developer_policy_url": "https://developers.google.com/youtube/terms/developer-policies",
                "limitations": [
                    "API short filter is under four minutes, not a Shorts-only classifier.",
                    "Policy prohibits inferred video type and derived API data in this workflow.",
                    "The configured key has not been used; no API results are stored or reported.",
                ],
            },
            {
                "id": "meta_content_library",
                "source_type": "direct_instagram_evidence",
                "configured": False,
                "access": "Controlled access; research approval and institutional terms required.",
                "evidence": "Unavailable locally without approved Meta Content Library access.",
                "url": "https://developers.facebook.com/documentation/meta-content-library",
            },
            {
                "id": "google_trends_api",
                "source_type": "search_interest",
                "configured": False,
                "access": "Google Trends API is a limited alpha; tester access is not assumed.",
                "evidence": "The public RSS export is used instead; the alpha API is not called.",
                "url": "https://developers.google.com/search/apis/trends",
            },
        ]

    def run_tavily(self, *, max_queries: int = 4) -> ResearchRunSummary:
        """Run a user-invoked, cached Tavily basic-search pilot under local budgets."""
        if not self.tavily.configured():
            raise ResearchProviderError(
                "Tavily is not configured. Add TAVILY_API_KEY to the ignored local "
                ".env.local file.",
                error_code="credentials_missing",
                request_count=0,
            )
        query_cap = int(self.settings["tavily_max_queries_per_run"])
        if not 1 <= max_queries <= query_cap:
            raise ValueError(f"Tavily pilot must use between 1 and {query_cap} queries.")
        run_id = str(uuid.uuid4())
        started = utc_now()
        summary = ResearchRunSummary(
            run_id=run_id,
            started_at=started,
            completed_at=started,
            status="running",
            query_count=max_queries,
            notes=[
                "Tavily basic Search only; generated answers, extraction, crawl and "
                "images are disabled.",
                "Search rank is not Instagram popularity or engagement.",
                "No Meta Platform Data or private Creative Knowledge Base data was "
                "used in queries.",
                "Each uncached request reserves one local credit before network access.",
            ],
        )
        self.store.start_run(
            run_id,
            started,
            {"provider": "tavily_search", "max_queries": max_queries, "search_depth": "basic"},
        )
        errors: list[str] = []
        items_total = saved_total = duplicate_total = request_total = 0
        candidate_leads = 0
        intents = prioritize_query_intents(
            build_query_intents(), self.store.quality_feedback("tavily_search")
        )[:max_queries]
        cache_ttl = int(self.settings["tavily_cache_seconds"])
        for intent in intents:
            started_query = utc_now()
            cooldown_until = self.store.provider_cooldown_until("tavily_search")
            if cooldown_until and cooldown_until > started_query:
                errors.append("provider_cooldown")
                self.store.record_query(
                    run_id=run_id,
                    provider="tavily_search",
                    query_text=intent.text,
                    window_name="30d",
                    status="provider_cooldown",
                    request_count=0,
                    cache_hit=False,
                    error_code="provider_cooldown",
                    error_message="Tavily is paused until its recorded Retry-After cooldown ends.",
                    started_at=started_query,
                    completed_at=utc_now(),
                )
                break
            cache_key = hashlib.sha256(
                json.dumps(
                    {
                        "text": intent.text,
                        "purpose": intent.purpose,
                        "domains": intent.include_domains,
                        "time_range": intent.time_range,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()
            cached = self.store.cache_get("tavily_search", cache_key)
            if cached and cached["expires_at"] > utc_now():
                fetched_items = tuple(
                    reclassify_tavily_item(item) for item in self.store.load_cached_items(cached)
                )
                saved, duplicates = self._save_items(
                    run_id, fetched_items, started_query, meta_ttl=True
                )
                saved_total += saved
                duplicate_total += duplicates
                items_total += len(fetched_items)
                summary.evidence_saved += saved
                summary.duplicate_count += duplicates
                summary.items_received += len(fetched_items)
                self.store.record_query(
                    run_id=run_id,
                    provider="tavily_search",
                    query_text=intent.text,
                    window_name="30d",
                    status="cache_hit",
                    request_count=0,
                    cache_hit=True,
                    error_code=None,
                    error_message=None,
                    started_at=started_query,
                    completed_at=utc_now(),
                )
                continue
            try:
                reservation = reserve_tavily_credit(
                    self.store,
                    daily_cap=int(self.settings["tavily_daily_credit_cap"]),
                    monthly_cap=int(self.settings["tavily_monthly_credit_cap"]),
                )
            except ResearchProviderError as exc:
                errors.append(exc.error_code)
                self.store.record_query(
                    run_id=run_id,
                    provider="tavily_search",
                    query_text=intent.text,
                    window_name="30d",
                    status="budget_blocked",
                    request_count=0,
                    cache_hit=False,
                    error_code=exc.error_code,
                    error_message=str(exc),
                    started_at=started_query,
                    completed_at=utc_now(),
                )
                break
            request_total += 1
            try:
                self._pace()
                fetched_items = self.tavily.search(
                    intent,
                    max_results=int(self.settings["tavily_max_results_per_query"]),
                )
                fetched_items = tuple(reclassify_tavily_item(item) for item in fetched_items)
                for item in fetched_items:
                    parsed = urlsplit(item.source_url)
                    parts = parsed.path.strip("/").split("/")
                    if (
                        len(parts) == 1
                        and (parsed.hostname or "").casefold()
                        in {"instagram.com", "www.instagram.com"}
                        and self.watchlist.add_public_profile_candidate(
                            username=parts[0],
                            provenance_url=item.source_url,
                            query_category=intent.category,
                            query_language=intent.language,
                        )
                    ):
                        candidate_leads += 1
                actual_credits = getattr(self.tavily, "last_credits", 1)
                settle_tavily_credit(
                    self.store, reservation, outcome="success", credits=actual_credits
                )
                saved, duplicates = self._save_items(
                    run_id, fetched_items, started_query, meta_ttl=True
                )
                expires = (
                    (datetime.now(UTC) + timedelta(seconds=cache_ttl))
                    .isoformat(timespec="seconds")
                    .replace("+00:00", "Z")
                )
                self.store.cache_put(
                    "tavily_search",
                    cache_key,
                    fetched_items,
                    fetched_at=utc_now(),
                    expires_at=expires,
                )
                saved_total += saved
                duplicate_total += duplicates
                items_total += len(fetched_items)
                summary.evidence_saved += saved
                summary.duplicate_count += duplicates
                summary.items_received += len(fetched_items)
                summary.relevant_count += sum(
                    item.relevance == "possible" for item in fetched_items
                )
                self.store.record_quality_feedback(
                    provider="tavily_search",
                    purpose=intent.purpose,
                    category=intent.category,
                    language=intent.language,
                    result_count=len(fetched_items),
                    heuristic_candidate_count=sum(
                        item.relevance == "possible" for item in fetched_items
                    ),
                )
                self.store.record_query(
                    run_id=run_id,
                    provider="tavily_search",
                    query_text=intent.text,
                    window_name="30d",
                    status="success",
                    request_count=1,
                    cache_hit=False,
                    error_code=None,
                    error_message=None,
                    started_at=started_query,
                    completed_at=utc_now(),
                )
            except ResearchProviderError as exc:
                blocked_before_http = exc.error_code == "network_blocked_before_request"
                if exc.status == 429:
                    self.store.set_provider_cooldown("tavily_search", exc.retry_after_seconds or 60)
                settle_tavily_credit(
                    self.store,
                    reservation,
                    outcome=(
                        "blocked_before_request" if blocked_before_http else "failed_reserved"
                    ),
                    credits=0 if blocked_before_http else None,
                )
                errors.append(exc.error_code)
                self.store.record_query(
                    run_id=run_id,
                    provider="tavily_search",
                    query_text=intent.text,
                    window_name="30d",
                    status="failed",
                    request_count=1,
                    cache_hit=False,
                    error_code=exc.error_code,
                    error_message=str(exc),
                    started_at=started_query,
                    completed_at=utc_now(),
                )
                break
        current = self.store.evidence_for_run(run_id)
        signals = classify_trend_signals(current)
        self.trend_memory.update(signals, current)
        summary.status = "partial" if errors else "complete"
        summary.completed_at = utc_now()
        summary.providers["tavily_search"] = {
            "status": "partial" if errors else "success",
            "requests": request_total,
            "items_received": items_total,
            "evidence_saved": saved_total,
            "duplicates": duplicate_total,
            "unverified_profile_candidate_leads": candidate_leads,
            "local_usage": tavily_usage(self.store),
        }
        summary.errors = [
            {"provider": "tavily_search", "code": error, "message": "See per-query run record."}
            for error in errors
        ]
        self.store.finish_run(run_id, summary.completed_at, summary.status, asdict(summary))
        return summary

    def trend_state(self) -> dict[str, Any]:
        """Return permitted-source signals only; Meta-derived analytics remain gated off."""
        evidence = [
            item
            for provider in ("tavily_search", "google_trends_rss", "youtube_blog_rss")
            for item in self.store.evidence_for_provider(provider)
        ]
        signals = classify_trend_signals(evidence)
        self.trend_memory.update(signals, evidence)
        web_recommendations = build_recommendations(signals, limit=10)
        occupied = {
            (item.category.casefold(), item.language.casefold()) for item in web_recommendations
        }
        evergreen_recommendations = [
            item
            for item in build_evergreen_recommendations(self.root, limit=15)
            if (item.category.casefold(), item.language.casefold()) not in occupied
        ]
        return {
            "signals": [asdict(signal) for signal in signals],
            "memory": self.trend_memory.list(),
            "recommendations": [
                asdict(item) for item in (web_recommendations + evergreen_recommendations)[:15]
            ],
            "usage": tavily_usage(self.store),
            "query_quality_feedback": self.store.quality_feedback("tavily_search"),
            "meta_analytics": {
                "enabled": False,
                "reason": (
                    "Provider-specific permission for derived trend and engagement "
                    "analytics is not established."
                ),
            },
        }

    def run_meta(
        self,
        *,
        max_creators: int = 6,
        per_creator: int = 5,
        refresh_verified: bool = False,
        username: str | None = None,
    ) -> ResearchRunSummary:
        """Fetch bounded, cursor-paginated metadata sequentially for enabled candidates."""
        if not 1 <= max_creators <= 10 or not 1 <= per_creator <= 25:
            raise ValueError("Meta pilot limits must be at most 10 creators and 25 media each.")
        if not self.meta.configured():
            raise ResearchProviderError(
                "Meta Business Discovery credentials are not configured.",
                error_code="credentials_missing",
                request_count=0,
            )
        candidate_pool = [
            item
            for item in self.watchlist.list()
            if item.get("enabled", True)
            and item.get("qualification_status") != "rejected"
            and (
                username is None or str(item.get("username", "")).casefold() == username.casefold()
            )
            and (
                refresh_verified
                or item.get("qualification_status") != "verified_professional_accessible"
            )
        ]
        candidates = self.watchlist.prioritize_candidates(candidate_pool, limit=max_creators)
        if not candidates:
            raise ValueError("Seed or add creator candidates to the local watchlist first.")
        run_id = str(uuid.uuid4())
        started = utc_now()
        summary = ResearchRunSummary(
            run_id=run_id,
            started_at=started,
            completed_at=started,
            status="running",
            query_count=len(candidates),
            notes=[
                "Meta Business Discovery returns metadata only; media are not fetched or analyzed.",
                "Caption labels are local heuristics; visuals and on-screen text remain unknown.",
                "Metrics are point-in-time; view_count may include paid and organic views.",
                "Meta data and derived labels expire locally after 30 days.",
                "Successful API reads verify current validity, not token expiry metadata.",
            ],
        )
        self.store.start_run(
            run_id,
            started,
            {
                "provider": "meta_business_discovery",
                "creator_count": len(candidates),
                "per_creator": per_creator,
            },
        )
        request_budget = int(self.settings["meta_max_requests_per_run"])
        total_requests = 0
        total_received = total_saved = total_duplicates = qualified = successful = 0
        errors: list[str] = []
        error_messages: dict[str, str] = {}
        rejected = 0
        attempted = 0
        stop_run = False
        known_ids = {
            item.source_item_id
            for item in self.store.evidence_for_provider("meta_business_discovery")
        }
        for candidate in candidates:
            username = str(candidate.get("username", ""))
            if not username or request_budget <= 0:
                errors.append("local_request_budget")
                break
            attempted += 1
            cooldown = self.store.provider_cooldown_until("meta_business_discovery")
            if cooldown and cooldown > started:
                errors.append("provider_cooldown")
                break
            creator_items: dict[str, SourceItem] = {}
            cursor: str | None = None
            pages = 0
            creator_accessible = False
            while len(creator_items) < per_creator and pages < 4 and request_budget > 0:
                page = None
                last_error: ResearchProviderError | None = None
                for attempt in range(2):
                    self._pace()
                    try:
                        page = self.meta.fetch_creator(username, limit=per_creator, after=cursor)
                        last_error = None
                        break
                    except ResearchProviderError as exc:
                        last_error = exc
                        total_requests += exc.request_count
                        request_budget -= exc.request_count
                        # One bounded retry for provider 5xx only. A 429 creates a
                        # cooldown; auth, permission, and account errors fail closed.
                        if exc.status is not None and 500 <= exc.status <= 504 and attempt == 0:
                            wait = min(
                                float(self.settings["max_retry_wait_seconds"]),
                                max(1.0, float(exc.retry_after_seconds or 2)),
                            )
                            if request_budget > 0:
                                time.sleep(wait)
                                continue
                        break
                if last_error is not None:
                    exc = last_error
                    errors.append(exc.error_code)
                    if exc.provider_detail:
                        error_messages[exc.error_code] = exc.provider_detail
                    self.watchlist.update(
                        username,
                        last_failure_reason=exc.error_code,
                        qualification_status=(
                            "rejected"
                            if exc.error_code
                            in {
                                "account_unavailable_or_unsupported",
                                "account_or_field_unsupported",
                                "invalid_user_id",
                            }
                            else "candidate_unverified"
                        ),
                        qualification_expires_at=None,
                    )
                    if exc.status == 429:
                        self.store.set_provider_cooldown(
                            "meta_business_discovery", exc.retry_after_seconds or 900
                        )
                    if exc.error_code in {
                        "network_unavailable",
                        "network_timeout",
                        "connection_timeout",
                        "dns_failure",
                        "tls_failure",
                        "proxy_blocked",
                        "token_expired_or_invalid",
                        "permission_or_account_access_denied",
                        "rate_limited",
                        "provider_temporarily_unavailable",
                    } or (exc.status is not None and 500 <= exc.status <= 504):
                        stop_run = True
                    break
                assert page is not None
                calls = page.request_count
                total_requests += calls
                request_budget -= calls
                pages += 1
                creator_accessible = True
                total_received += len(page.items)
                new_items = [
                    item
                    for item in page.items
                    if item.source_item_id not in creator_items
                    and item.source_item_id not in known_ids
                ]
                total_duplicates += len(page.items) - len(new_items)
                for item in new_items:
                    creator_items[item.source_item_id] = item
                    known_ids.add(item.source_item_id)
                saved, duplicates = self._save_items(
                    run_id, tuple(new_items), utc_now(), meta_ttl=True
                )
                total_saved += saved
                total_duplicates += duplicates
                relevant_now = sum(item.relevance in {"relevant", "possible"} for item in new_items)
                rejected += len(new_items) - relevant_now
                self.store.record_query(
                    run_id=run_id,
                    provider="meta_business_discovery",
                    query_text="creator watchlist media page",
                    window_name="recent_api_page",
                    status="success",
                    request_count=calls,
                    cache_hit=False,
                    error_code=None,
                    error_message=None,
                    started_at=started,
                    completed_at=utc_now(),
                )
                if len(creator_items) >= per_creator or not page.next_cursor:
                    break
                if cursor == page.next_cursor:
                    errors.append("repeated_pagination_cursor")
                    break
                cursor = page.next_cursor
            if creator_accessible:
                successful += 1
                qualified += 1
                creator_relevant = sum(
                    item.relevance in {"relevant", "possible"} for item in creator_items.values()
                )
                observed_languages = sorted(
                    {item.language for item in creator_items.values() if item.language}
                )
                observed_scripts = sorted(
                    {item.script for item in creator_items.values() if item.script}
                )
                observed_categories = sorted(
                    {category for item in creator_items.values() for category in item.categories}
                )
                self.watchlist.update(
                    username,
                    qualification_status="verified_professional_accessible",
                    last_successful_retrieval=started,
                    last_failure_reason=None,
                    qualification_expires_at=add_days(started, 30),
                    last_page_media_count=len(creator_items),
                    last_page_relevant_count=creator_relevant,
                    latest_observed_languages=observed_languages,
                    latest_observed_scripts=observed_scripts,
                    latest_observed_categories=observed_categories,
                    latest_caption_relevance_status=(
                        "possible_caption_match_requires_review"
                        if creator_relevant
                        else "no_relevant_caption_match_in_sample"
                    ),
                )
            if stop_run:
                break
        summary.completed_at = utc_now()
        summary.items_received = total_received
        summary.evidence_saved = total_saved
        summary.duplicate_count = total_duplicates
        summary.relevant_count = sum(
            item.relevance in {"relevant", "possible"}
            for item in self.store.evidence_for_run(run_id)
        )
        summary.filtered_unrelated_count = rejected
        summary.errors.extend(
            {
                "provider": "meta_business_discovery",
                "code": code,
                "message": error_messages.get(code, code.replace("_", " ")),
            }
            for code in errors
        )
        summary.providers["meta_business_discovery"] = {
            "status": "success"
            if successful and not errors
            else "partial"
            if successful
            else "failed",
            "eligible_accounts_queried": attempted,
            "accounts_accessible": qualified,
            "items_received": total_received,
            "evidence_saved": total_saved,
            "rejected_by_local_metadata_filter": rejected,
            "request_count": total_requests,
            "local_request_limit": int(self.settings["meta_max_requests_per_run"]),
        }
        summary.status = (
            "complete" if successful and not errors else "partial" if successful else "failed"
        )
        self.store.finish_run(run_id, summary.completed_at, summary.status, asdict(summary))
        return summary

    def run(
        self,
        *,
        categories: tuple[str, ...] = (),
        languages: tuple[str, ...] = ("English", "Hindi", "Hinglish"),
        region: str = "IN",
        window: str = "7d",
        include_youtube_api: bool = False,
    ) -> ResearchRunSummary:
        max_queries = int(self.settings["max_queries_per_run"])
        query_categories = categories or tuple(self.settings["default_categories"])
        queries = build_queries(
            self.root,
            categories=query_categories,
            languages=languages,
            region=region,
            window=window,
            limit=max_queries,
        )
        run_id = str(uuid.uuid4())
        started = utc_now()
        summary = ResearchRunSummary(
            run_id=run_id,
            started_at=started,
            completed_at=started,
            status="running",
            query_count=len(queries),
            notes=[
                "No private reference text, IDs, media or evidence went to providers.",
                "No Gemini inference is used by Phase 13 query construction or extraction.",
                "Query intents stay local; RSS feeds are provider-wide.",
            ],
        )
        run_config = {
            "categories": list(query_categories),
            "languages": list(languages),
            "region": region,
            "window": window,
            "query_count": len(queries),
        }
        self.store.start_run(run_id, started, run_config)
        # Keep cleanup for any legacy YouTube API records from older local builds.
        # The current code never creates such records; no deadline guarantee relies
        # on the machine being powered on because the API path remains disabled.
        self.store.expire_youtube_data(started)
        request_budget = int(self.settings["max_requests_per_run"])
        request_count = 0
        successful_sources = 0
        eligible_sources = 2

        for provider_id in ("google_trends_rss", "youtube_blog_rss"):
            if request_count >= request_budget:
                summary.errors.append(
                    {
                        "provider": provider_id,
                        "code": "local_request_budget",
                        "message": "Run request budget reached.",
                    }
                )
                continue
            cooldown_until = self.store.provider_cooldown_until(provider_id)
            if cooldown_until and cooldown_until > started:
                summary.errors.append(
                    {
                        "provider": provider_id,
                        "code": "provider_cooldown",
                        "message": f"Provider is paused until {cooldown_until}.",
                    }
                )
                self.store.record_error(
                    run_id,
                    provider_id,
                    "skipped",
                    "provider_cooldown",
                    f"Provider paused until {cooldown_until}.",
                )
                continue
            try:
                items, count, cache_hit = self._fetch_rss(
                    provider_id,
                    region,
                    window,
                    request_limit=request_budget - request_count,
                )
                request_count += count
                in_window = tuple(item for item in items if _in_window(item, window, started))
                after_filter = tuple(item for item in in_window if item.relevance != "unrelated")
                summary.filtered_unrelated_count += len(in_window) - len(after_filter)
                saved, duplicates = self._save_items(run_id, after_filter, started)
                summary.items_received += len(items)
                summary.evidence_saved += saved
                summary.duplicate_count += duplicates
                summary.relevant_count += sum(
                    item.relevance in {"relevant", "possible"} for item in after_filter
                )
                summary.providers[provider_id] = {
                    "status": "cached" if cache_hit else "success",
                    "items_received": len(items),
                    "items_in_window": len(after_filter),
                    "evidence_saved": saved,
                    "duplicates": duplicates,
                    "cache_hit": cache_hit,
                    "request_count": count,
                    "source_type": "search_interest"
                    if provider_id == "google_trends_rss"
                    else "creator_editorial",
                }
                successful_sources += 1
                self.store.record_query(
                    run_id=run_id,
                    provider=provider_id,
                    query_text=f"RSS region={region}"
                    if provider_id == "google_trends_rss"
                    else "official YouTube Blog RSS",
                    window_name=window,
                    status="cached" if cache_hit else "success",
                    request_count=count,
                    cache_hit=cache_hit,
                    error_code=None,
                    error_message=None,
                    started_at=started,
                    completed_at=utc_now(),
                )
            except ResearchProviderError as exc:
                request_count += exc.request_count
                if exc.status == 429 and exc.retry_after_seconds:
                    self.store.set_provider_cooldown(provider_id, exc.retry_after_seconds)
                self._record_provider_error(run_id, summary, provider_id, exc)
                self.store.record_query(
                    run_id=run_id,
                    provider=provider_id,
                    query_text=provider_id,
                    window_name=window,
                    status="failed",
                    request_count=exc.request_count,
                    cache_hit=False,
                    error_code=exc.error_code,
                    error_message=str(exc),
                    started_at=started,
                    completed_at=utc_now(),
                )

        if include_youtube_api:
            if (
                not YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED
                or not self.youtube.configured()
                or not self._youtube_api_policy_ready()
            ):
                summary.providers["youtube_data_api"] = {
                    "status": _youtube_skip_reason(self.youtube.configured(), self.settings),
                    "source_type": "adjacent_short_form_api",
                    "request_count": 0,
                }
                summary.notes.append(
                    "YouTube API skipped: creative classification from API Data is disabled."
                )
                eligible_sources += 1
            else:
                youtube_saved = 0
                youtube_items = 0
                youtube_calls = 0
                youtube_errors: list[str] = []
                for query in queries:
                    # A populated result can need one search and one details request.
                    # Leave one slot only for a request that can return metadata without
                    # consuming an untracked statistics call.
                    if request_count >= request_budget:
                        youtube_errors.append("local_request_budget")
                        break
                    try:
                        self._pace()
                        fetched = self.youtube.search(
                            query,
                            max_results=int(self.settings["max_results_per_query"]),
                            include_statistics=request_budget - request_count >= 2,
                        )
                        request_count += fetched.request_count
                        youtube_calls += fetched.request_count
                        youtube_items += len(fetched.items)
                        saved, duplicates = self._save_items(
                            run_id, fetched.items, started, youtube_ttl=True
                        )
                        youtube_saved += saved
                        summary.evidence_saved += saved
                        summary.duplicate_count += duplicates
                        summary.items_received += len(fetched.items)
                        for err in fetched.errors:
                            youtube_errors.append(err.get("code", "statistics_unavailable"))
                            self.store.record_error(
                                run_id,
                                "youtube_data_api",
                                "partial",
                                err.get("code", "statistics_unavailable"),
                                err.get("message", "Statistics request unavailable."),
                            )
                        self.store.record_query(
                            run_id=run_id,
                            provider="youtube_data_api",
                            query_text=query.text,
                            window_name=window,
                            status="partial" if fetched.errors else "success",
                            request_count=fetched.request_count,
                            cache_hit=False,
                            error_code=None,
                            error_message=None,
                            started_at=started,
                            completed_at=utc_now(),
                        )
                    except ResearchProviderError as exc:
                        youtube_errors.append(exc.error_code)
                        self.store.record_query(
                            run_id=run_id,
                            provider="youtube_data_api",
                            query_text=query.text,
                            window_name=window,
                            status="failed",
                            request_count=1,
                            cache_hit=False,
                            error_code=exc.error_code,
                            error_message=str(exc),
                            started_at=started,
                            completed_at=utc_now(),
                        )
                        self._record_provider_error(run_id, summary, "youtube_data_api", exc)
                summary.providers["youtube_data_api"] = {
                    "status": "partial" if youtube_errors else "success",
                    "source_type": "adjacent_short_form_api",
                    "items_received": youtube_items,
                    "evidence_saved": youtube_saved,
                    "request_count": youtube_calls,
                    "error_codes": sorted(set(youtube_errors)),
                }
                if not youtube_errors:
                    successful_sources += 1
                eligible_sources += 1

        summary.completed_at = utc_now()
        if successful_sources == 0:
            summary.status = "failed"
        elif successful_sources < eligible_sources or summary.errors:
            summary.status = "partial"
        else:
            summary.status = "complete"
        summary.notes.append(
            f"Total provider requests this run: {request_count}/{request_budget} local limit."
        )
        self.store.finish_run(run_id, summary.completed_at, summary.status, asdict(summary))
        return summary

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        return self.store.list_runs(limit=limit)

    def evidence_for_run(self, run_id: str):
        return self.store.evidence_for_run(run_id)

    def evidence_for_provider(self, provider: str):
        return self.store.evidence_for_provider(provider)

    def _fetch_rss(
        self, provider_id: str, region: str, window: str, *, request_limit: int = 2
    ) -> tuple[tuple[SourceItem, ...], int, bool]:
        now = utc_now()
        base_key = region if provider_id == "google_trends_rss" else "global"
        cache_key = f"{_NORMALIZER_VERSION}:{base_key}"
        cached = self.store.cache_get(provider_id, cache_key)
        ttl = int(self.settings["cache_seconds"][provider_id])
        if cached and self.store.cache_is_fresh(cached, now):
            return self.store.load_cached_items(cached), 0, True
        if request_limit < 1:
            raise ResearchProviderError(
                "Local request budget is exhausted.",
                error_code="local_request_budget",
                request_count=0,
            )
        response = None
        request_count = 0
        for attempt in range(min(2, request_limit)):
            self._pace()
            request_count += 1
            try:
                response = (
                    get_google_trends_rss(region, timeout=float(self.settings["timeout_seconds"]))
                    if provider_id == "google_trends_rss"
                    else get_youtube_blog_rss(timeout=float(self.settings["timeout_seconds"]))
                )
                break
            except ResearchProviderError as exc:
                retryable_server_error = exc.status in {500, 502, 503, 504}
                retry_after = exc.retry_after_seconds or 1
                if (
                    attempt == 0
                    and retryable_server_error
                    and request_count < request_limit
                    and retry_after <= int(self.settings["max_retry_wait_seconds"])
                ):
                    time.sleep(max(1, retry_after))
                    continue
                exc.request_count = request_count
                raise
        if response is None:
            raise ResearchProviderError(
                "Research source request failed after bounded retry.",
                error_code="provider_request_failed",
                request_count=request_count,
            )
        retrieved = utc_now()
        items = (
            normalize_google_trends(response.body, region=region, retrieved_at=retrieved)
            if provider_id == "google_trends_rss"
            else normalize_youtube_blog(response.body, retrieved_at=retrieved)
        )
        expires = add_seconds(retrieved, ttl)
        self.store.cache_put(
            provider_id,
            cache_key,
            items,
            fetched_at=retrieved,
            expires_at=expires,
            etag=response.headers.get("etag"),
            last_modified=response.headers.get("last-modified"),
        )
        return items, request_count, False

    def _save_items(
        self,
        run_id: str,
        items: tuple[SourceItem, ...],
        retrieved_at: str,
        *,
        youtube_ttl: bool = False,
        meta_ttl: bool = False,
    ) -> tuple[int, int]:
        saved = 0
        duplicates = 0
        for item in items:
            item_expires = add_days(retrieved_at, 30) if youtube_ttl or meta_ttl else None
            _, duplicate = self.store.save_evidence(
                run_id,
                item,
                retrieved_at=retrieved_at,
                expires_at=item_expires,
            )
            saved += int(not duplicate)
            duplicates += int(duplicate)
        return saved, duplicates

    def _record_provider_error(
        self,
        run_id: str,
        summary: ResearchRunSummary,
        provider: str,
        error: ResearchProviderError,
    ) -> None:
        summary.errors.append(
            {"provider": provider, "code": error.error_code, "message": str(error)}
        )
        self.store.record_error(run_id, provider, "failed", error.error_code, str(error))

    def _pace(self) -> None:
        interval = float(self.settings["minimum_request_interval_seconds"])
        elapsed = time.monotonic() - self._last_request
        if self._last_request and elapsed < interval:
            time.sleep(interval - elapsed)
        self._last_request = time.monotonic()

    def _youtube_api_policy_ready(self) -> bool:
        # Public policy pages and local expiry alone cannot override a provider
        # prohibition on derived classifications for this use case.
        return bool(
            YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED
            and all(
                _is_https_url(self.settings.get(name))
                for name in ("youtube_api_privacy_policy_url", "youtube_api_terms_url")
            )
        )


def _load_settings(root: Path) -> dict[str, Any]:
    path = root / "config" / "research.yaml"
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ValueError("Research configuration could not be read.") from exc
    if not isinstance(value, dict):
        raise ValueError("Research configuration must be a YAML mapping.")
    # Keep Phase 13 and synthetic test configurations compatible while applying
    # conservative Phase 14 limits whenever the new optional keys are omitted.
    value.setdefault("tavily_daily_credit_cap", 10)
    value.setdefault("tavily_monthly_credit_cap", 300)
    value.setdefault("tavily_max_queries_per_run", 10)
    value.setdefault("tavily_max_results_per_query", 5)
    value.setdefault("tavily_cache_seconds", 86_400)
    value.setdefault("tavily_result_ttl_days", 30)
    for name in (
        "timeout_seconds",
        "max_queries_per_run",
        "max_requests_per_run",
        "max_results_per_query",
        "tavily_daily_credit_cap",
        "tavily_monthly_credit_cap",
        "tavily_max_queries_per_run",
        "tavily_max_results_per_query",
        "tavily_cache_seconds",
        "tavily_result_ttl_days",
    ):
        if (
            isinstance(value.get(name), bool)
            or not isinstance(value.get(name), int | float)
            or value[name] <= 0
        ):
            raise ValueError(f"Research configuration {name} must be positive.")
    caches = value.get("cache_seconds")
    if not isinstance(caches, dict) or any(
        name not in caches or not isinstance(caches[name], int) or caches[name] < 60
        for name in ("google_trends_rss", "youtube_blog_rss")
    ):
        raise ValueError("Research cache durations must be at least 60 seconds.")
    if not 0 <= int(value.get("max_retry_wait_seconds", -1)) <= 60:
        raise ValueError("Research retry wait cap must be from 0 to 60 seconds.")
    for name in ("minimum_request_interval_seconds",):
        if (
            isinstance(value.get(name), bool)
            or not isinstance(value.get(name), int | float)
            or value[name] < 0
        ):
            raise ValueError(f"Research configuration {name} must be non-negative.")
    if int(value["max_requests_per_run"]) > 100:
        raise ValueError("Research request budget exceeds the configured safety ceiling.")
    meta_requests = value.get("meta_max_requests_per_run", 12)
    if (
        isinstance(meta_requests, bool)
        or not isinstance(meta_requests, int)
        or not 1 <= meta_requests <= 12
    ):
        raise ValueError("Meta request budget must be from 1 to 12 per run.")
    if (
        value["tavily_daily_credit_cap"] > 10
        or value["tavily_monthly_credit_cap"] > 300
        or value["tavily_max_queries_per_run"] > value["tavily_daily_credit_cap"]
        or value["tavily_max_queries_per_run"] > 10
        or value["tavily_max_results_per_query"] > 5
        or value["tavily_result_ttl_days"] > 30
        or value["tavily_cache_seconds"] < 60
    ):
        raise ValueError("Tavily configuration exceeds the free-tier local safety budget.")
    return value


def _in_window(item: SourceItem, window: str, now: str) -> bool:
    if window == "historical":
        return True
    timestamp = item.published_at or item.observed_at
    if not timestamp:
        return True
    try:
        moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        current = datetime.fromisoformat(now.replace("Z", "+00:00"))
    except ValueError:
        return True
    days = {"24h": 1, "7d": 7, "30d": 30}.get(window, 7)
    # A future source date is preserved as evidence but excluded from the requested window.
    return current - timedelta(days=days) <= moment <= current + timedelta(minutes=5)


def _is_https_url(value: Any) -> bool:
    if not isinstance(value, str) or not value.startswith("https://"):
        return False
    from urllib.parse import urlsplit

    parsed = urlsplit(value)
    return bool(
        parsed.hostname and "." in parsed.hostname and not parsed.username and not parsed.password
    )


def _youtube_skip_reason(configured: bool, settings: dict[str, Any]) -> str:
    if not YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED:
        return "skipped_use_not_permitted_for_creative_research"
    if not configured:
        return "skipped_unconfigured"
    if not all(
        _is_https_url(settings.get(name))
        for name in ("youtube_api_privacy_policy_url", "youtube_api_terms_url")
    ):
        return "skipped_public_policy_urls_missing"
    return "skipped_expiry_cleanup_not_enforced"
