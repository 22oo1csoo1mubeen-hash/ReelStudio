"""Validated source evidence and research-run contracts."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

SourceType = Literal[
    "search_interest",
    "adjacent_short_form_api",
    "creator_editorial",
    "cultural_editorial",
    "manual_research",
    "direct_instagram_evidence",
]
Relevance = Literal["relevant", "possible", "unrelated", "query_match_only", "unknown"]


class ResearchError(ValueError):
    """Raised when research configuration or evidence is invalid."""


@dataclass(frozen=True)
class ResearchQuery:
    category: str
    language: str
    region: str
    window: str
    text: str
    format_hint: str | None = None
    source_id: str | None = None

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (self.category, self.language, self.region, self.window, self.text)
        ):
            raise ResearchError("Research query fields must be non-empty.")
        if self.window not in {"24h", "7d", "30d", "historical"}:
            raise ResearchError("Research window must be 24h, 7d, 30d or historical.")
        if len(self.text) > 220:
            raise ResearchError("Research query exceeds the configured public-query limit.")


@dataclass(frozen=True)
class PopularityMetric:
    provider: str
    name: str
    value: str
    meaning: str
    observed_at: str

    def __post_init__(self) -> None:
        if not all((self.provider, self.name, self.value, self.meaning, self.observed_at)):
            raise ResearchError("Popularity evidence requires provider, value, meaning and time.")


@dataclass(frozen=True)
class ResearchEvidence:
    evidence_id: str
    provider: str
    source_type: SourceType
    source_url: str
    source_item_id: str
    title: str
    summary: str | None
    published_at: str | None
    retrieved_at: str
    observed_at: str | None
    region: str | None
    language: str | None
    topic: str | None
    content_format: str | None
    themes: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    popularity_metrics: tuple[PopularityMetric, ...] = ()
    evidence_kind: str = "source_metadata"
    observations: tuple[str, ...] = ()
    relevance: Relevance = "unknown"
    relevance_basis: str = "Not established from available metadata."
    limitations: tuple[str, ...] = ()
    expires_at: str | None = None
    query_text: str | None = None
    script: str | None = None
    presentation: str | None = None

    def __post_init__(self) -> None:
        if not all(
            (self.evidence_id, self.provider, self.source_url, self.source_item_id, self.title)
        ):
            raise ResearchError("Research evidence requires source provenance and a title.")
        if self.summary is not None and len(self.summary) > 400:
            raise ResearchError("Stored publisher summaries are limited to 400 characters.")
        for value in (self.published_at, self.retrieved_at, self.observed_at, self.expires_at):
            if value is not None:
                _utc_datetime(value)
        if self.relevance not in {
            "relevant",
            "possible",
            "unrelated",
            "query_match_only",
            "unknown",
        }:
            raise ResearchError("Unsupported relevance classification.")

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> ResearchEvidence:
        value: Any = json.loads(text)
        if not isinstance(value, dict):
            raise ResearchError("Evidence must be a JSON object.")
        value["themes"] = tuple(value.get("themes", ()))
        value["categories"] = tuple(value.get("categories", ()))
        value["observations"] = tuple(value.get("observations", ()))
        value["limitations"] = tuple(value.get("limitations", ()))
        value["popularity_metrics"] = tuple(
            PopularityMetric(**item) for item in value.get("popularity_metrics", ())
        )
        return cls(**value)


@dataclass(frozen=True)
class SourceItem:
    provider: str
    source_type: SourceType
    source_url: str
    source_item_id: str
    title: str
    summary: str | None = None
    published_at: str | None = None
    observed_at: str | None = None
    region: str | None = None
    language: str | None = None
    topic: str | None = None
    content_format: str | None = None
    themes: tuple[str, ...] = ()
    categories: tuple[str, ...] = ()
    popularity_metrics: tuple[PopularityMetric, ...] = ()
    evidence_kind: str = "source_metadata"
    observations: tuple[str, ...] = ()
    relevance: Relevance = "unknown"
    relevance_basis: str = "Not established from available metadata."
    limitations: tuple[str, ...] = ()
    query_text: str | None = None
    script: str | None = None
    presentation: str | None = None


@dataclass(frozen=True)
class FetchResult:
    items: tuple[SourceItem, ...]
    etag: str | None = None
    last_modified: str | None = None
    not_modified: bool = False
    request_count: int = 1
    errors: tuple[dict[str, str], ...] = ()


@dataclass
class ResearchRunSummary:
    run_id: str
    started_at: str
    completed_at: str
    status: Literal["complete", "partial", "failed"]
    providers: dict[str, dict[str, Any]] = field(default_factory=dict)
    query_count: int = 0
    items_received: int = 0
    evidence_saved: int = 0
    duplicate_count: int = 0
    relevant_count: int = 0
    filtered_unrelated_count: int = 0
    errors: list[dict[str, str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _utc_datetime(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ResearchError("Research timestamps must be ISO-8601.") from exc
    if parsed.tzinfo is None:
        raise ResearchError("Research timestamps must include a timezone.")
    return parsed.astimezone(UTC)
