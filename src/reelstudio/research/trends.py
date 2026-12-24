"""Bounded Tavily search, evidence-aware trend analysis and local memory."""

from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import urllib.error
import urllib.request
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from reelstudio.creativity.integrity import classify_latin_language, detect_script
from reelstudio.media.background_providers import load_local_api_key
from reelstudio.research.models import (
    ResearchEvidence,
    SourceItem,
    utc_now,
)
from reelstudio.research.providers import ResearchProviderError
from reelstudio.research.store import ResearchStore

TAVILY_SEARCH_URL = "https://api.tavily.com/search"
TAVILY_API_PERMITTED = True
_WORD = re.compile(r"[^\w\u0900-\u097f]+", re.UNICODE)
_CREATIVE_TREND_CATEGORIES = {
    "friendship",
    "humor",
    "love",
    "heartbreak",
    "nostalgia",
    "motivation",
    "life",
    "pov",
    "aesthetic_text_overlay",
    "creator_formats",
}
_HINGLISH_MARKERS = {
    "aaj",
    "achha",
    "apna",
    "bas",
    "hai",
    "hain",
    "hum",
    "kaise",
    "karta",
    "karti",
    "karna",
    "kya",
    "liye",
    "mujhe",
    "nahi",
    "par",
    "raha",
    "rahi",
    "tum",
    "yaar",
}
_ENGLISH_MARKERS = {
    "about",
    "after",
    "and",
    "are",
    "because",
    "for",
    "from",
    "have",
    "is",
    "life",
    "of",
    "the",
    "to",
    "with",
}
_CATEGORY_TERMS: dict[str, tuple[str, ...]] = {
    "friendship": (
        "friendship",
        "friends",
        "friend group",
        "best friends",
        "dost",
        "\u0926\u094b\u0938\u094d\u0924\u0940",
    ),
    "humor": (
        "humor",
        "humour",
        "comedy",
        "funny",
        "relatable humor",
        "\u0939\u093e\u0938\u094d\u092f",
    ),
    "love": (
        "relationship",
        "romance",
        "romantic",
        "love story",
        "pyaar",
        "\u092a\u094d\u092f\u093e\u0930",
    ),
    "heartbreak": (
        "heartbreak",
        "breakup",
        "separation",
        "\u0926\u0930\u094d\u0926",
        "\u091c\u0941\u0926\u093e\u0908",
    ),
    "nostalgia": (
        "nostalgia",
        "memories",
        "childhood",
        "purane din",
        "\u092f\u093e\u0926\u0947\u0902",
        "\u092c\u091a\u092a\u0928",
    ),
    "motivation": (
        "motivation",
        "inspiration",
        "mehnat",
        "\u0939\u094c\u0938\u0932\u093e",
        "\u092e\u0947\u0939\u0928\u0924",
    ),
    "life": (
        "life lesson",
        "life reflection",
        "zindagi",
        "\u091c\u093c\u093f\u0902\u0926\u0917\u0940",
    ),
    "pov": ("pov", "point of view", "perspective"),
    "aesthetic_text_overlay": ("text overlay", "text-on-screen", "minimal reel", "typography reel"),
    "creator_formats": ("reel format", "short-form format", "creator format", "instagram creator"),
}


@dataclass(frozen=True)
class QueryIntent:
    category: str
    language: str
    region: str
    text: str
    purpose: str = "niche_example"
    include_domains: tuple[str, ...] = ()
    time_range: str | None = None


@dataclass(frozen=True)
class TrendSignal:
    signal_id: str
    provider: str
    category: str
    language: str
    state: str
    freshness: str
    evidence_ids: tuple[str, ...]
    unique_sources: int
    first_observed_at: str
    last_observed_at: str
    explanation: str
    limitation: str


@dataclass(frozen=True)
class CreativeRecommendation:
    recommendation_id: str
    category: str
    language: str
    writing_structure: str
    concept_direction: str
    visual_direction: str
    evidence_state: str
    evidence_ids: tuple[str, ...]
    rationale: str
    limitation: str
    reference_support_count: int = 0
    narrative_direction: str = ""
    reading_experience: str = ""
    knowledge_guidance: str = ""
    visual_reference_support: int = 0
    topic_reference_support: int = 0
    language_reference_support: int = 0
    reference_support_ids: tuple[str, ...] = ()
    script: str = "Latin"
    presentation: str = ""


def detect_evidence_language(text: str) -> str:
    """Conservative script/lexical hint; never treats Latin script as English by itself."""
    devanagari = sum("\u0900" <= char <= "\u097f" for char in text)
    if devanagari >= 5 and detect_script(text) == "devanagari":
        return "Hindi"
    return classify_latin_language(text) or "unknown"


def build_query_intents() -> tuple[QueryIntent, ...]:
    """Create purpose-separated, language-specific public intents without private context."""
    return (
        QueryIntent(
            "creator_discovery",
            "English",
            "IN",
            "India Instagram creator relatable friendship college POV Reels creator profile",
            "creator_profile",
            ("instagram.com",),
        ),
        QueryIntent(
            "shayari",
            "Hindi",
            "IN",
            "हिंदी शायरी रिश्ते दोस्ती हास्य इंस्टाग्राम रील्स रचनाकार",
            "creator_profile",
            ("instagram.com",),
        ),
        QueryIntent(
            "friendship",
            "Hinglish",
            "IN",
            "Hinglish college friendship POV relatable Instagram reel creators India",
            "creator_profile",
            ("instagram.com",),
        ),
        QueryIntent(
            "friendship",
            "English",
            "IN",
            "India college friendship changing after graduation short video personal essay",
            "independent_pattern",
            (),
            "year",
        ),
        QueryIntent(
            "shayari",
            "Hindi",
            "IN",
            "हिंदी रिश्तों दोस्ती की छोटी बातचीत और शायरी भारतीय युवाओं के अनुभव",
            "cultural_conversation",
            (),
            "year",
        ),
        QueryIntent(
            "friendship",
            "Hinglish",
            "IN",
            "college ke dost graduation ke baad milna Hinglish experiences India",
            "cultural_conversation",
            (),
            "year",
        ),
        QueryIntent(
            "humor",
            "Hindi",
            "IN",
            "हिंदी कॉलेज जीवन दोस्तों की रोज़मर्रा की मज़ेदार बातचीत अनुभव",
            "niche_example",
            (),
            "year",
        ),
        QueryIntent(
            "aesthetic_text_overlay",
            "English",
            "IN",
            "minimal text overlay short film natural light negative space typography reels",
            "aesthetic_presentation",
            (),
            "year",
        ),
    )


def prioritize_query_intents(
    intents: tuple[QueryIntent, ...], feedback: list[dict[str, object]]
) -> tuple[QueryIntent, ...]:
    """Prefer untested purposes and reduce repeated low-yield query families."""
    history = {
        (str(row.get("purpose")), str(row.get("category")), str(row.get("language"))): row
        for row in feedback
        if row.get("classifier_version") == "v2"
    }

    def rank(item: QueryIntent) -> tuple[int, float, int]:
        row = history.get((item.purpose, item.category, item.language))
        if row is None:
            return (0, 0.0, 0)
        attempts = max(1, int(row.get("attempts", 1)))
        results = int(row.get("result_count", 0))
        candidates = int(row.get("heuristic_candidate_count", 0))
        ratio = candidates / results if results else 0.0
        # A single low-yield sample is a mild penalty; repeated low-yield samples
        # move behind untested intents without permanently excluding the family.
        penalty = min(attempts, 3) if ratio < 0.2 else 0
        return (penalty, -ratio, -len(item.include_domains))

    return tuple(sorted(intents, key=rank))


class TavilyProvider:
    """Small Search-only adapter. Generated answers and page extraction stay disabled."""

    def __init__(self, root: Path, *, timeout_seconds: float = 15) -> None:
        self.root = root
        self.timeout_seconds = timeout_seconds

    def configured(self) -> bool:
        return bool(load_local_api_key(self.root, "TAVILY_API_KEY"))

    def search(self, intent: QueryIntent, *, max_results: int = 5) -> tuple[SourceItem, ...]:
        key = load_local_api_key(self.root, "TAVILY_API_KEY")
        if not key:
            raise ResearchProviderError(
                "Tavily is not configured. Add TAVILY_API_KEY to the ignored local "
                ".env.local file.",
                error_code="credentials_missing",
                request_count=0,
            )
        if not 1 <= max_results <= 5 or len(intent.text) > 220:
            raise ValueError("Tavily request exceeds the configured query or result limit.")
        payload = json.dumps(
            {
                "api_key": key,
                "query": intent.text,
                "search_depth": "basic",
                "topic": "general",
                "max_results": max_results,
                "include_answer": False,
                "include_raw_content": False,
                "include_images": False,
                "country": "india",
                "include_domains": list(intent.include_domains),
                "include_published_date": True,
                "time_range": intent.time_range,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            TAVILY_SEARCH_URL,
            data=payload,
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                response_body = response.read(1_000_001)
                status = response.status
                headers = dict(response.headers.items())
        except urllib.error.HTTPError as exc:
            retry_after = _retry_after_seconds(exc.headers.get("Retry-After"))
            code = {
                401: "authentication_failed",
                403: "permission_denied",
                429: "rate_limited",
                503: "provider_temporarily_unavailable",
            }.get(exc.code, "http_error")
            raise ResearchProviderError(
                "Tavily search request failed.",
                error_code=code,
                status=exc.code,
                retry_after_seconds=retry_after,
                provider_detail=f"HTTP {exc.code}",
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = exc.reason if isinstance(exc, urllib.error.URLError) else exc
            blocked_before_http = (
                isinstance(reason, PermissionError) and getattr(reason, "winerror", None) == 10013
            )
            raise ResearchProviderError(
                "Tavily search connection failed.",
                error_code=(
                    "network_blocked_before_request"
                    if blocked_before_http
                    else "network_unavailable"
                ),
                provider_detail=(
                    "Windows socket permission denied (WinError 10013); HTTP was not sent."
                    if blocked_before_http
                    else type(reason).__name__
                ),
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ResearchProviderError(
                "Tavily returned an invalid response.",
                error_code="invalid_response",
            ) from exc
        if len(response_body) > 1_000_000:
            raise ResearchProviderError(
                "Tavily response exceeded the local size limit.",
                error_code="response_too_large",
            )
        try:
            data = json.loads(response_body)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ResearchProviderError(
                "Tavily returned an invalid response.", error_code="invalid_response"
            ) from exc
        if status != 200 or not isinstance(data, dict):
            raise ResearchProviderError(
                "Tavily returned an unexpected response.",
                error_code="invalid_response",
                status=status,
            )
        results = data.get("results", [])
        if not isinstance(results, list):
            raise ResearchProviderError(
                "Tavily result list is invalid.", error_code="invalid_response"
            )
        retrieved = utc_now()
        items: list[SourceItem] = []
        for raw in results[:max_results]:
            if not isinstance(raw, dict):
                continue
            url = raw.get("url")
            title = _clean_text(raw.get("title"), 240)
            snippet = _clean_text(raw.get("content"), 400)
            if not isinstance(url, str) or not url.startswith("https://") or not title:
                continue
            digest = hashlib.sha256(url.encode("utf-8")).hexdigest()
            text = f"{title} {snippet or ''}"
            language = detect_evidence_language(text)
            category_matches = _matching_categories(
                text,
                intent.category,
                purpose=intent.purpose,
                source_url=url,
            )
            relevance = "possible" if category_matches else "query_match_only"
            items.append(
                SourceItem(
                    provider="tavily_search",
                    source_type="cultural_editorial",
                    source_url=url,
                    source_item_id=digest,
                    title=title,
                    summary=snippet,
                    published_at=_published_date(raw.get("published_date")),
                    observed_at=retrieved,
                    region=intent.region,
                    language=language,
                    script=detect_script(text).title(),
                    presentation=("Roman Hindi" if language == "Hindi" else language),
                    topic=intent.category,
                    content_format=intent.purpose,
                    themes=category_matches,
                    categories=category_matches,
                    evidence_kind="public_web_search_metadata",
                    observations=(
                        "Search result is an editorial lead, not verified Instagram evidence.",
                    ),
                    relevance=relevance,  # type: ignore[arg-type]
                    relevance_basis=(
                        "Title/snippet contains a category-specific signal; manual source "
                        "review remains needed."
                        if category_matches
                        else "Search ranking alone does not establish creative relevance."
                    ),
                    limitations=(
                        "Tavily ranking is not social popularity or Instagram engagement.",
                        "Publisher owns source content; no right to reuse is implied.",
                        "Publication date may be missing or provider-supplied.",
                    ),
                    query_text=intent.text,
                )
            )
        credits = (
            data.get("usage", {}).get("credits") if isinstance(data.get("usage"), dict) else None
        )
        if credits is None:
            credits = 1
        if not isinstance(credits, int) or credits < 1:
            credits = 1
        self.last_credits = credits
        self.last_headers = {key.casefold(): value for key, value in headers.items()}
        return tuple(items)


def reserve_tavily_credit(
    store: ResearchStore,
    *,
    daily_cap: int,
    monthly_cap: int,
    now: datetime | None = None,
) -> str:
    """Persist a conservative one-credit reservation before a network request."""
    current = (now or datetime.now(UTC)).astimezone(UTC)
    request_id = str(uuid4())
    with store.connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "CREATE TABLE IF NOT EXISTS tavily_credit_ledger ("
            "request_id TEXT PRIMARY KEY, reserved_at TEXT NOT NULL, credits INTEGER NOT NULL, "
            "outcome TEXT NOT NULL, actual_credits INTEGER)"
        )
        day_used = db.execute(
            "SELECT COALESCE(SUM(credits),0) FROM tavily_credit_ledger "
            "WHERE substr(reserved_at,1,10)=?",
            (current.date().isoformat(),),
        ).fetchone()[0]
        month_used = db.execute(
            "SELECT COALESCE(SUM(credits),0) FROM tavily_credit_ledger "
            "WHERE substr(reserved_at,1,7)=?",
            (current.strftime("%Y-%m"),),
        ).fetchone()[0]
        if day_used >= daily_cap or month_used >= monthly_cap:
            raise ResearchProviderError(
                "Local Tavily credit budget is exhausted; no provider request was made.",
                error_code="local_credit_budget",
                request_count=0,
            )
        db.execute(
            "INSERT INTO tavily_credit_ledger VALUES(?,?,?,?,?)",
            (request_id, current.isoformat(), 1, "reserved", None),
        )
    return request_id


def settle_tavily_credit(
    store: ResearchStore, request_id: str, *, outcome: str, credits: int | None
) -> None:
    if outcome == "blocked_before_request" and credits == 0:
        charged_credits = 0
    elif credits is None:
        charged_credits = None
    else:
        charged_credits = max(1, credits)
    with store.connect() as db:
        db.execute(
            "UPDATE tavily_credit_ledger SET outcome=?,actual_credits=?,"
            "credits=CASE WHEN ? IS NULL THEN credits ELSE ? END WHERE request_id=?",
            (outcome, charged_credits, charged_credits, charged_credits, request_id),
        )


def tavily_usage(store: ResearchStore, *, now: datetime | None = None) -> dict[str, int]:
    current = (now or datetime.now(UTC)).astimezone(UTC)
    with store.connect() as db:
        exists = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='tavily_credit_ledger'"
        ).fetchone()
        if not exists:
            return {"today_reserved": 0, "month_reserved": 0, "successful": 0, "failed": 0}
        day = db.execute(
            "SELECT COALESCE(SUM(credits),0) FROM tavily_credit_ledger "
            "WHERE substr(reserved_at,1,10)=?",
            (current.date().isoformat(),),
        ).fetchone()[0]
        month = db.execute(
            "SELECT COALESCE(SUM(credits),0) FROM tavily_credit_ledger "
            "WHERE substr(reserved_at,1,7)=?",
            (current.strftime("%Y-%m"),),
        ).fetchone()[0]
        outcomes = db.execute(
            "SELECT outcome,COUNT(*) AS n FROM tavily_credit_ledger "
            "WHERE substr(reserved_at,1,7)=? GROUP BY outcome",
            (current.strftime("%Y-%m"),),
        ).fetchall()
    return {
        "today_reserved": int(day),
        "month_reserved": int(month),
        "successful": sum(row["n"] for row in outcomes if row["outcome"] == "success"),
        "failed": sum(row["n"] for row in outcomes if row["outcome"] != "success"),
    }


def classify_trend_signals(
    evidence: list[ResearchEvidence], *, now: datetime | None = None
) -> list[TrendSignal]:
    """Analyze eligible public/editorial sources without Meta-derived inputs."""
    current = now or datetime.now(UTC)
    groups: dict[tuple[str, str, str], list[ResearchEvidence]] = defaultdict(list)
    allowed = {"tavily_search", "google_trends_rss", "youtube_blog_rss"}
    for raw_item in evidence:
        item = reclassify_tavily_evidence(raw_item)
        if item.provider not in allowed or item.relevance not in {"possible", "relevant"}:
            continue
        age = _evidence_age(item, current)
        if age is None or age < -0.01 or age > 30:
            continue
        categories = item.categories or item.themes or ((item.topic or "general"),)
        categories = tuple(
            category for category in categories if category.casefold() in _CREATIVE_TREND_CATEGORIES
        )
        if not categories:
            continue
        language = item.language or "unknown"
        for category in categories[:3]:
            groups[(item.provider, category.casefold(), language)].append(item)
    signals: list[TrendSignal] = []
    for (provider, category, language), items in sorted(groups.items()):
        distinct = {item.evidence_id: item for item in items}
        current_items = list(distinct.values())
        domains = {_source_domain(item.source_url) for item in current_items}
        first = min(item.retrieved_at for item in current_items)
        last = max(item.retrieved_at for item in current_items)
        fresh = [
            item
            for item in current_items
            if (_evidence_age(item, current) is not None)
            and 0 <= (_evidence_age(item, current) or 999) <= 14
        ]
        fresh_domains = {_source_domain(item.source_url) for item in fresh}
        if len(fresh) >= 3 and len(fresh_domains) >= 2 and provider == "tavily_search":
            state = "emerging_candidate"
            reason = (
                "Several recent, distinct public sources mention this category; this is "
                "web discussion, not an Instagram trend claim."
            )
        elif provider == "google_trends_rss":
            state = "search_interest_signal"
            reason = (
                "A Google Trends RSS item is a search-interest observation, not Instagram "
                "popularity or creator performance."
            )
        elif current_items:
            state = "web_based_inspiration"
            reason = (
                "One or a small number of public sources offer an editorial lead; independent "
                "corroboration is insufficient."
            )
        else:
            state = "insufficient_evidence"
            reason = "No eligible, recent, relevant evidence supports a signal."
        identity = f"{provider}\0{category}\0{language}"
        ages = [_evidence_age(item, current) for item in current_items]
        valid_ages = [age for age in ages if age is not None and age >= 0]
        youngest = min(valid_ages) if valid_ages else 999
        freshness = (
            "very_recent_7d"
            if youngest <= 7
            else "recent_14d"
            if youngest <= 14
            else "supplementary_30d"
        )
        signals.append(
            TrendSignal(
                signal_id=hashlib.sha256(identity.encode()).hexdigest()[:16],
                provider=provider,
                category=category,
                language=language,
                state=state,
                freshness=freshness,
                evidence_ids=tuple(sorted(distinct)),
                unique_sources=len(domains),
                first_observed_at=first,
                last_observed_at=last,
                explanation=reason,
                limitation=(
                    "The monitored sample is neither platform-wide nor evidence of causal "
                    "engagement."
                ),
            )
        )
    return signals


def reclassify_tavily_evidence(item: ResearchEvidence) -> ResearchEvidence:
    """Apply the current conservative local filter to stored Tavily title/snippet evidence."""
    if item.provider != "tavily_search":
        return item
    categories = _matching_categories(
        f"{item.title} {item.summary or ''}",
        item.topic or "",
        purpose=item.content_format,
        source_url=item.source_url,
    )
    relevant = bool(categories)
    return replace(
        item,
        categories=categories,
        themes=categories,
        relevance="possible" if relevant else "query_match_only",
        relevance_basis=(
            "Specific non-promotional title/snippet terms survived local contextual filters; "
            "manual source review is still needed."
            if relevant
            else "Search rank or broad query similarity does not establish creative relevance."
        ),
    )


def reclassify_tavily_item(item: SourceItem) -> SourceItem:
    """Classify a current or cached Tavily item before it is persisted again."""
    categories = _matching_categories(
        f"{item.title} {item.summary or ''}",
        item.topic or "",
        purpose=item.content_format,
        source_url=item.source_url,
    )
    relevant = bool(categories)
    return replace(
        item,
        categories=categories,
        themes=categories,
        relevance="possible" if relevant else "query_match_only",
        relevance_basis=(
            "Specific non-promotional title/snippet terms survived local contextual filters; "
            "manual source review is still needed."
            if relevant
            else "Search rank or broad query similarity does not establish creative relevance."
        ),
    )


class TrendMemory:
    """Persist only non-Meta signal indexes; evidence foreign keys invalidate memory on deletion."""

    def __init__(self, store: ResearchStore) -> None:
        self.store = store
        with store.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS trend_memory (
                    signal_id TEXT PRIMARY KEY, provider TEXT NOT NULL, category TEXT NOT NULL,
                    language TEXT NOT NULL, state TEXT NOT NULL, first_observed_at TEXT NOT NULL,
                    last_observed_at TEXT NOT NULL, explanation TEXT NOT NULL,
                    limitation TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS trend_memory_evidence (
                    signal_id TEXT NOT NULL REFERENCES trend_memory(signal_id) ON DELETE CASCADE,
                    evidence_id TEXT NOT NULL REFERENCES research_evidence(evidence_id)
                        ON DELETE CASCADE,
                    source_domain TEXT NOT NULL,
                    PRIMARY KEY(signal_id,evidence_id)
                );
                CREATE TRIGGER IF NOT EXISTS remove_empty_trend_memory
                AFTER DELETE ON trend_memory_evidence
                BEGIN
                    DELETE FROM trend_memory WHERE signal_id=OLD.signal_id
                    AND NOT EXISTS (
                        SELECT 1 FROM trend_memory_evidence WHERE signal_id=OLD.signal_id
                    );
                END;
                """
            )

    def update(self, signals: list[TrendSignal], evidence: list[ResearchEvidence]) -> None:
        by_id = {item.evidence_id: item for item in evidence}
        with self.store.connect() as db:
            for signal in signals:
                support = tuple(signal.evidence_ids)
                first_observed = signal.first_observed_at
                last_observed = signal.last_observed_at
                if support:
                    placeholders = ",".join("?" for _ in support)
                    seen = db.execute(
                        "SELECT MIN(first_seen_at),MAX(last_seen_at) FROM research_evidence "
                        f"WHERE evidence_id IN ({placeholders})",
                        support,
                    ).fetchone()
                    if seen and seen[0] and seen[1]:
                        first_observed, last_observed = seen[0], seen[1]
                db.execute(
                    "INSERT INTO trend_memory VALUES(?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(signal_id) DO UPDATE SET state=excluded.state,"
                    "last_observed_at=excluded.last_observed_at,explanation=excluded.explanation,"
                    "limitation=excluded.limitation,updated_at=excluded.updated_at",
                    (
                        signal.signal_id,
                        signal.provider,
                        signal.category,
                        signal.language,
                        signal.state,
                        first_observed,
                        last_observed,
                        signal.explanation,
                        signal.limitation,
                        utc_now(),
                    ),
                )
                for evidence_id in signal.evidence_ids:
                    item = by_id.get(evidence_id)
                    if item is not None:
                        db.execute(
                            "INSERT OR IGNORE INTO trend_memory_evidence VALUES(?,?,?)",
                            (signal.signal_id, evidence_id, _source_domain(item.source_url)),
                        )
                keep_ids = tuple(signal.evidence_ids)
                if keep_ids:
                    placeholders = ",".join("?" for _ in keep_ids)
                    db.execute(
                        "DELETE FROM trend_memory_evidence WHERE signal_id=? "
                        f"AND evidence_id NOT IN ({placeholders})",
                        (signal.signal_id, *keep_ids),
                    )
                else:
                    db.execute(
                        "DELETE FROM trend_memory_evidence WHERE signal_id=?", (signal.signal_id,)
                    )

    def list(self) -> list[dict[str, object]]:
        with self.store.connect() as db:
            rows = db.execute(
                "SELECT m.*,COUNT(e.evidence_id) AS evidence_count,"
                "COUNT(DISTINCT e.source_domain) AS source_count "
                "FROM trend_memory m LEFT JOIN trend_memory_evidence e USING(signal_id) "
                "GROUP BY m.signal_id ORDER BY m.last_observed_at DESC,m.signal_id"
            ).fetchall()
        return [dict(row) for row in rows]


def build_recommendations(
    signals: list[TrendSignal], *, limit: int = 15
) -> list[CreativeRecommendation]:
    recommendations: list[CreativeRecommendation] = []
    for signal in signals:
        if signal.category.casefold() not in _CREATIVE_TREND_CATEGORIES:
            continue
        if signal.state not in {
            "web_based_inspiration",
            "emerging_candidate",
            "search_interest_signal",
        }:
            continue
        language = signal.language if signal.language != "unknown" else "language not established"
        structure = _structure_for(signal.category)
        concept = _concept_for(signal.category)
        visual = _visual_direction(signal.category)
        recommendations.append(
            CreativeRecommendation(
                recommendation_id=f"brief-{signal.signal_id}",
                category=signal.category,
                language=language,
                writing_structure=structure,
                concept_direction=concept,
                visual_direction=visual,
                evidence_state=signal.state,
                evidence_ids=signal.evidence_ids,
                rationale=signal.explanation,
                limitation=(
                    signal.limitation
                    + " Visual direction is an original recommendation informed only by "
                    "local historical Knowledge Base profiles, not a newly observed web "
                    "visual trend."
                ),
            )
        )
    return recommendations[: max(0, min(limit, 15))]


def build_evergreen_recommendations(
    project_root: Path, *, limit: int = 15
) -> list[CreativeRecommendation]:
    """Build distinct local-only briefs, calibrated by aggregate KB support, never source prose."""
    from reelstudio.knowledge.base import list_profiles, query_reference_term_support

    try:
        profiles = list_profiles(project_root, limit=100)
    except (OSError, ValueError, sqlite3.Error):
        profiles = []
    trait_support: dict[tuple[str, str, str], int] = defaultdict(int)
    for profile in profiles:
        traits = profile.get("signature", []) + profile.get("shared_features", [])
        support = profile.get("support_count", 0)
        if not isinstance(support, int) or support < 1:
            support = 0
        for item in traits:
            if isinstance(item, dict) and all(
                isinstance(item.get(key), str) for key in ("dimension", "attribute", "value")
            ):
                trait_support[(item["dimension"], item["attribute"], item["value"].casefold())] += (
                    support
                )

    # Editorial directions are original local concepts. They are not asserted to be
    # web-observed trends; aggregate KB traits inform only historical presentation fit.
    briefs = (
        (
            "friendship",
            "English",
            "Every old group photo has one person who remembers exactly how chaotic that day was.",
            "one specific memory with a compact turn",
            "fond and lightly amused",
            "Use the contrast between a neat photo and the story behind it; "
            "do not explain the whole event.",
            "friends looking through prints in warm window light",
            "medium serif, slightly asymmetric with clear space",
            "A visual cue carries the context; the line stays quick.",
        ),
        (
            "friendship",
            "Hindi",
            "Dosti mein kabhi kabhi sabse achhi baat wahi purana bekaar sa mazaak hota hai.",
            "short observation with a conversational cadence",
            "warm and playful",
            "Anchor the feeling in shared humour that makes no sense outside the group.",
            "candid friends laughing while walking, uncluttered wall or sky",
            "medium Latin-script sans, natural left alignment",
            "Immediate and familiar without turning sentimental.",
        ),
        (
            "friendship",
            "Hinglish",
            "Ek dost har nayi photo mein wahi purana pose karta hai, aur group "
            "phir bhi usi par hasta hai.",
            "single scene and affectionate payoff",
            "easygoing",
            "Let a repeated harmless habit reveal closeness; avoid a punchline explanation.",
            "friends taking a casual photo outdoors, authentic movement",
            "medium clean sans, lower-left negative space",
            "Specific enough to picture, short enough to catch in motion.",
        ),
        (
            "love",
            "English",
            "You start saving the last bite because someone else likes it more than you do.",
            "small action as emotional evidence",
            "tender and unshowy",
            "Show care through a shared habit rather than a declaration or idealized relationship.",
            "simple dinner table in natural warm light",
            "small-to-medium serif with comfortable line spacing",
            "A concrete moment that invites a quiet smile.",
        ),
        (
            "love",
            "Hindi",
            "Kisi ke saath chup baithna bhi aasan lage, to shayad apnapan wahin se shuru hota hai.",
            "one calm realization",
            "gentle and intimate",
            "Focus on ease and silence without turning it into a universal rule.",
            "two people in a peaceful public place, framed with negative space",
            "small readable serif, off-centre placement",
            "Soft, brief, and legible without extra decoration.",
        ),
        (
            "heartbreak",
            "Hinglish",
            "Uski gali se guzarte hue, but phone par nazar ab bhi rehti hai.",
            "one changed habit as emotional subtext",
            "restrained and reflective",
            "Use avoidance as the signal; leave the reason implied instead of "
            "narrating the breakup.",
            "quiet city lane after rain, reflections and open pavement",
            "medium light serif, left aligned, subtle shadow only",
            "A compact image that carries the emotion without spelling it out.",
        ),
        (
            "nostalgia",
            "Hindi",
            "School ki aakhri ghanti ke baad ka raasta tab chhota lagta tha, "
            "ab yaad mein lamba hai.",
            "past scene followed by a present reflection",
            "wistful, specific",
            "Use the walk home as a single remembered scene, not a broad childhood claim.",
            "old school-side street in late afternoon without readable signage",
            "medium Latin-script serif, balanced centre-left",
            "One clear picture, then a quiet emotional landing.",
        ),
        (
            "nostalgia",
            "English",
            "A street you barely noticed as a child can become the place you miss "
            "most as an adult.",
            "single thought with a reflective turn",
            "wistful, observant",
            "Let an ordinary place hold the memory; avoid claiming a universal childhood.",
            "real neighbourhood lane in late afternoon, natural colour",
            "small serif with generous breathing room",
            "Slow enough to read, concise enough to feel personal.",
        ),
        (
            "humor",
            "Hinglish",
            "Movie choose karte karte interval aa gaya, par group abhi trailer hi "
            "compare kar raha hai.",
            "setup followed by an affectionate reversal",
            "playful, self-aware",
            "Make the joke about endless group indecision, not a person’s circumstances.",
            "friends in a living room with the screen outside the text area",
            "medium bold sans for the turn, restrained first line",
            "Quick setup, clear payoff, no extra explanation.",
        ),
        (
            "humor",
            "Hindi",
            "Doston ne film chunne ke liye vote kiya; ab vote ke nateeje par behas chal rahi hai.",
            "one-line observational irony",
            "dry and affectionate",
            "Use a familiar group decision loop and keep everyone equally in on the joke.",
            "casual living room, soft practical light and open wall space",
            "medium sans, two balanced lines",
            "A small smile on first read, not a forced gag.",
        ),
        (
            "pov",
            "English",
            "POV: the person beside you knows when to change the subject without "
            "making it obvious.",
            "POV scene plus understated emotional reveal",
            "considerate and calm",
            "Show social sensitivity through timing, not through a grand act of rescue.",
            "two people on a quiet walk, ample background negative space",
            "small-to-medium serif near quiet negative space",
            "Feels specific and saveable without explaining why it matters.",
        ),
        (
            "life",
            "Hindi",
            "Har cheez ka answer turant dena zaroori nahi hota; kuch baatein "
            "sochne se saaf hoti hain.",
            "conversational realization",
            "grounded and calm",
            "Frame patience as an individual reflection, not advice for everyone.",
            "unhurried walk beside water or a familiar street",
            "medium light sans, off-centre with natural light",
            "Easy to read in two lines, reflective but not preachy.",
        ),
        (
            "motivation",
            "Hindi",
            "Dheere chalna bhi aage badhna hai, khaaskar un dino mein "
            "jab ruk jana aasan lagta hai.",
            "effort acknowledged without a victory claim",
            "steady and compassionate",
            "Acknowledge uneven energy without promising a specific outcome.",
            "quiet morning commute or study space with believable light",
            "medium Latin-script sans, clear contrast and open space",
            "Encouraging without sounding like a slogan.",
        ),
        (
            "shayari",
            "Hindi",
            "Teri hansi ka zikr aaya to shaam kuch der aur thehar gayi.",
            "two-line image with restrained poetic turn",
            "softly romantic",
            "Keep the image simple and spoken; avoid forced rhyme or ornate vocabulary.",
            "late-evening window light with a gentle city bokeh",
            "elegant readable serif, centred only if the frame allows",
            "A short lyrical pause with natural Hindi.",
        ),
        (
            "pov",
            "Hinglish",
            "POV: dost tumhari awkward story ko tumse pehle suna de, full confidence ke saath.",
            "brief scene followed by an affectionate comic reveal",
            "warm and mischievous",
            "Let a harmless shared story carry the joke; keep the friend’s intent affectionate.",
            "friends walking after class, warm natural light",
            "medium sans with restrained handwritten accent on one word",
            "Short, immediate, and legible before the clip moves on.",
        ),
    )
    output: list[CreativeRecommendation] = []
    term_support_by_brief = {
        (brief[0], brief[1]): query_reference_term_support(
            project_root, {"category": brief[0], "language": brief[1]}
        )
        for brief in briefs
    }
    profile_support_by_brief: dict[tuple[str, str], int] = defaultdict(int)
    for profile in profiles:
        traits = profile.get("signature", []) + profile.get("shared_features", [])
        categories = {
            item["value"].casefold()
            for item in traits
            if isinstance(item, dict)
            and item.get("dimension") == "content"
            and item.get("attribute") == "primary_category"
            and isinstance(item.get("value"), str)
        }
        languages = {
            item["value"].casefold()
            for item in traits
            if isinstance(item, dict)
            and item.get("dimension") == "content"
            and item.get("attribute") == "language"
            and isinstance(item.get("value"), str)
        }
        profile_support = profile.get("support_count", 0)
        if not isinstance(profile_support, int) or profile_support < 1:
            continue
        for category in categories:
            for language in languages:
                profile_support_by_brief[(category, language)] += profile_support
    ranked_briefs = sorted(
        enumerate(briefs),
        key=lambda pair: (
            -max(
                int(
                    term_support_by_brief[(pair[1][0], pair[1][1])].get(
                        "joint_reference_support", 0
                    )
                ),
                profile_support_by_brief[(pair[1][0].casefold(), pair[1][1].casefold())],
            ),
            pair[0],
        ),
    )
    for index, brief in ranked_briefs:
        (
            category,
            language,
            situation,
            structure,
            tone,
            narrative,
            background,
            typography,
            reading,
        ) = brief
        if len(output) >= max(0, min(limit, 15)):
            break
        term_support = term_support_by_brief[(category, language)]
        topic_support = int(
            term_support.get("filters", {}).get("category", {}).get("unique_reference_support", 0)
        )
        language_support = int(
            term_support.get("filters", {}).get("language", {}).get("unique_reference_support", 0)
        )
        reference_ids = tuple(str(value) for value in term_support.get("joint_reference_ids", []))
        term_joint_support = int(term_support.get("joint_reference_support", 0))
        profile_support = profile_support_by_brief[(category.casefold(), language.casefold())]
        support = max(term_joint_support, profile_support)
        style_keys: list[tuple[str, str, str]] = []
        lower_typography = typography.casefold()
        if "serif" in lower_typography and "sans" not in lower_typography:
            style_keys.append(("typography", "font_category", "serif"))
        elif "sans" in lower_typography:
            style_keys.append(("typography", "font_category", "sans serif"))
        if "handwritten" in lower_typography or "script" in lower_typography:
            style_keys.append(("typography", "font_category", "script"))
        if "centred" in lower_typography or "centered" in lower_typography:
            style_keys.append(("typography", "alignment", "centered"))
        elif "left aligned" in lower_typography or "left alignment" in lower_typography:
            style_keys.append(("typography", "alignment", "left"))
        visual_support = sum(trait_support.get(key, 0) for key in style_keys)
        matched_styles = [
            f"{key[1]} {key[2]} ({trait_support[key]} weighted support units)"
            for key in style_keys
            if trait_support.get(key, 0)
        ]
        knowledge_guidance = (
            f"Local reference retrieval found {topic_support} references with a matching "
            f"topic label, {language_support} with a matching language label, and "
            f"{term_joint_support} references matching both."
        )
        if matched_styles:
            knowledge_guidance += (
                " Broad historical visual terms include "
                + ", ".join(matched_styles)
                + "; these are collection-level support counts, not style pairings for this topic."
            )
        else:
            knowledge_guidance += " No directly retrieved visual trait supports this direction."
        if profile_support:
            knowledge_guidance += (
                f" A recurring local profile supports this exact topic/language pairing "
                f"across {profile_support} references."
            )
        output.append(
            CreativeRecommendation(
                recommendation_id=f"evergreen-direction-{index + 1:02d}",
                category=category,
                language=language,
                writing_structure=f"{structure}; tone: {tone}",
                concept_direction=situation,
                visual_direction=f"{background}. {typography}.",
                evidence_state="evergreen_inspiration",
                evidence_ids=(),
                rationale=(
                    f"Term retrieval found {support} references matching both topic and "
                    "language. This is historical context, not current popularity."
                    if term_joint_support
                    else (
                        f"A recurring local Knowledge Base profile supports this "
                        f"category/language pairing across {profile_support} references. "
                        "This is historical context, not current popularity."
                        if profile_support
                        else "No matching local category/language profile was retrieved. "
                        "This is an original editorial direction based on owner-approved "
                        "creative requirements, not a reference-derived topic finding."
                    )
                ),
                limitation=(
                    "No current trend is asserted. The concept is a proposed creative direction, "
                    "not a proven audience preference; private reference details remain local."
                ),
                reference_support_count=support,
                narrative_direction=narrative,
                reading_experience=reading,
                knowledge_guidance=knowledge_guidance,
                visual_reference_support=visual_support,
                topic_reference_support=topic_support,
                language_reference_support=language_support,
                reference_support_ids=reference_ids,
                script="Latin",
                presentation="Roman Hindi" if language == "Hindi" else language,
            )
        )
    return output


def _matching_categories(
    text: str,
    intent_category: str,
    *,
    purpose: str | None = None,
    source_url: str | None = None,
) -> tuple[str, ...]:
    normalized = _WORD.sub(" ", html.unescape(text).casefold())
    if any(
        _WORD.sub(" ", phrase) in normalized
        for phrase in (
            "sponsored post",
            "buy now",
            "shop now",
            "limited time offer",
            "discount code",
            "use my code",
            "paid partnership",
            "order today",
            "for consumer brands",
            "brand marketing",
            "seo for",
            "social media growth",
            "marketing tips",
            "increase reach",
            "ai video generator",
            "faceless channel",
            "reel ideas",
            "caption ideas",
            "what actually works",
            "trend is exploding",
            "new features",
            "translate",
            "lip sync",
            "lip sync reels",
            "viral video",
            "how to",
            "how-to",
            "tutorial",
            "copy-paste",
            "copy paste",
            "copy and paste",
            "greeting trends",
            "press release",
            "low instagram reach",
        )
    ):
        return ()
    if any(
        token in normalized
        for token in (
            "100 plus",
            "100 best",
            "top 100",
            "quotes collection",
            "shayari lyrics",
            "best shayari",
        )
    ):
        return ()
    host = (urlsplit(source_url).hostname or "").casefold() if source_url else ""
    if host in {"instagram.com", "www.instagram.com"}:
        # A post or profile found in public search is only a lead. Relevance,
        # identity and language need API qualification or source review.
        return ()
    matches = [
        category
        for category, terms in _CATEGORY_TERMS.items()
        if any(_WORD.sub(" ", term.casefold()) in normalized for term in terms)
    ]
    creative_context = any(
        term in normalized
        for term in (
            "reel",
            "instagram",
            "creator",
            "short form",
            "text overlay",
            "on screen text",
            "pov",
            "spoken word",
            "skit",
            "short video",
        )
    )
    if purpose in {"creator_profile", "aesthetic_presentation"} and not creative_context:
        return ()
    if purpose in {"creator_profile", "aesthetic_presentation"} and not matches:
        return ()
    if not creative_context:
        return ()
    if intent_category in matches:
        return (intent_category,)
    return tuple(matches[:2])


def _clean_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(html.unescape(value).split())[:limit]


def _published_date(value: object) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _source_domain(url: str) -> str:
    return (urlsplit(url).hostname or "unknown").casefold().removeprefix("www.")


def _evidence_age(item: ResearchEvidence, now: datetime) -> float | None:
    # Retrieval time is never substituted for publication time in trend freshness.
    value = item.published_at
    if not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        return None
    return (now - timestamp.astimezone(UTC)).total_seconds() / 86400


def _retry_after_seconds(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return max(1, min(60, int(value)))
    except ValueError:
        return None


def _structure_for(category: str) -> str:
    values = {
        "friendship": "short conversational reflection or compact POV",
        "humor": "setup and relatable reversal in one or two lines",
        "love": "specific emotional realization, concise and natural",
        "heartbreak": "direct emotional contrast without forced metaphor",
        "nostalgia": "present-day reflection linked to a remembered life stage",
        "motivation": "grounded effort-to-purpose statement, avoiding generic slogans",
        "pov": "first-person or POV scene with a clear human recognition",
        "aesthetic_text_overlay": "a short, readable line or two-line reflection",
    }
    return values.get(
        category, "concise reflection, dialogue or POV selected after creative review"
    )


def _concept_for(category: str) -> str:
    return (
        f"Explore an original {category.replace('_', ' ')} idea grounded in a "
        "recognisable human feeling or situation; do not reuse source wording."
    )


def _visual_direction(category: str) -> str:
    return (
        "Use locally retrieved Knowledge Base traits when available; otherwise preserve a "
        "natural background, clear negative space and typography suited to the content."
    )
