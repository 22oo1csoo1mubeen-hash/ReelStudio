"""Typed requests and candidate records for original multilingual writing."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Literal

Language = Literal["English", "Hindi", "Hinglish"]
OutputScript = Literal["Latin"]


class ContentValidationError(ValueError):
    """Raised when a content request or returned candidate is malformed."""


@dataclass(frozen=True)
class ContentRequest:
    language: Language | None = None
    category: str | None = None
    emotional_tone: str | None = None
    format: str | None = None
    count: int = 5
    minimum_words: int | None = None
    maximum_words: int | None = None
    creative_guidance: str | None = None
    trend_context: str | None = None
    research_formats: tuple[str, ...] = ()
    research_topics: tuple[str, ...] = ()
    research_trend_notes: tuple[str, ...] = ()
    output_script: OutputScript = "Latin"

    def __post_init__(self) -> None:
        if self.language not in {None, "English", "Hindi", "Hinglish"}:
            raise ContentValidationError("Language must be English, Hindi, Hinglish, or automatic.")
        if self.output_script != "Latin":
            raise ContentValidationError("Production Reel text must use Latin script.")
        if not 1 <= self.count <= 18:
            raise ContentValidationError("Candidate count must be between 1 and 18.")
        if self.minimum_words is not None and self.minimum_words < 1:
            raise ContentValidationError("minimum_words must be positive.")
        if self.maximum_words is not None and self.maximum_words < 1:
            raise ContentValidationError("maximum_words must be positive.")
        if (
            self.minimum_words is not None
            and self.maximum_words is not None
            and self.minimum_words > self.maximum_words
        ):
            raise ContentValidationError("minimum_words cannot exceed maximum_words.")
        for value in (self.category, self.emotional_tone, self.format):
            if value is not None and (not value.strip() or len(value) > 64):
                raise ContentValidationError("Category, tone, and format must be 1–64 characters.")
        for value in (self.creative_guidance, self.trend_context):
            if value is not None and len(value) > 500:
                raise ContentValidationError(
                    "Optional creative context is limited to 500 characters."
                )
        for values in (self.research_formats, self.research_topics, self.research_trend_notes):
            if len(values) > 6 or any(not item.strip() or len(item) > 96 for item in values):
                raise ContentValidationError(
                    "Research context accepts up to six non-empty items of at most 96 characters."
                )
        if (
            sum(
                len(item)
                for values in (
                    self.research_formats,
                    self.research_topics,
                    self.research_trend_notes,
                )
                for item in values
            )
            > 900
        ):
            raise ContentValidationError("Combined research context is limited to 900 characters.")


@dataclass(frozen=True)
class ContentCandidate:
    candidate_id: str
    display_text: str
    language: Language
    script: str
    primary_category: str
    secondary_categories: tuple[str, ...]
    emotional_tone: str
    format: str
    creative_intent: str
    audience_hint: str
    reading_time_seconds: int
    knowledge_context: tuple[dict[str, object], ...]
    provider: str
    model: str
    prompt_version: str
    generated_at: str
    validation_status: str
    warnings: tuple[str, ...] = ()
    run_id: str = ""
    presentation: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class CandidateCheck:
    accepted: bool
    warnings: tuple[str, ...] = field(default_factory=tuple)
    rejection_reasons: tuple[str, ...] = field(default_factory=tuple)


def now_utc() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")
