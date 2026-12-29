"""Additional legitimate free background media providers.

Category A (no key, live):
- NasaMediaProvider: NASA Image and Video Library (`images-api.nasa.gov`), public domain.
- InternetArchiveProvider: Internet Archive (`archive.org`), strict PD/CC0/CC BY/CC BY-SA videos.

Category B (free API key, no credit card, awaiting owner credentials):
- CoverrProvider: Coverr API (`COVERR_API_KEY`), 50 req/hr demo tier, skips sponsored partner clips.
- UnsplashProvider: Unsplash API (`UNSPLASH_ACCESS_KEY`), 50 req/hr demo tier, hotlink+tracking.

Category C (free API key, issuance currently paused):
- PexelsProvider: Pexels API (`PEXELS_API_KEY`), ready immediately if/when key is available.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from reelstudio.media.background_models import BackgroundCandidate, BackgroundSearch
from reelstudio.media.background_providers import (
    ProviderPage,
    ProviderRequestError,
    _is_https_url,
    _positive_float,
    _positive_int,
    _rate_headers,
    _retry_delay,
    load_local_api_key,
)

_UA = "ReelStudio/0.1 (local-first creative workbench)"
_ARCHIVE_REJECT_TITLE = re.compile(
    r"\b(meeting|council|lecture|webinar|sermon|broadcast|podcast|hearing|news|update|"
    r"interview|conference|episode|show|debate|report|bulletin|commercial|promo|trailer)\b",
    re.IGNORECASE,
)


class NasaMediaProvider:
    """No-key NASA Image & Video Library search (public domain skies, clouds, Earth, twilight)."""

    name = "nasa"
    api_root = "https://images-api.nasa.gov"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def available(self) -> bool:
        return True

    def search(self, request: BackgroundSearch) -> ProviderPage:
        media_type = "video" if request.media_kind == "video" else "image"
        params = urllib.parse.urlencode(
            {
                "q": request.query,
                "media_type": media_type,
                "page": str(request.page),
                "page_size": str(min(12, request.per_page)),
            }
        )
        req = urllib.request.Request(
            f"{self.api_root}/search?{params}",
            headers={"Accept": "application/json", "User-Agent": _UA},
            method="GET",
        )
        payload, headers = _fetch_json(
            req, self.name, self.timeout_seconds, self.max_response_bytes
        )
        collection = payload.get("collection") if isinstance(payload, dict) else None
        items = collection.get("items", []) if isinstance(collection, dict) else []
        total = (
            int((collection.get("metadata") or {}).get("total_hits", 0))
            if isinstance(collection, dict)
            else 0
        )
        candidates: list[BackgroundCandidate] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            cand = _normalize_nasa_item(item, request)
            if cand is not None:
                candidates.append(cand)
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=total,
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


def _normalize_nasa_item(
    item: dict[str, object], request: BackgroundSearch
) -> BackgroundCandidate | None:
    data_list = item.get("data")
    if not isinstance(data_list, list) or not data_list or not isinstance(data_list[0], dict):
        return None
    meta = data_list[0]
    nasa_id = str(meta.get("nasa_id") or "").strip()
    if not nasa_id:
        return None
    title = str(meta.get("title") or nasa_id)[:240]
    desc = str(meta.get("description") or "")[:300]
    keywords = meta.get("keywords") if isinstance(meta.get("keywords"), list) else []
    tags = tuple(
        dict.fromkeys(
            [str(k).strip().casefold() for k in keywords if str(k).strip()]
            + [w.casefold() for w in re.findall(r"[A-Za-z]{3,}", f"{title} {request.query}")]
        )
    )[:25]
    links = item.get("links") if isinstance(item.get("links"), list) else []
    preview_url = ""
    for link in links:
        if (
            isinstance(link, dict)
            and link.get("rel") == "preview"
            and isinstance(link.get("href"), str)
        ):
            preview_url = link["href"]
            break
    # Pick direct high-res image or resolve asset manifest link.
    direct = ""
    if request.media_kind == "photo":
        for link in links:
            if (
                isinstance(link, dict)
                and link.get("render") == "image"
                and isinstance(link.get("href"), str)
                and _is_https_url(link["href"])
                and "orig" in link["href"]
            ):
                direct = link["href"]
                break
        if not direct:
            direct = _resolve_nasa_asset(item.get("href"), "image")
        width, height = 1920, 1280
        # NASA preview metadata omits pixel dimensions; mark nominal and verify on download.
    else:
        direct = _resolve_nasa_asset(item.get("href"), "video")
        width, height = 1920, 1080
    if not direct or not _is_https_url(direct):
        return None
    host = (urllib.parse.urlparse(direct).hostname or "").casefold()
    if host not in {"images-assets.nasa.gov", "images-api.nasa.gov"}:
        return None
    return BackgroundCandidate(
        asset_id=f"nasa-{nasa_id[:48]}",
        provider="nasa",
        provider_asset_id=nasa_id,
        media_kind=request.media_kind,
        query=request.query,
        listing_url=f"https://images.nasa.gov/details/{urllib.parse.quote(nasa_id)}",
        creator=str(meta.get("center") or "NASA")[:120],
        creator_url="",
        license_name="NASA Public Domain (no implied endorsement)",
        license_url="https://www.nasa.gov/nasa-brand-center/images-and-media/",
        width=width,
        height=height,
        duration_seconds=None,
        tags=tags,
        download_url=direct,
        title=title,
        source_name="NASA Image & Video Library",
        attribution=f"NASA / {meta.get('center') or 'NASA'} (public domain; verify no endorsement)",
        thumbnail_url=preview_url,
        creative_concept=request.query,
        technical={"dimensions_estimated_from_metadata": True, "description_excerpt": desc[:160]},
    )


def _resolve_nasa_asset(manifest_url: object, kind: str) -> str:
    if not isinstance(manifest_url, str) or not _is_https_url(manifest_url):
        return ""
    host = (urllib.parse.urlparse(manifest_url).hostname or "").casefold()
    if host != "images-assets.nasa.gov":
        return ""
    try:
        req = urllib.request.Request(manifest_url, headers={"User-Agent": _UA}, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            urls = json.loads(resp.read(200_000))
    except Exception:
        return ""
    if not isinstance(urls, list):
        return ""
    https_urls = [u for u in urls if isinstance(u, str) and u.startswith("https://")]
    if kind == "video":
        for suffix in ("~orig.mp4", "~large.mp4", "~medium.mp4", ".mp4"):
            for u in https_urls:
                if u.casefold().endswith(suffix) and "mobile" not in u.casefold():
                    return u
        return ""
    for suffix in ("~orig.jpg", "~large.jpg", "~orig.png", "~medium.jpg"):
        for u in https_urls:
            if u.casefold().endswith(suffix):
                return u
    return ""


class InternetArchiveProvider:
    """No-key Internet Archive video search strictly filtered to PD/CC0/CC BY/CC BY-SA."""

    name = "archive"
    search_url = "https://archive.org/advancedsearch.php"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root

    def available(self) -> bool:
        return True

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if request.media_kind != "video":
            raise ValueError("Internet Archive adapter is configured for video search only.")
        clean_terms = " ".join(re.findall(r"[A-Za-z0-9]{3,}", request.query)[:3])
        if not clean_terms:
            return ProviderPage(self.name, (), 0, request.page, request.per_page, {})
        query = (
            f"mediatype:movies AND ({clean_terms}) AND "
            "(licenseurl:*publicdomain* OR licenseurl:*cc0* OR "
            "licenseurl:*licenses/by/* OR licenseurl:*licenses/by-sa/*)"
        )
        params = urllib.parse.urlencode(
            {
                "q": query,
                "fl[]": ["identifier", "title", "creator", "licenseurl", "description"],
                "rows": str(min(12, request.per_page)),
                "page": str(request.page),
                "output": "json",
                "sort[]": "downloads desc" if request.order == "popular" else "addeddate desc",
            },
            doseq=True,
        )
        req = urllib.request.Request(
            f"{self.search_url}?{params}",
            headers={"Accept": "application/json", "User-Agent": _UA},
            method="GET",
        )
        payload, headers = _fetch_json(
            req, self.name, self.timeout_seconds, self.max_response_bytes
        )
        resp_obj = payload.get("response") if isinstance(payload, dict) else None
        docs = resp_obj.get("docs", []) if isinstance(resp_obj, dict) else []
        total = int(resp_obj.get("numFound", 0)) if isinstance(resp_obj, dict) else 0
        candidates: list[BackgroundCandidate] = []
        for doc in docs:
            if not isinstance(doc, dict):
                continue
            cand = _normalize_archive_doc(doc, request)
            if cand is not None:
                candidates.append(cand)
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=total,
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


def _normalize_archive_doc(
    doc: dict[str, object], request: BackgroundSearch
) -> BackgroundCandidate | None:
    ident = str(doc.get("identifier") or "").strip()
    title = str(doc.get("title") or "").strip()
    lic_url = str(doc.get("licenseurl") or "").strip()
    lic_cf = lic_url.casefold()
    if not ident or not title or not lic_url:
        return None
    if _ARCHIVE_REJECT_TITLE.search(title):
        return None
    if any(bad in lic_cf for bad in ("-nc", "-nd", "by-nc", "by-nd", "noncommercial", "noderiv")):
        return None
    if not any(ok in lic_cf for ok in ("publicdomain", "cc0", "licenses/by/", "licenses/by-sa/")):
        return None
    # Fetch item metadata to obtain a real HTTPS MP4 URL & dimensions (bounded timeout).
    meta_url = f"https://archive.org/metadata/{urllib.parse.quote(ident)}"
    try:
        req = urllib.request.Request(meta_url, headers={"User-Agent": _UA}, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            meta = json.loads(resp.read(500_000))
    except Exception:
        return None
    files = meta.get("files") if isinstance(meta, dict) else None
    if not isinstance(files, list):
        return None
    chosen = None
    for f in files:
        if not isinstance(f, dict):
            continue
        name = str(f.get("name") or "")
        if not name.casefold().endswith(".mp4"):
            continue
        w = int(f["width"]) if str(f.get("width", "")).isdigit() else 0
        h = int(f["height"]) if str(f.get("height", "")).isdigit() else 0
        sz = int(f["size"]) if str(f.get("size", "")).isdigit() else 0
        if sz <= 0 or sz > 45 * 1024 * 1024:
            continue
        dur = _positive_float(_to_float(f.get("length")))
        if dur and (dur < 3 or dur > 120):
            continue
        if w >= 720 and h >= 720:
            chosen = (name, w, h, sz, dur)
            break
    if chosen is None:
        return None
    fname, w, h, sz, dur = chosen
    direct = f"https://archive.org/download/{urllib.parse.quote(ident)}/{urllib.parse.quote(fname)}"
    creator_raw = doc.get("creator")
    creator = (
        ", ".join(str(x) for x in creator_raw)[:120]
        if isinstance(creator_raw, list)
        else str(creator_raw or "Unknown creator")[:120]
    )
    lic_name = (
        "CC0 Public Domain"
        if "cc0" in lic_cf or "publicdomain" in lic_cf
        else "CC BY-SA"
        if "by-sa" in lic_cf
        else "CC BY"
    )
    tags = tuple(
        dict.fromkeys(
            tok.casefold() for tok in re.findall(r"[A-Za-z]{3,}", f"{title} {request.query}")
        )
    )[:25]
    return BackgroundCandidate(
        asset_id=f"archive-{ident[:48]}",
        provider="archive",
        provider_asset_id=ident,
        media_kind="video",
        query=request.query,
        listing_url=f"https://archive.org/details/{urllib.parse.quote(ident)}",
        creator=creator,
        creator_url="",
        license_name=lic_name,
        license_url=lic_url.replace("http://", "https://"),
        width=w,
        height=h,
        duration_seconds=dur,
        tags=tags,
        download_url=direct,
        title=title[:240],
        source_name="Internet Archive",
        attribution=f"{creator} — {lic_name} via Internet Archive",
        source_bytes=sz,
        creative_concept=request.query,
    )


class CoverrProvider:
    """Coverr API video search (free tier: 50 req/hr, no credit card, requires COVERR_API_KEY)."""

    name = "coverr"
    api_root = "https://api.coverr.co"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path, api_key: str | None = None) -> None:
        self.project_root = project_root
        self._api_key = api_key or load_local_api_key(project_root, "COVERR_API_KEY")

    def available(self) -> bool:
        return bool(self._api_key)

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if not self._api_key:
            raise ValueError("COVERR_API_KEY is not configured in .env.local.")
        if request.media_kind != "video":
            raise ValueError("Coverr provider is configured for video search only.")
        words = [w for w in re.findall(r"[A-Za-z0-9]{3,}", request.query)]
        # Coverr matches 1-2 word queries far more reliably than long phrases.
        concise = " ".join(words[:2]) if len(words) > 2 else request.query
        query_attempts = [concise]
        if len(words) >= 2 and words[0].casefold() != concise.casefold():
            query_attempts.append(words[0])
        hits: list[object] = []
        headers: dict[str, str] = {}
        total_results = 0
        for q_try in query_attempts:
            params = urllib.parse.urlencode(
                {
                    "query": q_try,
                    "page": str(request.page),
                    "page_size": str(min(25, max(request.per_page, 15))),
                    "urls": "true",
                    "sort": "popular" if request.order == "popular" else "newest",
                }
            )
            req = urllib.request.Request(
                f"{self.api_root}/videos?{params}",
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                    "User-Agent": _UA,
                },
                method="GET",
            )
            payload, headers = _fetch_json(
                req, self.name, self.timeout_seconds, self.max_response_bytes
            )
            raw_hits = payload.get("hits", []) if isinstance(payload, dict) else []
            total_results = int(payload.get("total", len(raw_hits)))
            if isinstance(raw_hits, list) and raw_hits:
                hits = raw_hits
                break
        candidates: list[BackgroundCandidate] = []
        for hit in hits:
            if not isinstance(hit, dict):
                continue
            # Skip sponsored partner media and AI-generated clips.
            if (
                hit.get("is_premium") is True
                or hit.get("partner")
                or hit.get("is_ai_generated") is True
            ):
                continue
            vid = str(hit.get("id") or "").strip()
            urls = hit.get("urls") if isinstance(hit.get("urls"), dict) else {}
            mp4 = str(urls.get("mp4_download") or urls.get("mp4") or "")
            if not vid or not _is_https_url(mp4):
                continue
            w = _positive_int(hit.get("max_width")) or 1920
            h = _positive_int(hit.get("max_height")) or 1080
            is_vert = bool(hit.get("is_vertical")) or str(hit.get("aspect_ratio") or "") == "9:16"
            # Coverr mp4_download serves 1080p: keep native vertical clips so we never upscale.
            if request.orientation == "vertical" and not is_vert and "1080p.mp4" in mp4:
                continue
            if is_vert and w > h:
                w, h = h, w
            title = str(hit.get("title") or vid)[:240]
            dur = _positive_float(_to_float(hit.get("duration")))
            tags_raw = hit.get("tags") if isinstance(hit.get("tags"), list) else []
            tags = tuple(str(t).strip().casefold() for t in tags_raw if str(t).strip())[:25]
            likes = _positive_int(hit.get("likes")) or 0
            downloads = _positive_int(hit.get("downloads")) or 0
            views = _positive_int(hit.get("views")) or 0
            candidates.append(
                BackgroundCandidate(
                    asset_id=f"coverr-{vid}",
                    provider="coverr",
                    provider_asset_id=vid,
                    media_kind="video",
                    query=request.query,
                    listing_url=f"https://coverr.co/videos/{urllib.parse.quote(vid)}",
                    creator=str(hit.get("author") or "Coverr")[:120],
                    creator_url="",
                    license_name="Coverr Free License (app-level credit required)",
                    license_url="https://coverr.co/license",
                    width=w,
                    height=h,
                    duration_seconds=dur,
                    tags=tags,
                    download_url=mp4,
                    title=title,
                    source_name="Coverr",
                    attribution="Videos by Coverr (https://coverr.co)",
                    thumbnail_url=str(hit.get("thumbnail") or ""),
                    creative_concept=request.query,
                    technical={
                        "is_vertical": is_vert,
                        "aspect_ratio": str(hit.get("aspect_ratio") or ""),
                        "likes": likes,
                        "downloads": downloads,
                        "views": views,
                        "d2v_ratio": _to_float(hit.get("d2v_ratio")),
                        "is_ai_generated": False,
                    },
                )
            )
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=total_results,
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


class UnsplashProvider:
    """Unsplash API photo search (free demo: 50 req/hr, requires UNSPLASH_ACCESS_KEY).

    Terms compliance: records photographer attribution + `download_location` tracking endpoint;
    ephemeral fetch only (must NOT build a permanent mirror/stock library).
    """

    name = "unsplash"
    api_root = "https://api.unsplash.com"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path, api_key: str | None = None) -> None:
        self.project_root = project_root
        self._api_key = api_key or load_local_api_key(project_root, "UNSPLASH_ACCESS_KEY")

    def available(self) -> bool:
        return bool(self._api_key)

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if not self._api_key:
            raise ValueError("UNSPLASH_ACCESS_KEY is not configured in .env.local.")
        if request.media_kind != "photo":
            raise ValueError("Unsplash provider is configured for photo search only.")
        params = {
            "query": request.query,
            "page": str(request.page),
            "per_page": str(min(20, request.per_page)),
            "content_filter": "high",
        }
        if request.orientation == "vertical":
            params["orientation"] = "portrait"
        elif request.orientation == "horizontal":
            params["orientation"] = "landscape"
        req = urllib.request.Request(
            f"{self.api_root}/search/photos?{urllib.parse.urlencode(params)}",
            headers={
                "Accept": "application/json",
                "Accept-Version": "v1",
                "Authorization": f"Client-ID {self._api_key}",
                "User-Agent": _UA,
            },
            method="GET",
        )
        payload, headers = _fetch_json(
            req, self.name, self.timeout_seconds, self.max_response_bytes
        )
        results = payload.get("results", []) if isinstance(payload, dict) else []
        candidates: list[BackgroundCandidate] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            pid = str(item.get("id") or "").strip()
            urls = item.get("urls") if isinstance(item.get("urls"), dict) else {}
            links = item.get("links") if isinstance(item.get("links"), dict) else {}
            user = item.get("user") if isinstance(item.get("user"), dict) else {}
            w = _positive_int(item.get("width")) or 0
            h = _positive_int(item.get("height")) or 0
            direct = str(urls.get("regular") or urls.get("full") or "")
            if urls.get("raw") and w > 0 and h > 0:
                # Guarantee >=1080x1980 effective 9:16 crop for 3:4, 4:5, 2:3 & landscape shots.
                min_w_for_9x16 = max(1600, int(1980 * (w / h)) + 1)
                target_w = min(w, max(1600, min(3840, min_w_for_9x16)))
                direct = f"{urls['raw']}&w={target_w}&q=88&fm=jpg"
            listing = str(links.get("html") or "")
            if not pid or not _is_https_url(direct) or not _is_https_url(listing) or not w or not h:
                continue
            creator = str(user.get("name") or user.get("username") or "Unknown creator")[:120]
            creator_url = str((user.get("links") or {}).get("html") or "")
            if creator_url:
                creator_url += "?utm_source=ReelStudio&utm_medium=referral"
            dl_loc = str(links.get("download_location") or "")
            alt = str(item.get("alt_description") or item.get("description") or "")[:240]
            tags = tuple(
                dict.fromkeys(
                    tok.casefold() for tok in re.findall(r"[A-Za-z]{3,}", f"{alt} {request.query}")
                )
            )[:25]
            candidates.append(
                BackgroundCandidate(
                    asset_id=f"unsplash-{pid}",
                    provider="unsplash",
                    provider_asset_id=pid,
                    media_kind="photo",
                    query=request.query,
                    listing_url=f"{listing}?utm_source=ReelStudio&utm_medium=referral",
                    creator=creator,
                    creator_url=creator_url,
                    license_name="Unsplash License (attribution + hotlink/tracking required)",
                    license_url="https://unsplash.com/license",
                    width=w,
                    height=h,
                    duration_seconds=None,
                    tags=tags,
                    download_url=direct,
                    title=alt,
                    source_name="Unsplash",
                    attribution=f"Photo by {creator} on Unsplash",
                    thumbnail_url=str(urls.get("small") or ""),
                    creative_concept=request.query,
                    technical={
                        "unsplash_download_location": dl_loc,
                        "ephemeral_only": True,
                        "likes": _positive_int(item.get("likes")) or 0,
                        "color": str(item.get("color") or ""),
                    },
                )
            )
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=int(payload.get("total", len(candidates))),
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


class PexelsProvider:
    """Pexels API photo & video adapter (key issuance paused; requires PEXELS_API_KEY)."""

    name = "pexels"
    api_root = "https://api.pexels.com"
    timeout_seconds = 20
    max_response_bytes = 4_000_000

    def __init__(self, project_root: Path, api_key: str | None = None) -> None:
        self.project_root = project_root
        self._api_key = api_key or load_local_api_key(project_root, "PEXELS_API_KEY")

    def available(self) -> bool:
        return bool(self._api_key)

    def search(self, request: BackgroundSearch) -> ProviderPage:
        if not self._api_key:
            raise ValueError("PEXELS_API_KEY is not configured in .env.local.")
        if request.media_kind == "video":
            endpoint = f"{self.api_root}/v1/videos/search"
        else:
            endpoint = f"{self.api_root}/v1/search"
        params = {
            "query": request.query,
            "page": str(request.page),
            "per_page": str(min(20, request.per_page)),
        }
        if request.orientation == "vertical":
            params["orientation"] = "portrait"
        elif request.orientation == "horizontal":
            params["orientation"] = "landscape"
        req = urllib.request.Request(
            f"{endpoint}?{urllib.parse.urlencode(params)}",
            headers={
                "Accept": "application/json",
                "Authorization": self._api_key,
                "User-Agent": _UA,
            },
            method="GET",
        )
        payload, headers = _fetch_json(
            req, self.name, self.timeout_seconds, self.max_response_bytes
        )
        items = (
            (
                payload.get("videos", [])
                if request.media_kind == "video"
                else payload.get("photos", [])
            )
            if isinstance(payload, dict)
            else []
        )
        candidates: list[BackgroundCandidate] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            pid = item.get("id")
            listing = str(item.get("url") or "")
            if pid is None or not _is_https_url(listing):
                continue
            if request.media_kind == "photo":
                src = item.get("src") if isinstance(item.get("src"), dict) else {}
                direct = str(src.get("large2x") or src.get("original") or src.get("large") or "")
                w, h = _positive_int(item.get("width")) or 0, _positive_int(item.get("height")) or 0
                dur = None
                creator = str(item.get("photographer") or "Unknown creator")[:120]
                creator_url = str(item.get("photographer_url") or "")
                title = str(item.get("alt") or "")[:240]
            else:
                vfiles = (
                    item.get("video_files") if isinstance(item.get("video_files"), list) else []
                )
                mp4s = [
                    vf
                    for vf in vfiles
                    if isinstance(vf, dict)
                    and str(vf.get("file_type") or "") == "video/mp4"
                    and _positive_int(vf.get("width"))
                    and _positive_int(vf.get("height"))
                    and _is_https_url(str(vf.get("link") or ""))
                ]
                if not mp4s:
                    continue
                chosen = max(mp4s, key=lambda v: int(v["width"]) * int(v["height"]))
                direct = str(chosen["link"])
                w, h = int(chosen["width"]), int(chosen["height"])
                dur = _positive_float(_to_float(item.get("duration")))
                user = item.get("user") if isinstance(item.get("user"), dict) else {}
                creator = str(user.get("name") or "Unknown creator")[:120]
                creator_url = str(user.get("url") or "")
                title = request.query
            if not direct or not _is_https_url(direct) or not w or not h:
                continue
            tags = tuple(
                dict.fromkeys(
                    tok.casefold()
                    for tok in re.findall(r"[A-Za-z]{3,}", f"{title} {request.query}")
                )
            )[:25]
            candidates.append(
                BackgroundCandidate(
                    asset_id=f"pexels-{pid}",
                    provider="pexels",
                    provider_asset_id=str(pid),
                    media_kind=request.media_kind,
                    query=request.query,
                    listing_url=listing,
                    creator=creator,
                    creator_url=creator_url,
                    license_name="Pexels License (attribution appreciated)",
                    license_url="https://www.pexels.com/license/",
                    width=w,
                    height=h,
                    duration_seconds=dur,
                    tags=tags,
                    download_url=direct,
                    title=title,
                    source_name="Pexels",
                    attribution=f"{creator} via Pexels",
                    creative_concept=request.query,
                )
            )
        return ProviderPage(
            provider=self.name,
            candidates=tuple(candidates),
            total_results=int(payload.get("total_results", len(candidates))),
            page=request.page,
            per_page=request.per_page,
            rate_limit=headers,
        )


def _fetch_json(
    req: urllib.request.Request, provider: str, timeout: int, max_bytes: int
) -> tuple[dict[str, object], dict[str, str]]:
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(max_bytes + 1)
            headers = _rate_headers(resp.headers.items())
    except urllib.error.HTTPError as exc:
        rate_headers = _rate_headers(exc.headers.items())
        wait = _retry_delay(rate_headers, exc.code)
        raise ProviderRequestError(
            f"{provider.title()} API returned HTTP {exc.code}.",
            status=exc.code,
            cooldown_seconds=wait,
            rate_headers=rate_headers,
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ProviderRequestError(
            f"{provider.title()} API request failed due to network or TLS error."
        ) from None
    if len(body) > max_bytes:
        raise ProviderRequestError(f"{provider.title()} response exceeded size limit.")
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ProviderRequestError(f"{provider.title()} returned invalid JSON.") from None
    if not isinstance(payload, dict):
        raise ProviderRequestError(f"{provider.title()} returned unexpected response shape.")
    return payload, headers


def _to_float(value: object) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
