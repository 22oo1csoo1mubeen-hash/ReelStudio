"""Typed, evidence-aware records for music guidance (never audio assets)."""

from __future__ import annotations

import unicodedata
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urlparse

from reelstudio.direction.models import CreativeBrief

MusicEnergy = Literal["very_low", "low", "moderate", "lively", "high"]
TempoFeel = Literal["unhurried", "steady", "gentle_pulse", "playful", "driving"]
VoicePreference = Literal["instrumental", "soft_vocals", "lyrics_optional", "playful_vocals"]
EvidenceStatus = Literal["mood_search_direction", "verified_track", "owner_curated"]
SuitabilityStatus = Literal["unreviewed", "editorially_assessed", "owner_approved"]


def provider_failure_state(status_code: int | None) -> str:
    """Classify a source failure without displacing the local recommendation fallback."""
    if status_code is None:
        return "not_configured_or_unreachable; local_fallback_active"
    if status_code == 429:
        return "rate_limited; respect_retry_after; local_fallback_active"
    if status_code == 503:
        return "temporarily_unavailable; bounded_retry_then_fallback"
    if status_code in {401, 403}:
        return "authentication_or_access_denied; do_not_log_credentials; local_fallback_active"
    if not 200 <= status_code < 300:
        return "provider_error; local_fallback_active"
    return "provider_response_received"


def track_identity_status(
    title: str | None, artist: str | None, source_reference: str | None
) -> EvidenceStatus:
    """Only call a track verified when identity and provenance are all present."""
    if title and title.strip() and artist and artist.strip() and source_reference:
        parsed = urlparse(source_reference)
        if parsed.scheme == "https" and parsed.hostname == "music.apple.com":
            return "verified_track"
    return "mood_search_direction"


@dataclass(frozen=True)
class MusicTrack:
    """Verified catalog identity plus separately attributed editorial suitability tags."""

    track_id: str
    title: str
    artist: str
    version: str
    source_provider: str
    source_record_id: str
    source_url: str
    metadata_retrieved_at: str
    store_country: str
    album_title: str = ""
    store_genre: str | None = None
    track_language: str = "unknown"
    category_tags: tuple[str, ...] = ()
    mood_tags: tuple[str, ...] = ()
    energy: str = "unknown"
    tempo: str = "unknown"
    vocal_preference: str = "unknown"
    editorial_note: str = ""
    editorial_confidence: float = 0.0
    editorial_source: str = "unreviewed"
    editorial_reviewed_at: str | None = None
    owner_approved_at: str | None = None

    def __post_init__(self) -> None:
        if not all(
            value.strip()
            for value in (
                self.track_id,
                self.title,
                self.artist,
                self.source_provider,
                self.source_record_id,
                self.source_url,
                self.metadata_retrieved_at,
                self.store_country,
            )
        ):
            raise MusicValidationError(
                "Track identity requires title, artist and source provenance."
            )
        if not self.source_url.startswith("https://"):
            raise MusicValidationError("Track metadata source must use HTTPS.")
        if self.source_provider != "Apple iTunes Search API":
            raise MusicValidationError("Track source provider is not on the Phase 15 allowlist.")
        parsed_source = urlparse(self.source_url)
        if parsed_source.hostname != "music.apple.com" or not self.source_record_id.isdigit():
            raise MusicValidationError("Track source ID or Apple Store URL is invalid.")
        if self.track_id != f"apple-{self.store_country.casefold()}-{self.source_record_id}":
            raise MusicValidationError("Track ID does not match its verified Apple store ID.")
        if not 0 <= self.editorial_confidence <= 1:
            raise MusicValidationError("Editorial confidence must be between zero and one.")
        if self.energy not in {"unknown", "very_low", "low", "moderate", "lively", "high"}:
            raise MusicValidationError("Editorial energy label is unsupported.")
        if self.tempo not in {
            "unknown",
            "unhurried",
            "steady",
            "gentle_pulse",
            "playful",
            "driving",
        }:
            raise MusicValidationError("Editorial tempo label is unsupported.")
        if self.vocal_preference not in {
            "unknown",
            "instrumental",
            "soft_vocals",
            "lyrics_optional",
            "playful_vocals",
        }:
            raise MusicValidationError("Editorial vocal label is unsupported.")
        if self.editorial_source != "unreviewed" and not self.editorial_note.strip():
            raise MusicValidationError("Editorial suitability tags need a rationale.")
        if len(self.editorial_note) > 400:
            raise MusicValidationError("Editorial rationale must be 400 characters or fewer.")
        if any(not tag.strip() or len(tag) > 48 for tag in (*self.category_tags, *self.mood_tags)):
            raise MusicValidationError(
                "Editorial category and mood labels must be 1–48 characters."
            )
        if not 0 <= len(self.title) <= 240 or not 0 < len(self.artist) <= 240:
            raise MusicValidationError("Track title or artist is outside supported bounds.")
        if any(value in self.source_url.casefold() for value in ("preview", "artwork")):
            raise MusicValidationError("Promotional audio and artwork URLs are not accepted.")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @property
    def curated(self) -> bool:
        return bool(
            self.editorial_source == "ReelStudio editorial"
            and self.category_tags
            and self.mood_tags
            and self.editorial_note.strip()
        )


class MusicValidationError(ValueError):
    """Raised when music guidance input or stored data is invalid."""


def is_latin_text(text: str) -> bool:
    return all(
        not character.isalpha() or "LATIN" in unicodedata.name(character, "") for character in text
    )


@dataclass(frozen=True)
class MusicContext:
    context_id: str
    text: str
    category: str
    language: Literal["English", "Hindi", "Hinglish"]
    emotional_tone: str
    secondary_categories: tuple[str, ...] = ()
    script: str = "Latin"
    writing_format: str = ""
    reading_time_seconds: int = 5
    background_type: str = "unknown"
    background_motion: str = "unknown"
    visual_atmosphere: str = "natural"
    duration_seconds: int = 15
    source_kind: Literal["candidate", "brief", "evaluation"] = "evaluation"

    def __post_init__(self) -> None:
        if not self.context_id.strip() or not self.text.strip():
            raise MusicValidationError("Music context needs an ID and non-empty text.")
        if self.language not in {"English", "Hindi", "Hinglish"}:
            raise MusicValidationError("Music context language is unsupported.")
        if self.script.casefold() == "latin" and not is_latin_text(self.text):
            raise MusicValidationError("Text marked Latin contains non-Latin letters.")
        if self.script.casefold() != "latin" and not (
            self.source_kind == "candidate"
            and self.language == "Hindi"
            and self.script.casefold() == "devanagari"
        ):
            raise MusicValidationError(
                "New creative briefs and evaluation text must use Latin script; "
                "only unchanged historical Hindi candidates may retain Devanagari."
            )
        if not 1 <= self.reading_time_seconds <= 60 or not 5 <= self.duration_seconds <= 180:
            raise MusicValidationError(
                "Reading and Reel duration values are outside supported bounds."
            )

    @classmethod
    def from_candidate(cls, item: dict[str, object]) -> MusicContext:
        return cls(
            context_id=str(item["candidate_id"]),
            text=str(item["display_text"]),
            category=str(item.get("primary_category", "life")),
            secondary_categories=tuple(
                str(value) for value in item.get("secondary_categories", [])
            ),
            language=str(item.get("language", "English")),  # type: ignore[arg-type]
            emotional_tone=str(item.get("emotional_tone", "reflective")),
            script=str(item.get("script", "Latin")),
            writing_format=str(item.get("format", "")),
            reading_time_seconds=int(item.get("reading_time_seconds", 5)),
            source_kind="candidate",
        )

    @classmethod
    def from_brief(cls, brief: CreativeBrief) -> MusicContext:
        content = brief.content
        background = brief.background
        playback = brief.playback
        return cls(
            context_id=content.candidate_id,
            text=content.display_text,
            category=content.category,
            secondary_categories=tuple(getattr(content, "secondary_categories", ())),
            language=content.language,  # type: ignore[arg-type]
            emotional_tone=content.emotional_tone,
            script=content.script,
            writing_format=content.writing_format,
            reading_time_seconds=content.reading_time_seconds,
            background_type=background.mode,
            background_motion=playback.photo_motion,
            visual_atmosphere=background.atmosphere,
            duration_seconds=playback.duration_seconds,
            source_kind="brief",
        )


@dataclass(frozen=True)
class OwnerMusicPreferences:
    preferred_moods: tuple[str, ...] = ()
    preferred_voice: str | None = None
    avoid_styles: tuple[str, ...] = ()
    favorites: tuple[dict[str, str], ...] = ()


@dataclass(frozen=True)
class MusicOption:
    option_id: str
    rank: int
    title: str
    status: EvidenceStatus
    suitability_status: SuitabilityStatus
    track_title: str | None
    artist_name: str | None
    track_version: str | None
    metadata_source_id: str | None
    metadata_source: str | None
    metadata_retrieved_at: str | None
    official_source: str | None
    mood: str
    energy: MusicEnergy
    tempo: TempoFeel
    vocal_preference: VoicePreference
    content_language_fit: str
    background_fit: str
    search_terms: tuple[str, ...]
    evidence_source: str
    evidence_timestamp: str | None
    trend_status: str
    availability_status: str
    licensing_note: str
    rationale: str
    confidence: float
    score_factors: dict[str, float]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass(frozen=True)
class MusicRecommendation:
    recommendation_id: str
    context_id: str
    created_at: str
    options: tuple[MusicOption, ...]
    provider_status: str
    source_limitations: tuple[str, ...]
    manual_verification_required: bool = True

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
