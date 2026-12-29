"""Bounded, host-allowlisted download and technical validation of selected candidates."""

from __future__ import annotations

import hashlib
import ipaddress
import os
import subprocess
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps

from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.media.background_models import BackgroundCandidate, BackgroundError
from reelstudio.media.background_providers import _rate_headers, _retry_delay
from reelstudio.media.background_settings import load_background_settings
from reelstudio.rendering.tools import MediaToolError, resolve_media_tools
from reelstudio.rendering.video import MovingVideoError, inspect_video

DOWNLOAD_TIMEOUT_SECONDS = 90


class BackgroundProviderError(BackgroundError):
    """Provider-side download failure with safe status and cooldown metadata."""

    def __init__(self, message: str, *, status: int, cooldown_seconds: int = 0) -> None:
        self.status = status
        self.cooldown_seconds = cooldown_seconds
        super().__init__(message)


class _PixabayRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _validate_pixabay_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _OpenverseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _validate_openverse_media_url(newurl)
        old_host = urllib.parse.urlparse(req.full_url).hostname
        new_host = urllib.parse.urlparse(newurl).hostname
        if not old_host or new_host != old_host:
            raise BackgroundError("Openverse media redirects must stay on the original HTTPS host.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _WikimediaRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        _validate_wikimedia_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_TRUSTED_PROVIDERS = {
    "pixabay",
    "openverse",
    "wikimedia",
    "nasa",
    "archive",
    "coverr",
    "unsplash",
    "pexels",
}


class _AllowlistRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, validator) -> None:  # type: ignore[no-untyped-def]
        self._validator = validator

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        self._validator(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download_candidate(
    project_root: Path,
    candidate: BackgroundCandidate,
    *,
    library: BackgroundLibrary | None = None,
    reject_near_duplicates: bool = False,
) -> BackgroundCandidate:
    if candidate.provider not in _TRUSTED_PROVIDERS:
        raise BackgroundError(f"No trusted downloader is configured for {candidate.provider}.")
    if candidate.provider == "pixabay":
        _validate_pixabay_url(candidate.download_url)
        redirect_handler: urllib.request.HTTPRedirectHandler = _PixabayRedirect()
    elif candidate.provider == "wikimedia":
        _validate_wikimedia_url(candidate.download_url)
        redirect_handler = _WikimediaRedirect()
    elif candidate.provider == "nasa":
        _validate_host_suffix(candidate.download_url, ("images-assets.nasa.gov",), "NASA")
        redirect_handler = _AllowlistRedirect(
            lambda u: _validate_host_suffix(u, ("images-assets.nasa.gov",), "NASA")
        )
    elif candidate.provider == "archive":
        _validate_host_suffix(candidate.download_url, ("archive.org",), "Internet Archive")
        redirect_handler = _AllowlistRedirect(
            lambda u: _validate_host_suffix(u, ("archive.org",), "Internet Archive")
        )
    elif candidate.provider == "coverr":
        _validate_host_suffix(candidate.download_url, ("coverr.co",), "Coverr")
        redirect_handler = _AllowlistRedirect(
            lambda u: _validate_host_suffix(u, ("coverr.co",), "Coverr")
        )
    elif candidate.provider == "unsplash":
        _validate_host_suffix(candidate.download_url, ("images.unsplash.com",), "Unsplash")
        redirect_handler = _AllowlistRedirect(
            lambda u: _validate_host_suffix(u, ("images.unsplash.com",), "Unsplash")
        )
    elif candidate.provider == "pexels":
        _validate_host_suffix(
            candidate.download_url, ("images.pexels.com", "videos.pexels.com"), "Pexels"
        )
        redirect_handler = _AllowlistRedirect(
            lambda u: _validate_host_suffix(u, ("images.pexels.com", "videos.pexels.com"), "Pexels")
        )
    else:
        _validate_openverse_media_url(candidate.download_url)
        if not candidate.license_name.startswith(("CC0 ", "CC BY ")):
            raise BackgroundError(
                "Openverse candidate does not carry an approved CC0 or CC BY license."
            )
        if candidate.license_name.startswith("CC BY ") and candidate.creator == "Unknown creator":
            raise BackgroundError("CC BY candidate is missing creator attribution metadata.")
        redirect_handler = _OpenverseRedirect()
    settings = load_background_settings(project_root)
    max_bytes = (
        settings.photo_max_mb * 1024 * 1024
        if candidate.media_kind == "photo"
        else settings.video_max_mb * 1024 * 1024
    )
    root = (
        project_root
        / "assets"
        / "backgrounds"
        / candidate.provider
        / ("photos" if candidate.media_kind == "photo" else "videos")
    )
    root.mkdir(parents=True, exist_ok=True)
    library_root = root.parent.parent
    current_bytes = sum(path.stat().st_size for path in library_root.rglob("*") if path.is_file())
    library_limit = settings.library_max_mb * 1024 * 1024
    max_bytes = min(max_bytes, library_limit - current_bytes)
    if max_bytes <= 0:
        raise BackgroundError(
            f"The configured {settings.library_max_mb} MB local background-library "
            "limit has been reached."
        )
    final_path: Path | None = None
    if candidate.media_kind == "video":
        url_path = urllib.parse.urlparse(candidate.download_url).path.casefold()
        temporary_suffix = ".part.webm" if url_path.endswith(".webm") else ".part.mp4"
    else:
        temporary_suffix = ".part"
    temp_path = root / f".{candidate.asset_id}-{uuid.uuid4().hex}{temporary_suffix}"
    opener = urllib.request.build_opener(redirect_handler)
    user_agent = (
        "ReelStudio/0.1 (local-first creative workbench; https://commons.wikimedia.org)"
        if candidate.provider == "wikimedia"
        else "ReelStudio/0.1 local-background-discovery"
    )
    request = urllib.request.Request(
        candidate.download_url,
        headers={
            "User-Agent": user_agent,
            "Accept": "image/*,video/mp4,*/*",
        },
    )
    try:
        with opener.open(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response:
            content_length = response.headers.get("Content-Length")
            if content_length and content_length.isdigit() and int(content_length) > max_bytes:
                raise BackgroundError(
                    f"Provider file exceeds the {max_bytes // (1024 * 1024)} MB limit."
                )
            digest = hashlib.sha256()
            written = 0
            with temp_path.open("xb") as output:
                written = _copy_bounded(response, output, digest, max_bytes)
            if written == 0:
                raise BackgroundError("Provider returned an empty media file.")
            actual_type = response.headers.get_content_type().casefold()
        hexdigest = digest.hexdigest()
        existing = next(
            (
                item
                for item in (library or BackgroundLibrary(project_root)).list()
                if item.sha256 == hexdigest
            ),
            None,
        )
        if existing and existing.file_path and Path(existing.file_path).is_file():
            temp_path.unlink(missing_ok=True)
            if library:
                library.clear_rejections(candidate.asset_id)
            return replace(
                existing,
                warnings=tuple(
                    dict.fromkeys(
                        (*existing.warnings, "Exact duplicate file; reused existing local asset.")
                    )
                ),
            )
        if candidate.media_kind == "photo":
            extension, technical, warnings = _validate_photo(
                temp_path,
                actual_type,
                min_width=settings.minimum_portrait_width,
                min_height=settings.minimum_portrait_height,
            )
            _require_crop_resolution(
                technical,
                settings.minimum_portrait_width,
                settings.minimum_portrait_height,
            )
            warnings = (
                *warnings,
                *_near_duplicate_warnings(technical, library or BackgroundLibrary(project_root)),
            )
        else:
            extension, technical, warnings = _validate_video(
                temp_path,
                actual_type,
                max_duration=settings.max_video_seconds,
                min_width=settings.minimum_portrait_width,
                min_height=settings.minimum_portrait_height,
            )
            _require_crop_resolution(
                technical,
                settings.minimum_portrait_width,
                settings.minimum_portrait_height,
            )
        # Compute multi-signal visual fingerprint & check against BackgroundMemory before admitting.
        visual_fp = None
        visual_props = None
        try:
            from reelstudio.media.background_memory import BackgroundMemory
            from reelstudio.media.background_similarity import (
                analyze_video_properties,
                analyze_visual_properties,
                fingerprint_media,
            )

            visual_fp = fingerprint_media(
                temp_path,
                candidate.media_kind,
                duration_seconds=(
                    float(technical.get("duration_seconds"))
                    if technical.get("duration_seconds")
                    else candidate.duration_seconds
                ),
            )
            if candidate.media_kind == "photo":
                with Image.open(temp_path) as probe_img:
                    visual_props = analyze_visual_properties(probe_img).to_dict()
            else:
                vp, mi = analyze_video_properties(
                    temp_path,
                    duration_seconds=float(technical.get("duration_seconds") or 0) or None,
                )
                visual_props = {**vp.to_dict(), "motion_intensity": round(mi, 4)}
            memory = BackgroundMemory(project_root, cooldown_reels=settings.cooldown_reels)
            matches = memory.find_visual_matches(visual_fp)
            dup_match = next(
                (
                    m
                    for m in matches
                    if m.similarity.classification in {"exact_duplicate", "near_duplicate"}
                    and m.asset_id != candidate.asset_id
                ),
                None,
            )
            if dup_match is not None:
                if reject_near_duplicates:
                    temp_path.unlink(missing_ok=True)
                    target_lib = library or BackgroundLibrary(project_root)
                    target_lib.record_rejection(
                        candidate.asset_id,
                        candidate.query,
                        f"Visual {dup_match.similarity.classification} of {dup_match.asset_id}: "
                        f"{dup_match.similarity.reason}",
                    )
                    raise BackgroundError(
                        f"Rejected visual {dup_match.similarity.classification} of "
                        f"{dup_match.asset_id}: {dup_match.similarity.reason}"
                    )
                warnings = (
                    *warnings,
                    f"Visual {dup_match.similarity.classification} of {dup_match.asset_id}: "
                    f"{dup_match.similarity.reason}",
                )
        except BackgroundError:
            raise
        except Exception:
            pass
        final_path = root / f"{candidate.asset_id}{extension}"
        if final_path.exists():
            final_path = root / f"{candidate.asset_id}-{hexdigest[:10]}{extension}"
        os.replace(temp_path, final_path)
        updated = replace(
            candidate,
            file_path=str(final_path.resolve()),
            sha256=hexdigest,
            source_bytes=written,
            downloaded_at=datetime.now(UTC).isoformat(timespec="seconds"),
            width=int(technical.get("width", candidate.width)),
            height=int(technical.get("height", candidate.height)),
            technical={**technical, "valid": True, "license_review_required": True},
            warnings=tuple(dict.fromkeys((*candidate.warnings, *warnings))),
            review_status="downloaded",
        )
        target_library = library or BackgroundLibrary(project_root)
        target_library.save_candidates([updated])
        target_library.clear_rejections(updated.asset_id)
        if visual_fp is not None:
            try:
                from reelstudio.media.background_memory import BackgroundMemory

                BackgroundMemory(
                    project_root, cooldown_reels=settings.cooldown_reels
                ).register_family(
                    asset_id=updated.asset_id,
                    provider=updated.provider,
                    provider_asset_id=updated.provider_asset_id,
                    source_url=updated.listing_url,
                    creator=updated.creator,
                    media_kind=updated.media_kind,
                    sha256=updated.sha256,
                    fingerprint=visual_fp,
                    properties=visual_props,
                )
            except Exception:
                pass
        if candidate.provider == "unsplash":
            _ping_unsplash_download(project_root, candidate)
        return updated
    except BackgroundError:
        raise
    except urllib.error.HTTPError as exc:
        rate_headers = _rate_headers(exc.headers.items())
        cooldown = _retry_delay(rate_headers, exc.code)
        target_library = library or BackgroundLibrary(project_root)
        target_library.record_provider_event(
            provider=candidate.provider,
            request_kind=f"download:{candidate.media_kind}",
            query=candidate.query,
            status=exc.code,
            rate_headers=rate_headers,
            message=(
                f"{candidate.provider.title()} media download returned HTTP {exc.code}; "
                f"cooldown={cooldown}s."
            ),
        )
        if cooldown:
            target_library.set_cooldown(candidate.provider, cooldown, "media download HTTP 429")
        suffix = f"; wait about {cooldown}s" if cooldown else ""
        raise BackgroundProviderError(
            f"{candidate.provider.title()} asset download returned HTTP {exc.code}{suffix}.",
            status=exc.code,
            cooldown_seconds=cooldown,
        ) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise BackgroundError(
            f"Media download or local write failed: {type(exc).__name__}."
        ) from None
    finally:
        temp_path.unlink(missing_ok=True)
        if final_path is not None and not final_path.exists():
            final_path = None


def _copy_bounded(source: BinaryIO, target: BinaryIO, digest, max_bytes: int) -> int:  # type: ignore[no-untyped-def]
    written = 0
    for chunk in iter(lambda: source.read(64 * 1024), b""):
        written += len(chunk)
        if written > max_bytes:
            raise BackgroundError(
                f"Provider file exceeded the {max_bytes // (1024 * 1024)} MB limit."
            )
        digest.update(chunk)
        target.write(chunk)
    return written


def _validate_photo(
    path: Path,
    content_type: str,
    *,
    min_width: int = 1080,
    min_height: int = 1920,
) -> tuple[str, dict[str, object], tuple[str, ...]]:
    try:
        with Image.open(path) as image:
            fmt = (image.format or "").upper()
            image.verify()
        with Image.open(path) as image:
            oriented = ImageOps.exif_transpose(image)
            oriented.load()
            width, height = oriented.size
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise BackgroundError(
            f"Downloaded photo is corrupt or unsupported ({type(exc).__name__})."
        ) from None
    extensions = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}
    if fmt not in extensions:
        raise BackgroundError(f"Downloaded photo format {fmt or content_type!r} is unsupported.")
    crop_width = min(width, int(height * 9 / 16))
    crop_height = min(height, int(width * 16 / 9))
    warnings = (
        (
            f"9:16 crop retains about {crop_width}x{crop_height}; "
            "renderer output requires upscaling.",
        )
        if crop_width < min_width or crop_height < min_height
        else ()
    )
    return (
        extensions[fmt],
        {
            "format": fmt,
            "width": width,
            "height": height,
            "orientation": "portrait"
            if height > width
            else "landscape"
            if width > height
            else "square",
            "exif_orientation_applied_for_measurement": True,
            "portrait_crop_width": crop_width,
            "portrait_crop_height": crop_height,
            "perceptual_hash": _average_hash(oriented),
            "sharpness_assessment": "not_measured",
        },
        warnings,
    )


def _validate_video(
    path: Path,
    content_type: str,
    *,
    max_duration: int = 120,
    min_width: int = 1080,
    min_height: int = 1920,
) -> tuple[str, dict[str, object], tuple[str, ...]]:
    if content_type not in {"video/mp4", "video/webm", "application/octet-stream"}:
        raise BackgroundError(f"Downloaded video content type {content_type!r} is not MP4 or WebM.")
    extension = (
        ".webm" if content_type == "video/webm" or path.suffix.lower() == ".webm" else ".mp4"
    )
    try:
        tools = resolve_media_tools()
        metadata = inspect_video(path, tools)
    except (MovingVideoError, MediaToolError, OSError) as exc:
        detail = str(exc).replace(str(path), "<downloaded-file>")[:300]
        raise BackgroundError(
            f"Downloaded video failed FFprobe validation ({type(exc).__name__}): {detail}"
        ) from None
    stream = metadata["streams"][0]
    width, height = int(stream["width"]), int(stream["height"])
    duration = float(metadata["duration_seconds"] or 0)
    if duration <= 0 or duration > max_duration:
        raise BackgroundError(
            f"Downloaded video duration is outside the allowed 0–{max_duration} second range."
        )
    if stream.get("is_hdr") or stream.get("color_transfer") in {"smpte2084", "arib-std-b67"}:
        raise BackgroundError(
            "HDR footage is unsupported by the current renderer and was rejected."
        )
    color = stream.get("color_space")
    if color not in {None, "unknown", "bt709"}:
        raise BackgroundError("Explicit non-BT.709 footage is unsupported by the current renderer.")
    try:
        decode = subprocess.run(
            [
                str(tools.ffmpeg),
                "-hide_banner",
                "-nostdin",
                "-v",
                "error",
                "-xerror",
                "-i",
                str(path),
                "-map",
                "0:v:0",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=max(45, min(180, int(duration * 3))),
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise BackgroundError("Full FFmpeg video decode exceeded its bounded timeout.") from None
    if decode.returncode:
        raise BackgroundError("Downloaded video failed complete FFmpeg decode validation.")
    crop_width = min(width, int(height * 9 / 16))
    crop_height = min(height, int(width * 16 / 9))
    warnings = []
    if crop_width < min_width or crop_height < min_height:
        warnings.append(
            f"9:16 crop retains about {crop_width}x{crop_height}; "
            "renderer output requires upscaling."
        )
    if stream.get("color_transfer") in {None, "unknown"}:
        warnings.append("Missing transfer metadata; renderer assumes SDR/BT.709 as documented.")
    return (
        extension,
        {
            "container": metadata.get("container"),
            "codec": stream.get("codec"),
            "pixel_format": stream.get("pixel_format"),
            "width": width,
            "height": height,
            "duration_seconds": duration,
            "frame_rate": stream.get("average_frame_rate"),
            "rotation": stream.get("rotation", 0),
            "sample_aspect_ratio": stream.get("sample_aspect_ratio"),
            "color_space": stream.get("color_space"),
            "color_transfer": stream.get("color_transfer"),
            "full_decode": True,
            "portrait_crop_width": crop_width,
            "portrait_crop_height": crop_height,
        },
        tuple(warnings),
    )


def _validate_pixabay_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in {"pixabay.com", "cdn.pixabay.com"}:
        raise BackgroundError("Provider media URL is outside the Pixabay HTTPS allowlist.")


def _validate_wikimedia_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https" or (parsed.hostname or "").casefold() not in {
        "upload.wikimedia.org",
        "commons.wikimedia.org",
    }:
        raise BackgroundError("Provider media URL is outside the Wikimedia HTTPS allowlist.")


def _validate_host_suffix(url: str, suffixes: tuple[str, ...], label: str) -> None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not host or parsed.username is not None:
        raise BackgroundError(f"Provider media URL is outside the {label} HTTPS allowlist.")
    if not any(host == s or host.endswith(f".{s}") for s in suffixes):
        raise BackgroundError(f"Provider media URL is outside the {label} HTTPS allowlist.")


def _ping_unsplash_download(project_root: Path, candidate: BackgroundCandidate) -> None:
    """Unsplash API requires triggering download_location when a photo is selected/downloaded."""
    dl_loc = str((candidate.technical or {}).get("unsplash_download_location") or "")
    if not dl_loc or not dl_loc.startswith("https://api.unsplash.com/"):
        return
    from reelstudio.media.background_providers import load_local_api_key

    key = load_local_api_key(project_root, "UNSPLASH_ACCESS_KEY")
    if not key:
        return
    try:
        req = urllib.request.Request(
            dl_loc,
            headers={"Authorization": f"Client-ID {key}", "User-Agent": "ReelStudio/0.1"},
            method="GET",
        )
        urllib.request.urlopen(req, timeout=8).close()
    except Exception:
        pass


def _validate_openverse_media_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").casefold()
    if parsed.scheme != "https" or not host or parsed.username is not None:
        raise BackgroundError("Openverse media URL must be a credential-free HTTPS URL.")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise BackgroundError("Openverse media URL uses a local-only host.")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return
    if not address.is_global:
        raise BackgroundError("Openverse media URL must use a public HTTPS host.")


def _require_crop_resolution(technical: dict[str, object], min_width: int, min_height: int) -> None:
    width = int(technical.get("portrait_crop_width", 0))
    height = int(technical.get("portrait_crop_height", 0))
    if width < min_width or height < min_height:
        raise BackgroundError(
            f"Effective 9:16 crop {width}x{height} is below the configured "
            f"{min_width}x{min_height} minimum; the source would need upscaling."
        )


def _average_hash(image: Image.Image) -> str:
    sample = ImageOps.exif_transpose(image).convert("L").resize((8, 8), Image.Resampling.LANCZOS)
    pixels = list(sample.tobytes())
    average = sum(pixels) / len(pixels)
    value = sum((1 << index) for index, pixel in enumerate(pixels) if pixel >= average)
    return f"{value:016x}"


def _near_duplicate_warnings(
    technical: dict[str, object], library: BackgroundLibrary
) -> tuple[str, ...]:
    current = technical.get("perceptual_hash")
    if not isinstance(current, str):
        return ()
    try:
        current_value = int(current, 16)
    except ValueError:
        return ()
    for existing in library.list(media_kind="photo"):
        other = existing.technical.get("perceptual_hash")
        if not isinstance(other, str):
            continue
        try:
            distance = (current_value ^ int(other, 16)).bit_count()
        except ValueError:
            continue
        if distance <= 5:
            return (
                f"Possible near-duplicate of {existing.asset_id} "
                f"(perceptual-hash distance {distance}/64).",
            )
    return ()
