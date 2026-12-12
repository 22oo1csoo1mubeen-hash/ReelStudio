from dataclasses import dataclass
from pathlib import Path

IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp"})
VIDEO_SUFFIXES = frozenset({".mp4", ".mov", ".webm", ".mkv"})


@dataclass(frozen=True)
class DiscoveredMedia:
    path: Path
    relative_path: str
    media_type: str


@dataclass(frozen=True)
class DiscoveryResult:
    media: tuple[DiscoveredMedia, ...]
    unsupported: tuple[str, ...]


@dataclass(frozen=True)
class ScanIssue:
    relative_path: str
    message: str


@dataclass(frozen=True)
class ScanSummary:
    discovered_count: int
    unique_count: int
    duplicate_count: int
    new_count: int
    unchanged_count: int
    modified_count: int
    failed_count: int
    unsupported: tuple[str, ...]
    issues: tuple[ScanIssue, ...]
