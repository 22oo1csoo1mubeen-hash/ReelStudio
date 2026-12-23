"""Small standard-library provider adapters for licensed background metadata."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Protocol

from reelstudio.media.background_models import BackgroundCandidate, BackgroundSearch
from reelstudio.media.background_settings import load_background_settings

PIXABAY_LICENSE_URL = "https://pixabay.com/service/license-summary/"
PIXABAY_API_DOCS_URL = "https://pixabay.com/api/docs/"


@dataclass(frozen=True)
class ProviderPage:
    provider: str
    candidates: tuple[BackgroundCandidate, ...]
    total_results: int
    page: int
    per_page: int
    rate_limit: dict[str, str]
    cached: bool = False


class ProviderRequestError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        cooldown_seconds: int = 0,
        rate_headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.cooldown_seconds = cooldown_seconds
        self.rate_headers = rate_headers or {}
        super().__init__(message)


class BackgroundProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def search(self, request: BackgroundSearch) -> ProviderPage: ...


class PixabayProvider:
    """Pixabay API adapter. Search is explicit, paged and never downloads results."""

    name = "pixabay"
    api_root = "https://pixabay.com/api/"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path, api_key: str | None = None) -> None:
        self.project_root = project_root
        self._api_key = api_key or load_local_api_key(project_root, "PIXABAY_API_KEY")

    def available(self) -> bool:
        return bool(self._api_key)

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if not self._api_key:
            raise ValueError(
                "PIXABAY_API_KEY is not configured in .env.local or the process environment."
            )
        endpoint = self.api_root + ("videos/" if request.media_kind == "video" else "")
        settings = load_background_settings(self.project_root)
        query: dict[str, str | int] = {
            "key": self._api_key,
            "q": request.query,
            "safesearch": "true",
            "order": "popular",
            "page": request.page,
            "per_page": request.per_page,
        }
        if request.media_kind == "photo":
            query["image_type"] = "photo"
            query["orientation"] = request.orientation
        else:
            query["video_type"] = "film"
        url = endpoint + "?" + urllib.parse.urlencode(query)
        http_request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "ReelStudio/0.1 local-background-discovery",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = response.read(self.max_response_bytes + 1)
                headers = {
                    key.casefold(): value
                    for key, value in response.headers.items()
                    if key.casefold().startswith("x-ratelimit-")
                }
        except urllib.error.HTTPError as exc:
            status = exc.code
            rate_headers = _rate_headers(exc.headers.items())
            wait = _retry_delay(rate_headers, status)
            suffix = f"; cooldown={wait}s" if wait else ""
            raise ProviderRequestError(
                f"Pixabay API returned HTTP {status}{suffix}.",
                status=status,
                cooldown_seconds=wait,
                rate_headers=rate_headers,
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ProviderRequestError(
                "Pixabay API request failed because of a network or TLS error."
            ) from None
        if len(body) > self.max_response_bytes:
            raise ProviderRequestError("Pixabay API response exceeded the 4 MB metadata limit.")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ProviderRequestError("Pixabay API returned invalid JSON.") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("hits"), list):
            raise ProviderRequestError(
                "Pixabay API response did not match the documented search shape."
            )
        candidates = tuple(
            candidate
            for hit in payload["hits"]
            if isinstance(hit, dict)
            if (
                candidate := _normalize_hit(
                    hit,
                    request,
                    max_video_bytes=settings.video_max_mb * 1024 * 1024,
                )
            )
            is not None
        )
        return ProviderPage(
            provider=self.name,
            candidates=candidates,
            total_results=int(payload.get("totalHits", 0)),
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


class OpenverseProvider:
    """Anonymous Openverse photo search with explicit CC0/CC BY filtering."""

    name = "openverse"
    api_root = "https://api.openverse.org/v1/images/"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def available(self) -> bool:
        return True

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if request.media_kind != "photo":
            raise ValueError("Openverse provider is configured for photo search only.")
        query = urllib.parse.urlencode(
            {
                "q": request.query,
                "license": "cc0,by",
                "mature": "false",
                "extension": "jpg,png,webp",
                "category": "photograph",
                "size": "large",
                "page": request.page,
                "page_size": request.per_page,
            }
        )
        http_request = urllib.request.Request(
            self.api_root + "?" + query,
            headers={
                "Accept": "application/json",
                "User-Agent": "ReelStudio/0.1 local-background-discovery",
            },
            method="GET",
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = response.read(self.max_response_bytes + 1)
                headers = {
                    key.casefold(): value
                    for key, value in response.headers.items()
                    if key.casefold().startswith("x-ratelimit-") or key.casefold() == "retry-after"
                }
        except urllib.error.HTTPError as exc:
            rate_headers = _rate_headers(exc.headers.items())
            wait = _retry_delay(rate_headers, exc.code)
            suffix = f"; cooldown={wait}s" if wait else ""
            raise ProviderRequestError(
                f"Openverse API returned HTTP {exc.code}{suffix}.",
                status=exc.code,
                cooldown_seconds=wait,
                rate_headers=rate_headers,
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ProviderRequestError(
                "Openverse API request failed because of a network or TLS error."
            ) from None
        if len(body) > self.max_response_bytes:
            raise ProviderRequestError("Openverse API response exceeded the 4 MB metadata limit.")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ProviderRequestError("Openverse API returned invalid JSON.") from None
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ProviderRequestError(
                "Openverse API response did not match the image-search schema."
            )
        candidates = tuple(
            candidate
            for item in payload["results"]
            if isinstance(item, dict)
            if (candidate := _normalize_openverse_image(item, request)) is not None
        )
        return ProviderPage(
            provider=self.name,
            candidates=candidates,
            total_results=int(payload.get("result_count", 0)),
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


def _normalize_openverse_image(
    item: dict[str, object], request: BackgroundSearch
) -> BackgroundCandidate | None:
    identifier = item.get("id")
    direct = item.get("url")
    listing = item.get("foreign_landing_url") or item.get("detail_url")
    license_code = str(item.get("license") or "").casefold()
    width, height = _positive_int(item.get("width")), _positive_int(item.get("height"))
    if (
        request.media_kind != "photo"
        or not isinstance(identifier, str)
        or not isinstance(direct, str)
        or not isinstance(listing, str)
        or not _is_https_url(direct)
        or not _is_https_url(listing)
        or license_code not in {"cc0", "by"}
        or not width
        or not height
        or item.get("mature") is True
        or (
            isinstance(item.get("category"), str)
            and item["category"]
            and item["category"] != "photograph"
        )
    ):
        return None
    tags_value = item.get("tags", [])
    tags: list[str] = []
    if isinstance(tags_value, list):
        for tag in tags_value:
            if isinstance(tag, dict) and isinstance(tag.get("name"), str):
                tags.append(tag["name"][:96])
            elif isinstance(tag, str):
                tags.append(tag[:96])
    creator_value = item.get("creator")
    creator = str(creator_value or "Unknown creator")
    creator_url = str(item.get("creator_url") or "")
    if creator_url and not _is_https_url(creator_url):
        creator_url = ""
    attribution = str(item.get("attribution") or "")
    if license_code == "by" and not creator_value and not attribution:
        return None
    license_version = str(item.get("license_version") or "")
    license_name = (
        f"CC0 {license_version}" if license_code == "cc0" else f"CC BY {license_version}"
    ).strip()
    license_url = item.get("license_url")
    if not isinstance(license_url, str) or not _is_https_url(license_url):
        license_url = (
            "https://creativecommons.org/publicdomain/zero/1.0/"
            if license_code == "cc0"
            else f"https://creativecommons.org/licenses/by/{license_version or '4.0'}/"
        )
    return BackgroundCandidate(
        asset_id=f"openverse-{identifier}",
        provider="openverse",
        provider_asset_id=identifier,
        media_kind="photo",
        query=request.query,
        listing_url=listing,
        creator=creator,
        creator_url=creator_url,
        license_name=license_name,
        license_url=str(license_url),
        width=width,
        height=height,
        duration_seconds=None,
        tags=tuple(tags[:30]),
        download_url=direct,
        title=str(item.get("title") or "")[:240],
        source_name=str(item.get("source") or item.get("provider") or "Openverse source")[:96],
        source_category=str(item.get("category") or "")[:96],
        attribution=attribution[:1000],
        thumbnail_url=str(item.get("thumbnail") or ""),
        creative_concept=request.query,
        technical={"openverse_license_code": license_code, "mature": bool(item.get("mature"))},
    )


def _is_https_url(value: str) -> bool:
    parsed = urllib.parse.urlparse(value)
    return parsed.scheme == "https" and bool(parsed.hostname) and parsed.username is None


def _rate_headers(items: Iterable[tuple[object, object]]) -> dict[str, str]:
    """Keep only provider rate-limit and Retry-After headers for diagnostics."""
    result: dict[str, str] = {}
    try:
        for key, value in items:
            normalized = str(key).casefold()
            if normalized == "retry-after" or normalized.startswith("x-ratelimit-"):
                result[normalized] = str(value)[:128]
    except (TypeError, ValueError):
        return {}
    return result


def _retry_delay(headers: dict[str, str], status: int) -> int:
    """Parse delta-seconds or HTTP-date Retry-After and cap cooldowns to one hour."""
    retry_after = headers.get("retry-after", "").strip()
    if retry_after.isdigit():
        return min(86400, max(1, int(retry_after)))
    if retry_after:
        try:
            reset_at = parsedate_to_datetime(retry_after)
            if reset_at.tzinfo is None:
                reset_at = reset_at.replace(tzinfo=UTC)
            seconds = int((reset_at - datetime.now(UTC)).total_seconds())
            return min(86400, max(1, seconds))
        except (TypeError, ValueError, OverflowError):
            pass
    if status == 429:
        return 60
    return 0


def load_local_api_key(project_root: Path, name: str) -> str | None:
    value = os.environ.get(name)
    if value:
        return value.strip() or None
    try:
        lines = (project_root / ".env.local").read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, raw = stripped.split("=", 1)
        if key.strip() != name:
            continue
        secret = raw.strip()
        if len(secret) >= 2 and secret[0] == secret[-1] and secret[0] in "\"'":
            secret = secret[1:-1]
        return secret or None
    return None


def _normalize_hit(
    hit: dict[str, object],
    request: BackgroundSearch,
    *,
    max_video_bytes: int = 45 * 1024 * 1024,
) -> BackgroundCandidate | None:
    provider_id = hit.get("id")
    listing = hit.get("pageURL")
    if not isinstance(provider_id, int) or not isinstance(listing, str):
        return None
    if request.media_kind == "photo":
        original_width = _positive_int(hit.get("imageWidth"))
        original_height = _positive_int(hit.get("imageHeight"))
        if not original_width or not original_height:
            return None
        direct = hit.get("fullHDURL") or hit.get("largeImageURL") or hit.get("webformatURL")
        longest = 1920 if hit.get("fullHDURL") else 1280 if hit.get("largeImageURL") else 640
        scale = min(1.0, longest / max(original_width, original_height))
        width = round(original_width * scale)
        height = round(original_height * scale)
        size = _positive_int(hit.get("imageSize"))
        duration = None
        thumb = str(hit.get("previewURL") or "")
    else:
        videos = hit.get("videos")
        if not isinstance(videos, dict):
            return None
        variants = [item for item in videos.values() if isinstance(item, dict)]
        variants = [
            item
            for item in variants
            if _positive_int(item.get("width"))
            and _positive_int(item.get("height"))
            and isinstance(item.get("url"), str)
            and str(item["url"]).startswith("https://")
        ]
        if not variants:
            return None
        within = [
            item for item in variants if (_positive_int(item.get("size")) or 0) <= max_video_bytes
        ]
        selected = max(
            within or variants, key=lambda item: int(item["width"]) * int(item["height"])
        )
        width, height = int(selected["width"]), int(selected["height"])
        direct = selected.get("url")
        size = _positive_int(selected.get("size"))
        duration = _positive_float(hit.get("duration"))
        thumb = str(selected.get("thumbnail") or "")
    if not isinstance(direct, str) or not direct.startswith("https://") or not width or not height:
        return None
    tags_raw = hit.get("tags", "")
    tags = tuple(item.strip() for item in str(tags_raw).split(",") if item.strip())[:30]
    user = str(hit.get("user") or "Unknown creator")
    user_id = _positive_int(hit.get("user_id"))
    creator_url = (
        f"https://pixabay.com/users/{urllib.parse.quote(user)}-{user_id}/" if user_id else ""
    )
    return BackgroundCandidate(
        asset_id=f"pixabay-{provider_id}",
        provider="pixabay",
        provider_asset_id=str(provider_id),
        media_kind=request.media_kind,
        query=request.query,
        listing_url=listing,
        creator=user,
        creator_url=creator_url,
        license_name="Pixabay Content License (verify current restrictions)",
        license_url=PIXABAY_LICENSE_URL,
        width=width,
        height=height,
        duration_seconds=duration,
        tags=tags,
        download_url=direct,
        thumbnail_url=thumb,
        source_bytes=size,
    )


def _positive_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def _positive_float(value: object) -> float | None:
    return value if isinstance(value, (int, float)) and value > 0 else None
