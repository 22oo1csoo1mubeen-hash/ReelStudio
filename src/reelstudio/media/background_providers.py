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
            "order": request.order,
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


class WikimediaCommonsProvider:
    """No-key Wikimedia Commons photo & video search (CC0/PD/CC BY/CC BY-SA)."""

    name = "wikimedia"
    api_root = "https://commons.wikimedia.org/w/api.php"
    timeout_seconds = 20
    max_response_bytes = 4_000_000
    user_agent = "ReelStudio/0.1 (local-first creative workbench; https://commons.wikimedia.org)"
    _ALLOWED_LICENSES = ("cc0", "public domain", "cc-by-sa", "cc by-sa", "cc-by", "cc by")

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def available(self) -> bool:
        return True

    def search(self, request: BackgroundSearch) -> ProviderPage:
        offset = max(0, (request.page - 1) * request.per_page)
        # Wikimedia full-text search works best with concise 2-3 word queries.
        words = [w for w in request.query.split() if len(w) > 2]
        concise_query = " ".join(words[:3]) if len(words) > 3 else request.query
        if request.media_kind == "video":
            concise_query = f"{concise_query} filetype:video"
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",
                "gsrsearch": concise_query,
                "gsrlimit": str(min(10, request.per_page)),
                "gsroffset": str(offset),
                "prop": "imageinfo",
                "iiprop": "url|size|mime|extmetadata",
                "format": "json",
            }
        )
        http_request = urllib.request.Request(
            self.api_root + "?" + params,
            headers={"Accept": "application/json", "User-Agent": self.user_agent},
            method="GET",
        )
        try:
            with urllib.request.urlopen(http_request, timeout=self.timeout_seconds) as response:
                body = response.read(self.max_response_bytes + 1)
                headers = _rate_headers(response.headers.items())
        except urllib.error.HTTPError as exc:
            rate_headers = _rate_headers(exc.headers.items())
            wait = _retry_delay(rate_headers, exc.code)
            raise ProviderRequestError(
                f"Wikimedia Commons API returned HTTP {exc.code}.",
                status=exc.code,
                cooldown_seconds=wait,
                rate_headers=rate_headers,
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError):
            raise ProviderRequestError(
                "Wikimedia Commons API request failed because of a network or TLS error."
            ) from None
        if len(body) > self.max_response_bytes:
            raise ProviderRequestError("Wikimedia Commons response exceeded the 4 MB limit.")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ProviderRequestError("Wikimedia Commons returned invalid JSON.") from None
        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            err_info = str(payload["error"].get("info") or payload["error"].get("code") or "error")
            raise ProviderRequestError(f"Wikimedia Commons API error: {err_info[:180]}")
        pages_raw = (payload.get("query") or {}).get("pages") if isinstance(payload, dict) else None
        if not isinstance(pages_raw, dict):
            return ProviderPage(
                provider=self.name,
                candidates=(),
                total_results=0,
                page=request.page,
                per_page=request.per_page,
                rate_limit=headers,
            )
        candidates: list[BackgroundCandidate] = []
        for page_obj in pages_raw.values():
            if not isinstance(page_obj, dict):
                continue
            cand = _normalize_wikimedia_page(page_obj, request)
            if cand is not None:
                candidates.append(cand)
        total = int((payload.get("continue") or {}).get("gsroffset", offset + len(candidates)) or 0)
        if total <= offset:
            total = offset + len(candidates)
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=max(total, offset + len(candidates)),
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


def _normalize_wikimedia_page(
    page: dict[str, object], request: BackgroundSearch
) -> BackgroundCandidate | None:
    import re as _re

    page_id = page.get("pageid")
    infos = page.get("imageinfo")
    if not isinstance(page_id, int) or not isinstance(infos, list) or not infos:
        return None
    info = infos[0]
    if not isinstance(info, dict):
        return None
    mime = str(info.get("mime") or "").casefold()
    allowed_mimes = (
        {"video/webm", "video/mp4"}
        if request.media_kind == "video"
        else {"image/jpeg", "image/png", "image/webp"}
    )
    if mime not in allowed_mimes:
        return None
    orig_w = _positive_int(info.get("width"))
    orig_h = _positive_int(info.get("height"))
    if not orig_w or not orig_h:
        return None
    crop_w = min(orig_w, int(orig_h * 9 / 16))
    crop_h = min(orig_h, int(orig_w * 16 / 9))
    if crop_w < 1080 or crop_h < 1920:
        return None
    width = _positive_int(info.get("thumbwidth") or info.get("width"))
    height = _positive_int(info.get("thumbheight") or info.get("height"))
    direct = info.get("thumburl") or info.get("url")
    if width and height:
        tcw = min(width, int(height * 9 / 16))
        tch = min(height, int(width * 16 / 9))
        if tcw < 1080 or tch < 1920:
            direct = info.get("url")
            width, height = orig_w, orig_h
    else:
        width, height = orig_w, orig_h
    listing = info.get("descriptionurl")
    if not isinstance(direct, str) or not isinstance(listing, str):
        return None
    if not _is_https_url(direct) or not _is_https_url(listing):
        return None
    parsed_direct = urllib.parse.urlparse(direct)
    if (parsed_direct.hostname or "").casefold() not in {"upload.wikimedia.org"}:
        return None
    meta = info.get("extmetadata") if isinstance(info.get("extmetadata"), dict) else {}
    lic_short = _wm_meta_text(meta, "LicenseShortName")
    lic_url = _wm_meta_text(meta, "LicenseUrl")
    lic_cf = lic_short.casefold()
    if not lic_cf or not any(tok in lic_cf for tok in WikimediaCommonsProvider._ALLOWED_LICENSES):
        return None
    if "non-commercial" in lic_cf or "-nc" in lic_cf or "-nd" in lic_cf or "noderiv" in lic_cf:
        return None
    artist_raw = _wm_meta_text(meta, "Artist")
    artist = _re.sub(r"<[^>]+>", "", artist_raw).strip()[:120] or "Unknown creator"
    if ("cc by" in lic_cf or "cc-by" in lic_cf) and artist == "Unknown creator":
        return None
    if not lic_url or not _is_https_url(lic_url):
        lic_url = "https://commons.wikimedia.org/wiki/Commons:Licensing"
    title = str(page.get("title") or "").removeprefix("File:")
    desc_raw = _wm_meta_text(meta, "ImageDescription")
    desc = _re.sub(r"<[^>]+>", "", desc_raw).strip()[:240]
    tags_raw = " ".join((title, desc, request.query))
    tags = tuple(
        dict.fromkeys(
            tok.casefold()
            for tok in _re.findall(r"[A-Za-z]{3,}", tags_raw)
            if tok.casefold()
            not in {"jpg", "jpeg", "png", "webp", "file", "the", "and", "with", "from"}
        )
    )[:25]
    duration = _positive_float(info.get("duration")) if request.media_kind == "video" else None
    if request.media_kind == "video":
        if duration is not None and (duration < 3 or duration > 120):
            return None
        byte_size = _positive_int(info.get("size"))
        if byte_size and byte_size > 45 * 1024 * 1024:
            return None
    return BackgroundCandidate(
        asset_id=f"wikimedia-{page_id}",
        provider="wikimedia",
        provider_asset_id=str(page_id),
        media_kind=request.media_kind,
        query=request.query,
        listing_url=listing,
        creator=artist,
        creator_url="",
        license_name=lic_short[:120],
        license_url=lic_url,
        width=int(width or orig_w),
        height=int(height or orig_h),
        duration_seconds=duration,
        tags=tags,
        download_url=direct,
        title=title[:240],
        source_name="Wikimedia Commons",
        attribution=f"{artist} — {lic_short} via Wikimedia Commons",
        source_bytes=_positive_int(info.get("size")),
        creative_concept=request.query,
    )


def _wm_meta_text(meta: dict[str, object], key: str) -> str:
    entry = meta.get(key)
    if isinstance(entry, dict) and isinstance(entry.get("value"), str):
        return entry["value"]
    return ""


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
