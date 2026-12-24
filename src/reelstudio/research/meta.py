"""Read-only Instagram Business Discovery adapter for Phase 13."""

from __future__ import annotations

import json
import re
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.creativity.integrity import classify_latin_language, detect_script
from reelstudio.media.background_providers import load_local_api_key
from reelstudio.research.models import PopularityMetric, SourceItem, utc_now
from reelstudio.research.providers import USER_AGENT, ResearchProviderError
from reelstudio.research.relevance import classify_metadata

_USERNAME = re.compile(r"^[A-Za-z0-9._]{1,30}$")
ALLOWED_META_MEDIA_FIELDS = frozenset(
    {
        "id",
        "caption",
        "timestamp",
        "permalink",
        "media_type",
        "media_product_type",
        "like_count",
        "comments_count",
        "view_count",
    }
)
DEFAULT_META_MEDIA_FIELDS = (
    "id",
    "caption",
    "timestamp",
    "permalink",
    "media_type",
    "media_product_type",
    "like_count",
    "comments_count",
    "view_count",
)


@dataclass(frozen=True)
class MetaPage:
    username: str
    items: tuple[SourceItem, ...]
    next_cursor: str | None
    request_count: int


class MetaBusinessDiscoveryProvider:
    """Query only documented Business Discovery public fields, without media fetches."""

    name = "meta_business_discovery"

    def __init__(
        self,
        root: Path,
        *,
        timeout_seconds: float = 15,
        media_fields: tuple[str, ...] = DEFAULT_META_MEDIA_FIELDS,
    ) -> None:
        self.root = root.resolve()
        self.timeout_seconds = timeout_seconds
        fields = tuple(dict.fromkeys(media_fields))
        if not fields or "id" not in fields or not set(fields) <= ALLOWED_META_MEDIA_FIELDS:
            raise ValueError("Meta media fields must be a non-empty allowlisted set including id.")
        self.media_fields = fields

    def configured(self) -> bool:
        return all(
            load_local_api_key(self.root, key)
            for key in ("META_ACCESS_TOKEN", "META_INSTAGRAM_USER_ID", "META_GRAPH_API_VERSION")
        )

    def fetch_creator(
        self, username: str, *, limit: int = 20, after: str | None = None
    ) -> MetaPage:
        if not _USERNAME.fullmatch(username):
            raise ValueError("Instagram username has an invalid format.")
        if after is not None and (not re.fullmatch(r"[A-Za-z0-9_+/=-]{1,512}", after)):
            raise ValueError("Meta pagination cursor has an invalid format.")
        if isinstance(limit, bool) or not 1 <= limit <= 25:
            raise ValueError("Business Discovery page size must be from 1 to 25.")
        token = load_local_api_key(self.root, "META_ACCESS_TOKEN")
        account_id = load_local_api_key(self.root, "META_INSTAGRAM_USER_ID")
        version = load_local_api_key(self.root, "META_GRAPH_API_VERSION")
        if not token or not account_id or not version:
            raise ResearchProviderError(
                "Meta Business Discovery credentials are incomplete.",
                error_code="credentials_missing",
                request_count=0,
            )
        if not account_id.isdigit() or not re.fullmatch(r"v\d+\.\d+", version):
            raise ResearchProviderError(
                "Meta account ID or Graph API version configuration is invalid.",
                error_code="configuration_invalid",
                request_count=0,
            )
        media_selector = (
            f"media.after({after}).limit({limit})" if after else f"media.limit({limit})"
        )
        fields = (
            f"business_discovery.username({username}){{username,"
            f"{media_selector}{{{','.join(self.media_fields)}}}}}"
        )
        endpoint = f"https://graph.facebook.com/{version}/{account_id}"
        query = urllib.parse.urlencode({"fields": fields, "access_token": token})
        request = urllib.request.Request(
            f"{endpoint}?{query}",
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            method="GET",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = response.read(2_000_001)
                if len(payload) > 2_000_000:
                    raise ResearchProviderError(
                        "Meta response exceeded the local size limit.",
                        error_code="response_too_large",
                    )
                status = int(response.status)
                retry_after = _retry_after(response.headers.get("Retry-After"))
        except urllib.error.HTTPError as exc:
            status = int(exc.code)
            retry_after = _retry_after(exc.headers.get("Retry-After") if exc.headers else None)
            error_code = _http_error_code(status)
            provider_detail = None
            body = exc.read(65_537)
            try:
                graph_error = json.loads(body).get("error", {})
                if isinstance(graph_error, dict):
                    graph_code = _graph_error_code(
                        graph_error.get("code"), graph_error.get("error_subcode")
                    )
                    if graph_code != "graph_api_error_unknown":
                        error_code = graph_code
                    provider_detail = _safe_graph_error_detail(graph_error, token)
            except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
                pass
            raise ResearchProviderError(
                f"Meta Business Discovery request failed ({error_code}).",
                error_code=error_code,
                status=status,
                retry_after_seconds=retry_after,
                provider_detail=provider_detail,
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            code = _network_error_code(exc)
            raise ResearchProviderError(
                f"Meta Business Discovery request failed ({code}).", error_code=code
            ) from None
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ResearchProviderError(
                "Meta returned malformed JSON.", error_code="invalid_response", status=status
            ) from None
        if not isinstance(data, dict):
            raise ResearchProviderError(
                "Meta response was not a JSON object.", error_code="invalid_response", status=status
            )
        if isinstance(data.get("error"), dict):
            error = data["error"]
            code = _graph_error_code(error.get("code"), error.get("error_subcode"))
            raise ResearchProviderError(
                f"Meta Business Discovery returned {code}.",
                error_code=code,
                status=status,
                retry_after_seconds=retry_after,
            )
        discovery = data.get("business_discovery")
        if not isinstance(discovery, dict) or not isinstance(discovery.get("username"), str):
            raise ResearchProviderError(
                "Meta did not return the requested professional account.",
                error_code="account_unavailable_or_unsupported",
                status=status,
            )
        media = discovery.get("media")
        media = media if isinstance(media, dict) else {}
        raw_items = media.get("data")
        raw_items = raw_items if isinstance(raw_items, list) else []
        observed = utc_now()
        items = tuple(
            item
            for raw in raw_items[:limit]
            if isinstance(raw, dict)
            if (item := _normalize_media(discovery["username"], raw, observed)) is not None
        )
        cursors = media.get("paging", {}).get("cursors", {})
        next_cursor = cursors.get("after") if isinstance(cursors, dict) else None
        return MetaPage(discovery["username"], items, next_cursor, 1)


def _normalize_media(username: str, raw: dict[str, Any], observed: str) -> SourceItem | None:
    media_id = raw.get("id")
    permalink = raw.get("permalink")
    published = _iso_timestamp(raw.get("timestamp"))
    if not isinstance(media_id, str) or not media_id or not _instagram_permalink(permalink):
        return None
    caption = raw.get("caption") if isinstance(raw.get("caption"), str) else None
    media_type = raw.get("media_type") if isinstance(raw.get("media_type"), str) else None
    product_type = (
        raw.get("media_product_type") if isinstance(raw.get("media_product_type"), str) else None
    )
    # A Reel is called confirmed only when Meta reports REELS. A Reel permalink is a
    # separately labelled fallback when the product field is absent.
    confirmed_reel = product_type == "REELS"
    reel_permalink = "/reel/" in permalink.casefold()
    if not confirmed_reel and not reel_permalink:
        return None
    metrics = tuple(
        PopularityMetric(
            provider="meta_business_discovery",
            name=name,
            value=str(raw[key]),
            meaning=meaning,
            observed_at=observed,
        )
        for key, name, meaning in (
            ("like_count", "like_count", "Meta-reported likes at retrieval time."),
            ("comments_count", "comments_count", "Meta-reported comments at retrieval time."),
            (
                "view_count",
                "view_count",
                "Meta-reported views; may include paid and organic views.",
            ),
        )
        if (
            isinstance(raw.get(key), int | float)
            and not isinstance(raw.get(key), bool)
            and raw[key] >= 0
        )
    )
    content_format = (
        "reel_confirmed_by_media_product_type"
        if confirmed_reel
        else "reel_inferred_from_permalink_path"
    )
    limitations = [
        "Caption metadata does not establish on-screen text, typography, background or visuals.",
        "No Reel media or thumbnail was fetched or analyzed.",
        "Engagement metrics are point-in-time and may be unavailable or hidden.",
        "Meta view_count may include paid and organic views.",
        "Meta Platform Data and derived labels share expiry and deletion controls.",
    ]
    if media_type:
        limitations.append(
            f"Meta media_type={media_type} was returned; it is not a visual inspection."
        )
    if product_type is None:
        limitations.append(
            "media_product_type was unavailable; Reel classification uses permalink path only."
        )
    item = SourceItem(
        provider="meta_business_discovery",
        source_type="direct_instagram_evidence",
        source_url=permalink,
        source_item_id=media_id,
        title=f"Instagram Reel by @{username}",
        summary=caption[:400] if caption else None,
        published_at=published,
        observed_at=observed,
        language=None,
        topic=None,
        content_format=content_format,
        themes=(),
        categories=(),
        popularity_metrics=metrics,
        evidence_kind="meta_business_discovery_caption_and_metrics",
        observations=(),
        relevance="unknown",
        relevance_basis="Caption analysis pending.",
        limitations=tuple(limitations),
    )
    return reclassify_meta_item(item)


def reclassify_meta_item(item: SourceItem) -> SourceItem:
    """Recompute caption-only labels locally, excluding tag-only matches as evidence."""
    if item.provider != "meta_business_discovery":
        return item
    caption = item.summary or ""
    body = re.sub(r"(?:#|@)[\w.]+|https?://\S+", " ", caption, flags=re.UNICODE)
    body = " ".join(body.split())
    categories, content_format, _relevance, _basis, _observations = classify_metadata(
        body[:400], "", source_type="creator_editorial"
    )
    tag_categories, _, _, _, _ = classify_metadata(
        caption[:400], "", source_type="creator_editorial"
    )
    words = re.findall(r"[^\W_]+", body, flags=re.UNICODE)
    substantive = len(body) >= 24 and len(words) >= 4
    normalized = " ".join(body.casefold().split())
    excluded_phrases = (
        "sponsored",
        "brand collaboration",
        "product review",
        "buy now",
        "link in bio",
        "breaking news",
        "news update",
        "exam city intimation",
        "exam notification",
        "full course",
        "tutorial",
    )
    excluded = any(phrase in normalized for phrase in excluded_phrases)
    observations: tuple[str, ...] = ()
    if not caption.strip():
        relevance = "unknown"
        basis = "Caption unavailable; no caption-based relevance inference."
        categories = ()
        content_format = None
    elif excluded:
        relevance = "unrelated"
        categories = ()
        content_format = None
        basis = "Caption indicates promotional, instructional, news, or exam-notice content."
    elif not substantive and tag_categories:
        relevance = "query_match_only"
        categories = tag_categories
        content_format = None
        basis = (
            "Only a short or tag-like caption matched the topic vocabulary; "
            "writing relevance is unverified."
        )
    elif categories and substantive:
        relevance = "possible"
        basis = (
            "Substantive Instagram caption matched local creative-theme terms; "
            "caption semantics are heuristic and visuals were not analyzed."
        )
        observations = ("Local caption text matched: " + ", ".join(categories) + ".",)
    else:
        relevance = "unrelated"
        basis = "No configured creative-theme term matched substantive Instagram caption text."
    detected_language, script, detected_presentation = _caption_profile(body)
    language = detected_language if substantive else None
    presentation = detected_presentation if language else None
    if language:
        observations = tuple(observations) + (f"Caption language heuristic: {language}.",)
    return replace(
        item,
        language=language,
        script=script,
        presentation=presentation,
        themes=tuple(categories),
        categories=tuple(categories),
        content_format=content_format or item.content_format,
        observations=tuple(observations),
        relevance=relevance,  # type: ignore[arg-type]
        relevance_basis=basis,
    )


def _instagram_permalink(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    parsed = urllib.parse.urlsplit(value)
    return parsed.scheme == "https" and parsed.hostname in {"www.instagram.com", "instagram.com"}


def _caption_language(text: str) -> str | None:
    """Compatibility wrapper for callers that need only the heuristic language."""
    return _caption_profile(text)[0]


def _caption_profile(text: str) -> tuple[str | None, str | None, str | None]:
    if not text.strip():
        return None, None, None
    script = detect_script(text)
    if script == "devanagari":
        return "Hindi", "Devanagari", None
    if script != "latin":
        return None, script.title() if script != "other" else None, None
    language = classify_latin_language(text)
    presentation = "Roman Hindi" if language == "Hindi" else language
    return language, "Latin", presentation


def _iso_timestamp(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _retry_after(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return max(0, min(int(value), 86_400))
    except ValueError:
        return None


def _safe_graph_error_detail(graph_error: dict[str, Any], token: str) -> str | None:
    """Keep bounded Graph diagnostics while removing credential and URL material."""
    code = graph_error.get("code")
    subcode = graph_error.get("error_subcode")
    error_type = graph_error.get("type")
    message = graph_error.get("message")
    safe_message = message if isinstance(message, str) else ""
    for candidate in (token, urllib.parse.quote(token, safe=""), urllib.parse.quote_plus(token)):
        if candidate:
            safe_message = safe_message.replace(candidate, "[REDACTED]")
    safe_message = re.sub(
        r"(?i)(access_token|authorization)(?:=|:)\s*[^\s&,;]+",
        r"\1=[REDACTED]",
        safe_message,
    )
    safe_message = re.sub(r"https?://\S+", "[URL REDACTED]", safe_message)
    safe_message = " ".join(safe_message.split())[:240]
    safe_type = (
        re.sub(r"[^A-Za-z0-9_. -]", "", error_type)[:48]
        if isinstance(error_type, str)
        else "unknown"
    )
    safe_code = code if isinstance(code, int) and not isinstance(code, bool) else "unknown"
    safe_subcode = (
        subcode if isinstance(subcode, int) and not isinstance(subcode, bool) else "unknown"
    )
    return f"Graph error code={safe_code} subcode={safe_subcode} type={safe_type}: {safe_message}"


def _http_error_code(status: int) -> str:
    return {
        401: "authentication_failed",
        403: "permission_denied",
        404: "account_or_endpoint_unavailable",
        429: "rate_limited",
    }.get(status, "provider_server_error" if status >= 500 else "provider_request_failed")


def _network_error_code(error: BaseException) -> str:
    reason = error.reason if isinstance(error, urllib.error.URLError) else error
    if isinstance(reason, socket.gaierror):
        return "dns_failure"
    if isinstance(reason, ssl.SSLError):
        return "tls_failure"
    if isinstance(reason, TimeoutError | socket.timeout):
        return "connection_timeout"
    if isinstance(reason, OSError):
        message = str(reason).casefold()
        if "proxy" in message or "tunnel" in message:
            return "proxy_blocked"
        if "certificate" in message or "ssl" in message or "tls" in message:
            return "tls_failure"
        if "name or service not known" in message or "no such host" in message:
            return "dns_failure"
    return "network_unavailable"


def _graph_error_code(code: Any, subcode: Any) -> str:
    if code == 190:
        return "token_expired_or_invalid"
    if code in {10, 200}:
        return "permission_or_account_access_denied"
    if code == 100:
        return "account_or_field_unsupported"
    if code == 110:
        return "invalid_user_id"
    if code in {4, 17, 32, 613}:
        return "rate_limited"
    if code in {1, 2}:
        return "provider_temporarily_unavailable"
    return f"graph_api_error_{code if isinstance(code, int) else 'unknown'}"
