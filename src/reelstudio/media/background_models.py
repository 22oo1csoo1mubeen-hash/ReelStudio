"""Provider-independent records for background discovery."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

MediaKind = Literal["photo", "video"]


class BackgroundError(RuntimeError):
    """A safe, user-facing discovery or asset-library error."""


@dataclass(frozen=True)
class BackgroundBrief:
    category: str = ""
    emotional_tone: str = ""
    concept: str = ""
    subject: str = ""
    language: str = "English"
    text: str = ""
    media_kind: MediaKind | Literal["mixed"] = "mixed"
    visual_constraints: tuple[str, ...] = ()
    essential_subjects: tuple[str, ...] = ()
    aesthetic_preferences: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("category", "emotional_tone", "concept", "subject", "language", "text"):
            if len(getattr(self, name)) > (500 if name in {"concept", "subject", "text"} else 96):
                raise ValueError(f"{name} is too long for a background brief.")
        if self.media_kind not in {"photo", "video", "mixed"}:
            raise ValueError("media_kind must be photo, video, or mixed.")
        if len(self.visual_constraints) > 8 or any(
            len(item) > 96 for item in self.visual_constraints
        ):
            raise ValueError("At most eight visual constraints of 96 characters are accepted.")
        if len(self.essential_subjects) > 6 or any(
            not item.strip() or len(item) > 96 for item in self.essential_subjects
        ):
            raise ValueError(
                "At most six non-empty essential subject phrases of 96 characters are accepted."
            )
        if len(self.aesthetic_preferences) > 8 or any(
            len(item) > 96 for item in self.aesthetic_preferences
        ):
            raise ValueError("At most eight aesthetic preferences of 96 characters are accepted.")


@dataclass(frozen=True)
class BackgroundSearch:
    query: str
    media_kind: MediaKind
    page: int = 1
    per_page: int = 20
    orientation: Literal["vertical", "horizontal", "all"] = "vertical"
    order: Literal["popular", "latest"] = "popular"

    def __post_init__(self) -> None:
        if not self.query.strip() or len(self.query) > 100:
            raise ValueError("Search query must contain 1–100 characters.")
        if self.media_kind not in {"photo", "video"}:
            raise ValueError("media_kind must be photo or video.")
        if self.order not in {"popular", "latest"}:
            raise ValueError("order must be popular or latest.")
        if not 1 <= self.page <= 50 or not 3 <= self.per_page <= 50:
            raise ValueError("Pagination exceeds conservative provider bounds.")


@dataclass(frozen=True)
class BackgroundCandidate:
    asset_id: str
    provider: str
    provider_asset_id: str
    media_kind: MediaKind
    query: str
    listing_url: str
    creator: str
    creator_url: str
    license_name: str
    license_url: str
    width: int
    height: int
    duration_seconds: float | None
    tags: tuple[str, ...]
    download_url: str = field(repr=False)
    title: str = ""
    source_name: str = ""
    source_category: str = ""
    attribution: str = ""
    creative_concept: str = ""
    category: str = ""
    emotional_tone: str = ""
    thumbnail_url: str = ""
    source_bytes: int | None = None
    file_path: str | None = None
    sha256: str | None = None
    retrieved_at: str = field(
        default_factory=lambda: datetime.now(UTC).isoformat(timespec="seconds")
    )
    downloaded_at: str | None = None
    suitability_score: float = 0.0
    suitability_reasons: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    technical: dict[str, object] = field(default_factory=dict)
    review_status: Literal["discovered", "downloaded", "accepted", "rejected"] = "discovered"

    @property
    def effective_portrait_height(self) -> int:
        if self.width <= 0 or self.height <= 0:
            return 0
        if self.height >= self.width:
            return self.height
        return round(self.width * 16 / 9)

    @property
    def production_eligible(self) -> bool:
        license_ok = bool(self.license_name and self.license_url and self.listing_url)
        if self.provider == "openverse":
            license_ok = license_ok and self.license_name.startswith(("CC0 ", "CC BY "))
            if self.license_name.startswith("CC BY "):
                license_ok = license_ok and self.creator != "Unknown creator"
        return (
            self.review_status == "accepted"
            and bool(self.sha256)
            and bool(self.file_path and Path(self.file_path).is_file())
            and self.technical.get("valid") is True
            and license_ok
        )

    def to_dict(self, *, include_download_url: bool = False) -> dict[str, object]:
        payload = asdict(self)
        if not include_download_url:
            payload.pop("download_url", None)
        return payload

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> BackgroundCandidate:
        data = dict(value)
        for key in ("tags", "suitability_reasons", "warnings"):
            data[key] = tuple(data.get(key, ()))
        return cls(**data)  # type: ignore[arg-type]
