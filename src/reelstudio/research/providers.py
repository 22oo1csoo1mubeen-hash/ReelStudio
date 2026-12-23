"""Bounded RSS and YouTube Data API v3 adapters with no raw-media downloads."""

from __future__ import annotations

import email.utils
import hashlib
import html
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.media.background_providers import load_local_api_key
from reelstudio.research.models import (
    FetchResult,
    PopularityMetric,
    ResearchQuery,
    SourceItem,
    utc_now,
)
from reelstudio.research.relevance import classify_metadata

MAX_RSS_BYTES = 1_000_000
USER_AGENT = "ReelStudio/0.1 (+local research; RSS/API client)"
TRENDS_FEED = "https://trends.google.com/trending/rss"
YOUTUBE_BLOG_FEED = "https://blog.youtube/rss/"
YOUTUBE_SEARCH_API = "https://www.googleapis.com/youtube/v3/search"
YOUTUBE_VIDEOS_API = "https://www.googleapis.com/youtube/v3/videos"
YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED = False
_TRENDS_NS = "https://trends.google.com/trending/rss"


class ResearchProviderError(RuntimeError):
    """Sanitized provider failure; never includes request URLs with credentials."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str,
        status: int | None = None,
        retry_after_seconds: int | None = None,
        request_count: int = 1,
        provider_detail: str | None = None,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status = status
        self.retry_after_seconds = retry_after_seconds
        self.request_count = request_count
        self.provider_detail = provider_detail


@dataclass(frozen=True)
class HttpPayload:
    body: bytes
    status: int
    headers: dict[str, str]


def get_google_trends_rss(region: str, *, timeout: float = 15) -> HttpPayload:
    if not re.fullmatch(r"[A-Z]{2}", region):
        raise ValueError("Google Trends region must be an uppercase ISO country code.")
    return _get(f"{TRENDS_FEED}?geo={urllib.parse.quote(region)}", timeout=timeout)


def get_youtube_blog_rss(*, timeout: float = 15) -> HttpPayload:
    return _get(YOUTUBE_BLOG_FEED, timeout=timeout)


def normalize_google_trends(
    payload: bytes, *, region: str, retrieved_at: str
) -> tuple[SourceItem, ...]:
    root = _parse_feed(payload)
    items: list[SourceItem] = []
    for node in root.iter():
        if _local_name(node.tag) != "item":
            continue
        title = _child_text(node, "title")
        if not title:
            continue
        start_time = _rss_datetime(_child_text(node, "pubDate"))
        bucket = _descendant_text(node, "approx_traffic", namespace=_TRENDS_NS)
        categories, _, relevance, basis, observations = classify_metadata(
            title, "", source_type="search_interest"
        )
        item_hash = hashlib.sha256(
            f"{region.casefold()}\0{title.casefold()}\0{start_time}".encode()
        ).hexdigest()
        metrics: tuple[PopularityMetric, ...] = ()
        limitations = [
            "Google Search interest is not Instagram or YouTube engagement.",
            "approx_traffic is a provider bucket, not an exact search count.",
            "The feed does not provide an Instagram or Reels popularity metric.",
        ]
        if bucket:
            metrics = (
                PopularityMetric(
                    provider="google_trends",
                    name="approximate_search_traffic_bucket",
                    value=bucket,
                    meaning="Google Trends provider bucket; not an exact count.",
                    observed_at=retrieved_at,
                ),
            )
        items.append(
            SourceItem(
                provider="google_trends_rss",
                source_type="search_interest",
                source_url=f"https://trends.google.com/trending?geo={region}",
                source_item_id=item_hash,
                title=title,
                observed_at=start_time,
                region=region,
                topic=title,
                themes=categories,
                categories=categories,
                popularity_metrics=metrics,
                evidence_kind="trending_search_query",
                observations=observations,
                relevance=relevance,  # type: ignore[arg-type]
                relevance_basis=basis,
                limitations=tuple(limitations),
            )
        )
    return tuple(items)


def normalize_youtube_blog(payload: bytes, *, retrieved_at: str) -> tuple[SourceItem, ...]:
    root = _parse_feed(payload)
    items: list[SourceItem] = []
    for node in root.iter():
        if _local_name(node.tag) not in {"item", "entry"}:
            continue
        title = _child_text(node, "title")
        link = _item_link(node)
        if not title or not link or not _host_is(link, "blog.youtube"):
            continue
        published = _rss_datetime(_child_text(node, "published") or _child_text(node, "pubDate"))
        summary = _clip(
            _plain_text(_child_text(node, "summary") or _child_text(node, "description")), 400
        )
        categories, content_format, relevance, basis, observations = classify_metadata(
            title, summary or "", source_type="creator_editorial"
        )
        source_item_id = _child_text(node, "id") or hashlib.sha256(link.encode()).hexdigest()
        limitations = (
            "Publisher editorial reporting is not a direct platform-wide engagement sample.",
            "Only RSS title/summary were inspected; video, image and audio were not analyzed.",
        )
        items.append(
            SourceItem(
                provider="youtube_blog_rss",
                source_type="creator_editorial",
                source_url=link,
                source_item_id=source_item_id,
                title=_clip(_plain_text(title), 240) or title[:240],
                summary=summary,
                published_at=published,
                observed_at=retrieved_at,
                region="GLOBAL",
                language="English",
                topic=title,
                content_format=content_format,
                themes=categories,
                categories=categories,
                evidence_kind="official_publisher_rss_title_summary",
                observations=observations,
                relevance=relevance,  # type: ignore[arg-type]
                relevance_basis=basis,
                limitations=limitations,
            )
        )
    return tuple(items)


class YouTubeDataAPIProvider:
    """Public YouTube metadata adapter; does not fetch or inspect audiovisual content."""

    name = "youtube_data_api"
    source_type = "adjacent_short_form_api"

    def __init__(self, project_root: Path, *, timeout_seconds: float = 15) -> None:
        self.root = project_root
        self.timeout_seconds = timeout_seconds
        self._key: str | None = None

    def configured(self) -> bool:
        return bool(self._api_key())

    def search(
        self, query: ResearchQuery, *, max_results: int = 5, include_statistics: bool = True
    ) -> FetchResult:
        if not YOUTUBE_API_CREATIVE_RESEARCH_PERMITTED:
            raise ResearchProviderError(
                "YouTube API Data is disabled for creative inference and cross-source research.",
                error_code="use_not_permitted_for_creative_research",
            )
        key = self._api_key()
        if not key:
            raise ResearchProviderError(
                "YOUTUBE_DATA_API_KEY is not configured.", error_code="credentials_missing"
            )
        now = datetime.now(UTC)
        params: dict[str, str] = {
            "key": key,
            "part": "snippet",
            "type": "video",
            "q": query.text,
            "regionCode": query.region,
            "maxResults": str(max(1, min(max_results, 10))),
            "order": "relevance",
            "videoDuration": "short",
        }
        lang_code = {"English": "en", "Hindi": "hi", "Hinglish": "en"}.get(query.language)
        if lang_code:
            params["relevanceLanguage"] = lang_code
        days = {"24h": 1, "7d": 7, "30d": 30}.get(query.window)
        if days:
            params["publishedAfter"] = (
                (now - __import__("datetime").timedelta(days=days))
                .isoformat()
                .replace("+00:00", "Z")
            )
        result = self._json_get(YOUTUBE_SEARCH_API, params)
        search_items = result.get("items", [])
        if not isinstance(search_items, list):
            raise ResearchProviderError(
                "YouTube search response had an invalid item list.", error_code="invalid_response"
            )
        candidates: list[dict[str, str]] = []
        for item in search_items:
            if not isinstance(item, dict):
                continue
            identity = item.get("id", {})
            snippet = item.get("snippet", {})
            video_id = identity.get("videoId") if isinstance(identity, dict) else None
            if not isinstance(video_id, str) or not isinstance(snippet, dict):
                continue
            title = str(snippet.get("title", "")).strip()
            published = _parse_iso(str(snippet.get("publishedAt", "")))
            if title and published:
                candidates.append({"id": video_id, "title": title[:240], "published": published})
        stats: dict[str, dict[str, str]] = {}
        errors: list[dict[str, str]] = []
        if candidates and include_statistics:
            try:
                details = self._json_get(
                    YOUTUBE_VIDEOS_API,
                    {
                        "key": key,
                        "part": "statistics,contentDetails",
                        "id": ",".join(item["id"] for item in candidates),
                    },
                )
                for item in details.get("items", []):
                    if not isinstance(item, dict) or not isinstance(item.get("statistics"), dict):
                        continue
                    stats[str(item.get("id", ""))] = {
                        str(name): str(value)
                        for name, value in item["statistics"].items()
                        if name in {"viewCount", "likeCount", "commentCount"}
                    }
            except ResearchProviderError as exc:
                errors.append({"code": exc.error_code, "message": str(exc)})
        observed_at = utc_now()
        output: list[SourceItem] = []
        for item in candidates:
            metrics = tuple(
                PopularityMetric(
                    provider="youtube_data_api",
                    name=name,
                    value=value,
                    meaning={
                        "viewCount": "YouTube API-provided view count; not an Instagram metric.",
                        "likeCount": "YouTube API-provided like count; may be unavailable.",
                        "commentCount": "YouTube API-provided comment count; may be unavailable.",
                    }[name],
                    observed_at=observed_at,
                )
                for name, value in stats.get(item["id"], {}).items()
            )
            limitations = (
                "YouTube search results are adjacent-platform evidence, not Instagram trends.",
                "videoDuration=short means under four minutes, not a YouTube Shorts classifier.",
                "API metadata only; video writing, visuals and audio were not analyzed.",
                "Non-authorized API data is kept at most 30 days; counts are point-in-time values.",
            )
            output.append(
                SourceItem(
                    provider=self.name,
                    source_type="adjacent_short_form_api",
                    source_url=f"https://www.youtube.com/watch?v={item['id']}",
                    source_item_id=item["id"],
                    title=item["title"],
                    published_at=item["published"],
                    observed_at=observed_at,
                    region=query.region,
                    language=query.language,
                    topic=query.category,
                    evidence_kind="youtube_search_metadata",
                    popularity_metrics=metrics,
                    relevance="query_match_only",
                    relevance_basis=(
                        "Returned by public YouTube API query; video content was not analyzed."
                    ),
                    limitations=limitations,
                    query_text=query.text,
                )
            )
        return FetchResult(
            tuple(output),
            request_count=1 + int(bool(candidates) and include_statistics),
            errors=tuple(errors),
        )

    def _api_key(self) -> str | None:
        if self._key is None:
            self._key = load_local_api_key(self.root, "YOUTUBE_DATA_API_KEY")
        return self._key

    def _json_get(self, endpoint: str, params: dict[str, str]) -> dict[str, Any]:
        url = f"{endpoint}?{urllib.parse.urlencode(params)}"
        for attempt in range(2):
            try:
                payload = _get(url, timeout=self.timeout_seconds)
                data = json.loads(payload.body)
                if isinstance(data, dict) and "error" in data:
                    error = data["error"]
                    reasons = (
                        {
                            item.get("reason")
                            for item in error.get("errors", [])
                            if isinstance(item, dict)
                        }
                        if isinstance(error, dict)
                        else set()
                    )
                    if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
                        code = "quota_exhausted"
                    elif "keyInvalid" in reasons or "accessNotConfigured" in reasons:
                        code = "credentials_invalid_or_api_disabled"
                    else:
                        code = "provider_request_failed"
                    raise ResearchProviderError(
                        f"YouTube Data API returned {code}.",
                        error_code=code,
                        status=error.get("code") if isinstance(error, dict) else None,
                    )
                if not isinstance(data, dict):
                    raise ResearchProviderError(
                        "YouTube API response was not an object.", error_code="invalid_response"
                    )
                return data
            except ResearchProviderError:
                raise
            except (TimeoutError, urllib.error.URLError, json.JSONDecodeError) as exc:
                if attempt == 0:
                    time.sleep(1)
                    continue
                raise ResearchProviderError(
                    "YouTube Data API network or response failure after one bounded retry.",
                    error_code="network_or_response_failure",
                ) from exc
        raise ResearchProviderError(
            "YouTube Data API request failed.", error_code="provider_request_failed"
        )


def _get(url: str, *, timeout: float, headers: dict[str, str] | None = None) -> HttpPayload:
    request_headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/rss+xml, application/atom+xml, application/xml, application/json",
    }
    request_headers.update(headers or {})
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=request_headers), timeout=timeout
        ) as response:
            body = response.read(MAX_RSS_BYTES + 1)
            if len(body) > MAX_RSS_BYTES:
                raise ResearchProviderError(
                    "RSS response exceeded the 1 MB safety limit.", error_code="payload_too_large"
                )
            return HttpPayload(
                body,
                int(response.status),
                {key.casefold(): value for key, value in response.headers.items()},
            )
    except urllib.error.HTTPError as exc:
        retry_after = _retry_after(exc.headers.get("Retry-After"))
        code = (
            "rate_limited"
            if exc.code == 429
            else "server_unavailable"
            if exc.code in {500, 502, 503, 504}
            else "http_error"
        )
        raise ResearchProviderError(
            f"Research source returned HTTP {exc.code} ({code}); no provider content was stored.",
            error_code=code,
            status=exc.code,
            retry_after_seconds=retry_after,
        ) from exc
    except (TimeoutError, urllib.error.URLError) as exc:
        raise ResearchProviderError(
            "Research source network connection failed.", error_code="network_failure"
        ) from exc


def _parse_feed(payload: bytes) -> ET.Element:
    if (
        len(payload) > MAX_RSS_BYTES
        or b"<!DOCTYPE" in payload.upper()
        or b"<!ENTITY" in payload.upper()
    ):
        raise ResearchProviderError(
            "RSS feed failed the safe XML size/entity check.", error_code="unsafe_or_large_xml"
        )
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise ResearchProviderError(
            "RSS feed was not valid XML.", error_code="invalid_feed_xml"
        ) from exc
    if _local_name(root.tag) not in {"rss", "feed", "rdf"}:
        raise ResearchProviderError(
            "Unsupported RSS/Atom feed root.", error_code="unsupported_feed"
        )
    return root


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].casefold()


def _child_text(node: ET.Element, name: str) -> str:
    for child in node:
        if _local_name(child.tag) == name.casefold():
            if name == "link" and child.attrib.get("href"):
                return str(child.attrib["href"]).strip()
            return " ".join("".join(child.itertext()).split())
    return ""


def _descendant_text(node: ET.Element, name: str, *, namespace: str) -> str:
    for child in node.iter():
        if child.tag == f"{{{namespace}}}{name}":
            return " ".join("".join(child.itertext()).split())
    return ""


def _item_link(node: ET.Element) -> str:
    for child in node:
        if _local_name(child.tag) == "link":
            return (child.attrib.get("href") or "".join(child.itertext())).strip()
    return ""


def _rss_datetime(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _parse_iso(value: str) -> str | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _plain_text(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())


def _clip(value: str, maximum: int) -> str | None:
    clean = value.strip()
    if not clean:
        return None
    return clean[:maximum].rstrip()


def _host_is(url: str, hostname: str) -> bool:
    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    return parsed.scheme == "https" and (parsed.hostname or "").casefold() == hostname.casefold()


def _retry_after(value: str | None) -> int | None:
    if value and value.strip().isdigit():
        return min(86400, max(1, int(value.strip())))
    if value:
        try:
            parsed = email.utils.parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=UTC)
            return min(86400, max(1, int((parsed - datetime.now(UTC)).total_seconds())))
        except (TypeError, ValueError, OverflowError):
            return None
    return None
