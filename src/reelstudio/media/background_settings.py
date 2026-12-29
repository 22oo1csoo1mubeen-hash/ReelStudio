"""Validated conservative settings for background searches, uniqueness and local storage."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

MIN_COOLDOWN_REELS = 70
DEFAULT_COOLDOWN_REELS = 100
DEFAULT_PROVIDERS = (
    "pixabay",
    "wikimedia",
    "nasa",
    "archive",
    "openverse",
    "coverr",
    "unsplash",
    "pexels",
)


class BackgroundSettingsError(ValueError):
    """Raised when background discovery or cooldown limits are missing or unsafe."""


@dataclass(frozen=True)
class BackgroundSettings:
    provider: str
    search_cache_hours: int
    minimum_request_interval_seconds: float
    per_query_limit: int
    photo_max_mb: int
    video_max_mb: int
    library_max_mb: int
    max_video_seconds: int
    minimum_portrait_width: int
    minimum_portrait_height: int
    providers: tuple[str, ...] = DEFAULT_PROVIDERS
    cooldown_reels: int = DEFAULT_COOLDOWN_REELS
    allow_reuse_after_cooldown: bool = False
    fresh_discovery_primary: bool = True
    auto_discover_enabled: bool = True
    min_unused_photos: int = 12
    min_unused_videos: int = 12
    max_search_requests_per_run: int = 10
    max_downloads_per_run: int = 6
    creative_transform_enabled: bool = True
    quarantine_legacy_gallery: bool = True
    prune_unused_cache_days: int = 14
    approved_reels_max_mb: int = 5000
    auto_cleanup_consumed_raw: bool = True


def load_background_settings(project_root: Path) -> BackgroundSettings:
    path = project_root / "config" / "backgrounds.yaml"
    try:
        data: Any = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise BackgroundSettingsError("Background settings could not be read.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("download"), dict):
        raise BackgroundSettingsError("Background settings must be a mapping with download limits.")
    download = data["download"]
    raw_providers = data.get("providers")
    if raw_providers is None:
        providers = DEFAULT_PROVIDERS
    elif (
        isinstance(raw_providers, list)
        and raw_providers
        and all(isinstance(item, str) and item.strip() for item in raw_providers)
    ):
        providers = tuple(dict.fromkeys(item.strip().casefold() for item in raw_providers))
    else:
        raise BackgroundSettingsError("providers must be a non-empty list of provider names.")
    cooldown = _integer(
        data,
        "cooldown_reels",
        MIN_COOLDOWN_REELS,
        1000,
        default=DEFAULT_COOLDOWN_REELS,
    )
    values = {
        "provider": _string(data, "provider"),
        "providers": providers,
        "search_cache_hours": _integer(data, "search_cache_hours", 1, 168),
        "minimum_request_interval_seconds": _number(
            data, "minimum_request_interval_seconds", 0.2, 60.0
        ),
        "per_query_limit": _integer(data, "per_query_limit", 3, 50),
        "cooldown_reels": cooldown,
        "allow_reuse_after_cooldown": _bool(data, "allow_reuse_after_cooldown", False),
        "fresh_discovery_primary": _bool(data, "fresh_discovery_primary", True),
        "auto_discover_enabled": _bool(data, "auto_discover_enabled", True),
        "min_unused_photos": _integer(data, "min_unused_photos", 0, 200, default=12),
        "min_unused_videos": _integer(data, "min_unused_videos", 0, 200, default=12),
        "max_search_requests_per_run": _integer(
            data, "max_search_requests_per_run", 0, 30, default=10
        ),
        "max_downloads_per_run": _integer(data, "max_downloads_per_run", 0, 30, default=6),
        "creative_transform_enabled": _bool(data, "creative_transform_enabled", True),
        "quarantine_legacy_gallery": _bool(data, "quarantine_legacy_gallery", True),
        "prune_unused_cache_days": _integer(data, "prune_unused_cache_days", 1, 365, default=14),
        "photo_max_mb": _integer(download, "photo_max_mb", 1, 100),
        "video_max_mb": _integer(download, "video_max_mb", 1, 200),
        "library_max_mb": _integer(download, "library_max_mb", 10, 50000),
        "approved_reels_max_mb": _integer(
            download, "approved_reels_max_mb", 100, 50000, default=5000
        ),
        "auto_cleanup_consumed_raw": _bool(download, "auto_cleanup_consumed_raw", True),
        "max_video_seconds": _integer(download, "max_video_seconds", 1, 600),
        "minimum_portrait_width": _integer(download, "minimum_portrait_width", 360, 4320),
        "minimum_portrait_height": _integer(download, "minimum_portrait_height", 640, 7680),
    }
    return BackgroundSettings(**values)


def _string(value: dict[str, Any], key: str) -> str:
    result = value.get(key)
    if not isinstance(result, str) or not result.strip():
        raise BackgroundSettingsError(f"{key} must be a non-empty string.")
    return result.strip().casefold()


def _integer(
    value: dict[str, Any],
    key: str,
    minimum: int,
    maximum: int,
    *,
    default: int | None = None,
) -> int:
    if key not in value and default is not None:
        return default
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, int) or not minimum <= result <= maximum:
        raise BackgroundSettingsError(f"{key} must be an integer from {minimum} to {maximum}.")
    return result


def _number(value: dict[str, Any], key: str, minimum: float, maximum: float) -> float:
    result = value.get(key)
    if isinstance(result, bool) or not isinstance(result, (int, float)):
        raise BackgroundSettingsError(f"{key} must be numeric.")
    if not minimum <= float(result) <= maximum:
        raise BackgroundSettingsError(f"{key} must be from {minimum:g} to {maximum:g}.")
    return float(result)


def _bool(value: dict[str, Any], key: str, default: bool) -> bool:
    if key not in value:
        return default
    result = value.get(key)
    if not isinstance(result, bool):
        raise BackgroundSettingsError(f"{key} must be true or false.")
    return result
