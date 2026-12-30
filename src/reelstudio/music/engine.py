"""Local creative-fit ranking and explicit no-evidence fallback."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from uuid import uuid4

from reelstudio.music.models import (
    MusicContext,
    MusicOption,
    MusicRecommendation,
    MusicTrack,
    OwnerMusicPreferences,
    utc_now,
)


@dataclass(frozen=True)
class MusicWeights:
    emotional: float = 0.30
    visual: float = 0.20
    reading: float = 0.18
    language: float = 0.12
    energy: float = 0.12
    owner_preference: float = 0.08


@dataclass(frozen=True)
class Direction:
    name: str
    mood: str
    energy: str
    tempo: str
    voice: str
    query: tuple[str, ...]
    emotion_fit: float


_CATEGORY_DIRECTIONS: dict[str, tuple[Direction, ...]] = {
    "love": (
        Direction(
            "Warm close-up",
            "warm, intimate and gently affectionate",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("soft acoustic romantic", "warm intimate love song"),
            0.96,
        ),
        Direction(
            "Dreamy instrumental",
            "tender and spacious, with a quiet sense of closeness",
            "very_low",
            "unhurried",
            "instrumental",
            ("dreamy romantic instrumental", "gentle piano love mood"),
            0.88,
        ),
        Direction(
            "Light conversational",
            "easygoing, fond and naturally hopeful",
            "moderate",
            "steady",
            "lyrics_optional",
            ("light Hindi acoustic romance", "warm mellow love music"),
            0.78,
        ),
    ),
    "romance": (
        Direction(
            "Warm close-up",
            "warm and quietly expressive",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("soft acoustic romance", "intimate warm love music"),
            0.95,
        ),
        Direction(
            "Dreamy instrumental",
            "soft-focus and emotionally open",
            "very_low",
            "unhurried",
            "instrumental",
            ("dreamy romantic instrumental", "gentle piano romance"),
            0.87,
        ),
        Direction(
            "Bright affection",
            "light, sincere and gently uplifting",
            "moderate",
            "steady",
            "lyrics_optional",
            ("mellow uplifting romantic", "soft Hindi love song mood"),
            0.79,
        ),
    ),
    "heartbreak": (
        Direction(
            "Restrained reflection",
            "melancholic but composed, with room to breathe",
            "low",
            "unhurried",
            "instrumental",
            ("restrained melancholy piano", "reflective soft acoustic"),
            0.96,
        ),
        Direction(
            "Human voice, held back",
            "sad and intimate without becoming theatrical",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("gentle Hindi heartbreak acoustic", "restrained sad vocals"),
            0.88,
        ),
        Direction(
            "Late-night ambient",
            "hushed, distant and reflective",
            "very_low",
            "unhurried",
            "instrumental",
            ("quiet late night ambient", "soft emotional instrumental"),
            0.82,
        ),
    ),
    "sadness": (
        Direction(
            "Quiet reflection",
            "softly melancholic and grounded",
            "low",
            "unhurried",
            "instrumental",
            ("quiet reflective piano", "soft melancholy instrumental"),
            0.94,
        ),
        Direction(
            "Gentle vocal",
            "personal and vulnerable without dramatic peaks",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("gentle sad acoustic vocals", "restrained emotional song"),
            0.85,
        ),
        Direction(
            "Airy atmosphere",
            "still and spacious",
            "very_low",
            "unhurried",
            "instrumental",
            ("airy reflective ambient", "calm emotional instrumental"),
            0.80,
        ),
    ),
    "nostalgia": (
        Direction(
            "Warm memory",
            "wistful with a warm, familiar glow",
            "low",
            "steady",
            "soft_vocals",
            ("warm nostalgic acoustic", "soft retro memory mood"),
            0.95,
        ),
        Direction(
            "Cinematic recollection",
            "dreamy and gently expansive",
            "moderate",
            "gentle_pulse",
            "instrumental",
            ("dreamy nostalgic cinematic instrumental", "soft memory music"),
            0.88,
        ),
        Direction(
            "Playful throwback",
            "fond and lightly buoyant",
            "moderate",
            "steady",
            "lyrics_optional",
            ("light nostalgic Hindi music", "warm playful throwback sound"),
            0.78,
        ),
    ),
    "friendship": (
        Direction(
            "Shared warmth",
            "affectionate, relaxed and easy to sit with",
            "moderate",
            "steady",
            "lyrics_optional",
            ("warm friendship acoustic", "easygoing friends song mood"),
            0.94,
        ),
        Direction(
            "Memory lane",
            "fond and lightly nostalgic",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("nostalgic friendship song", "warm Hindi friends music"),
            0.87,
        ),
        Direction(
            "Candid lift",
            "playful and bright without overpowering the moment",
            "lively",
            "playful",
            "playful_vocals",
            ("light playful friendship music", "upbeat easygoing friends"),
            0.80,
        ),
    ),
    "humor": (
        Direction(
            "Dry wink",
            "light, cheeky and understated",
            "moderate",
            "steady",
            "instrumental",
            ("playful light instrumental", "quirky understated comedy music"),
            0.94,
        ),
        Direction(
            "Bouncy group energy",
            "friendly, rhythmic and a little mischievous",
            "lively",
            "playful",
            "playful_vocals",
            ("playful Hindi comedy song mood", "bouncy friends music"),
            0.88,
        ),
        Direction(
            "Deadpan contrast",
            "calm and deliberately unhurried for a dry payoff",
            "low",
            "unhurried",
            "instrumental",
            ("deadpan comic instrumental", "subtle quirky piano"),
            0.80,
        ),
    ),
    "motivation": (
        Direction(
            "Steady progress",
            "patiently hopeful, building without a grand triumph",
            "moderate",
            "steady",
            "instrumental",
            ("calm hopeful instrumental", "steady uplifting piano"),
            0.95,
        ),
        Direction(
            "Personal resolve",
            "grounded, sincere and quietly determined",
            "moderate",
            "gentle_pulse",
            "soft_vocals",
            ("gentle Hindi motivation acoustic", "reflective hopeful vocals"),
            0.88,
        ),
        Direction(
            "Small lift",
            "lightly energizing while keeping the words in front",
            "lively",
            "driving",
            "lyrics_optional",
            ("restrained uplifting cinematic", "gentle motivating rhythm"),
            0.78,
        ),
    ),
    "life": (
        Direction(
            "Clear-headed pause",
            "calm, observant and unforced",
            "low",
            "unhurried",
            "instrumental",
            ("reflective calm instrumental", "soft thoughtful piano"),
            0.94,
        ),
        Direction(
            "Warm perspective",
            "gently reassuring with human warmth",
            "moderate",
            "steady",
            "soft_vocals",
            ("warm reflective acoustic", "gentle life perspective music"),
            0.86,
        ),
        Direction(
            "Quiet forward motion",
            "thoughtful with a subtle upward movement",
            "moderate",
            "gentle_pulse",
            "instrumental",
            ("hopeful reflective cinematic", "soft steady instrumental"),
            0.80,
        ),
    ),
    "life lessons": (
        Direction(
            "Clear-headed pause",
            "thoughtful and measured",
            "low",
            "unhurried",
            "instrumental",
            ("reflective calm instrumental", "soft thoughtful music"),
            0.93,
        ),
        Direction(
            "Warm perspective",
            "quietly reassuring without sounding triumphant",
            "moderate",
            "steady",
            "soft_vocals",
            ("warm reflective acoustic", "gentle life lesson music"),
            0.87,
        ),
        Direction(
            "Forward motion",
            "subtly hopeful and grounded",
            "moderate",
            "gentle_pulse",
            "instrumental",
            ("hopeful reflective instrumental", "quiet cinematic uplift"),
            0.79,
        ),
    ),
    "pov": (
        Direction(
            "Scene-first",
            "subtle and present, leaving the moment in focus",
            "low",
            "steady",
            "instrumental",
            ("subtle scene setting instrumental", "soft understated reel music"),
            0.92,
        ),
        Direction(
            "Emotional reveal",
            "warm or tender, matching the reveal rather than the label",
            "moderate",
            "gentle_pulse",
            "soft_vocals",
            ("gentle emotional reveal music", "warm soft vocals"),
            0.86,
        ),
        Direction(
            "Comic reveal",
            "light and quick, with a small rhythmic lift",
            "lively",
            "playful",
            "playful_vocals",
            ("playful POV comedy music", "light comic rhythm"),
            0.82,
        ),
    ),
    "shayari": (
        Direction(
            "Words in front",
            "delicate and spacious, giving the line room",
            "very_low",
            "unhurried",
            "instrumental",
            ("delicate Hindi poetry instrumental", "soft piano shayari mood"),
            0.96,
        ),
        Direction(
            "Intimate voice",
            "tender and close without theatrical intensity",
            "low",
            "gentle_pulse",
            "soft_vocals",
            ("gentle romantic Hindi acoustic", "intimate soft vocals"),
            0.85,
        ),
        Direction(
            "Dreamlike pause",
            "airy and lyrical with a restrained cinematic feel",
            "low",
            "unhurried",
            "instrumental",
            ("dreamy poetic instrumental", "soft atmospheric Hindi music"),
            0.81,
        ),
    ),
    "everyday relatability": (
        Direction(
            "Conversational",
            "familiar and relaxed",
            "moderate",
            "steady",
            "lyrics_optional",
            ("easygoing relatable acoustic", "warm everyday music"),
            0.91,
        ),
        Direction(
            "Gentle humour",
            "light and knowing without a forced punchline",
            "moderate",
            "playful",
            "instrumental",
            ("light playful everyday instrumental", "subtle relatable comedy"),
            0.85,
        ),
        Direction(
            "Reflective turn",
            "softly thoughtful after the familiar detail",
            "low",
            "gentle_pulse",
            "instrumental",
            ("gentle reflective everyday music", "warm thoughtful piano"),
            0.79,
        ),
    ),
}

_DEFAULT = _CATEGORY_DIRECTIONS["life"]


class MusicRecommendationEngine:
    def __init__(self, weights: MusicWeights | None = None) -> None:
        self.weights = weights or MusicWeights()

    def recommend(
        self,
        context: MusicContext,
        *,
        preferences: OwnerMusicPreferences | None = None,
        recent_styles: tuple[str, ...] = (),
        tracks: tuple[MusicTrack, ...] = (),
        recent_track_ids: tuple[str, ...] = (),
        recent_artist_names: tuple[str, ...] = (),
        historical_music_traits: dict[str, object] | None = None,
        feedback_preferences: dict[str, float] | None = None,
        allow_live_discovered: bool = False,
        trending_track_ids: frozenset[str] = frozenset(),
        recent_identity_keys: tuple[str, ...] = (),
        exclude_track_ids: frozenset[str] = frozenset(),
        exclude_identity_keys: frozenset[str] = frozenset(),
    ) -> MusicRecommendation:
        prefs = preferences or OwnerMusicPreferences()
        traits = historical_music_traits or {}
        category = context.category.casefold().strip()
        directions = _CATEGORY_DIRECTIONS.get(category, _DEFAULT)
        scored: list[tuple[float, int, Direction, dict[str, float]]] = []
        for index, direction in enumerate(directions):
            emotional = direction.emotion_fit
            visual = _visual_fit(context, direction)
            reading = _reading_fit(context, direction)
            language = _language_fit(context.language, direction)
            energy = _energy_fit(context, direction)
            preference = _preference_fit(prefs, direction)
            if traits:
                # Historical KB cues are optional weighted priors and never song identities.
                preference = min(1.0, preference + 0.05 * len(traits))
            factors = {
                "emotional_compatibility": round(emotional, 3),
                "background_atmosphere": round(visual, 3),
                "reading_pacing": round(reading, 3),
                "language_cultural_fit": round(language, 3),
                "energy_fit": round(energy, 3),
                "owner_preference": round(preference, 3),
            }
            score = sum(
                factors[key] * weight
                for key, weight in (
                    ("emotional_compatibility", self.weights.emotional),
                    ("background_atmosphere", self.weights.visual),
                    ("reading_pacing", self.weights.reading),
                    ("language_cultural_fit", self.weights.language),
                    ("energy_fit", self.weights.energy),
                    ("owner_preference", self.weights.owner_preference),
                )
            )
            if direction.name in recent_styles:
                score -= 0.08
            scored.append((score, index, direction, factors))
        scored.sort(key=lambda item: (-item[0], item[1]))
        matching_tracks = _rank_tracks(
            context,
            tracks,
            prefs,
            recent_track_ids,
            recent_artist_names,
            allow_live_discovered=allow_live_discovered,
            trending_track_ids=trending_track_ids,
            recent_identity_keys=recent_identity_keys,
            exclude_track_ids=exclude_track_ids,
            exclude_identity_keys=exclude_identity_keys,
        )
        learned = feedback_preferences or {}
        if learned:
            matching_tracks = [
                (
                    max(
                        -1.0,
                        min(
                            1.0,
                            score
                            + learned.get(
                                f"{track.title.casefold()}|{track.artist.casefold()}",
                                learned.get(
                                    track.title.casefold(),
                                    learned.get(f"artist:{track.artist.casefold()}", 0.0),
                                ),
                            ),
                        ),
                    ),
                    track,
                )
                for score, track in matching_tracks
            ]
            matching_tracks.sort(key=lambda item: (-item[0], item[1].title.casefold()))
        if matching_tracks:
            selected = _diverse_tracks(matching_tracks, limit=3)
            options = tuple(
                _track_option(context, track, score, rank)
                for rank, (score, track) in enumerate(selected, start=1)
            )
            options = tuple(
                replace(
                    option,
                    rationale=(
                        option.rationale + " Owner feedback provides a small, "
                        "evidence-supported ranking adjustment."
                    ),
                )
                if option.track_title
                and (
                    option.track_title.casefold() in learned
                    or f"artist:{(option.artist_name or '').casefold()}" in learned
                )
                else option
                for option in options
            )
            if allow_live_discovered and any(
                t.editorial_source == "live_ai_verified" for _, t in selected
            ):
                provider_status = (
                    "AI content-matched + live Apple iTunes verified; "
                    "check Instagram availability and rights manually"
                )
                limitations = (
                    "Tracks were curated specifically for this Reel's text, mood, and pacing, "
                    "then verified live against Apple iTunes Store metadata.",
                    "Instagram audio availability, trending status, and usage rights require "
                    "manual checks before posting.",
                )
            elif allow_live_discovered and any(
                t.editorial_source in {"live_discovery", "live_chart_trending"} for _, t in selected
            ):
                provider_status = (
                    "live trending charts + Apple iTunes discovery; "
                    "Instagram availability and rights require manual check"
                )
                limitations = (
                    "Tracks are freshly discovered from Apple Music RSS charts and/or iTunes "
                    "metadata search; tags are heuristic matches, not human acoustic reviews.",
                    "Chart trending reflects Apple Music/YouTube popularity, not guaranteed "
                    "Instagram Reels audio trends or availability.",
                    "Instagram availability and usage rights require account, region "
                    "and use-specific checks.",
                )
            else:
                provider_status = (
                    "offline verified metadata catalog; current popularity unavailable"
                )
                limitations = (
                    "Identity is verified against the Apple India Store metadata record; "
                    "editorial tags are subjective.",
                    "Popularity and Instagram trend status are unknown; "
                    "no current trend claim is made.",
                    "Instagram availability and usage rights require account, region "
                    "and use-specific checks.",
                )
        else:
            options = tuple(
                _option(context, direction, factors, score, rank, traits)
                for rank, (score, _, direction, factors) in enumerate(scored[:3], start=1)
            )
            provider_status = "offline fallback; no sufficiently matched curated verified track"
            limitations = (
                "No sufficiently matched verified track is available; "
                "these are fallback mood directions.",
                "Current popularity and Instagram catalog/region availability are unknown.",
                "Mood and pacing scores are explainable heuristics, "
                "not audience-performance predictions.",
            )
        return MusicRecommendation(
            recommendation_id=f"music-{uuid4().hex[:12]}",
            context_id=context.context_id,
            created_at=utc_now(),
            options=options,
            provider_status=provider_status,
            source_limitations=limitations,
        )


def _rank_tracks(
    context: MusicContext,
    tracks: tuple[MusicTrack, ...],
    preferences: OwnerMusicPreferences,
    recent_track_ids: tuple[str, ...],
    recent_artist_names: tuple[str, ...] = (),
    *,
    allow_live_discovered: bool = False,
    trending_track_ids: frozenset[str] = frozenset(),
    recent_identity_keys: tuple[str, ...] = (),
    exclude_track_ids: frozenset[str] = frozenset(),
    exclude_identity_keys: frozenset[str] = frozenset(),
) -> list[tuple[float, MusicTrack]]:
    tone = context.emotional_tone.casefold()
    atmosphere = context.visual_atmosphere.casefold()
    ranked: list[tuple[float, MusicTrack]] = []
    seen_ids: set[str] = set()
    seen_versions: set[tuple[str, str]] = set()
    recent_ident_set = {k.casefold() for k in recent_identity_keys}
    excluded_ident_set = {k.casefold() for k in exclude_identity_keys}
    for track in tracks:
        is_live = allow_live_discovered and track.editorial_source in {
            "live_ai_verified",
            "live_discovery",
            "live_chart_trending",
        }
        if (
            (not track.curated and not is_live)
            or track.track_id in seen_ids
            or track.track_id in exclude_track_ids
        ):
            continue
        identity = (track.title.casefold(), track.artist.casefold())
        ident_key_check = f"{track.title.strip().casefold()}|{track.artist.strip().casefold()}"
        if identity in seen_versions or ident_key_check in excluded_ident_set:
            continue
        seen_ids.add(track.track_id)
        seen_versions.add(identity)
        categories = {value.casefold() for value in track.category_tags}
        moods = {value.casefold() for value in track.mood_tags}
        context_categories = _context_categories(context)
        if not context_categories.intersection(categories) and not any(
            tag in tone for tag in moods
        ):
            continue
        category_fit = 1.0 if context_categories.intersection(categories) else 0.58
        mood_fit = 0.5 + 0.5 * min(1, sum(tag in tone or tone in tag for tag in moods))
        visual_fit = 0.72
        if any(word in atmosphere for word in ("warm", "golden", "indoor")) and any(
            word in moods for word in ("warm", "intimate", "uplifting")
        ):
            visual_fit = 0.92
        if any(word in atmosphere for word in ("rain", "night", "quiet", "reflective")) and any(
            word in moods for word in ("reflective", "melancholic", "nostalgic", "tender")
        ):
            visual_fit = 0.91
        motion_fit = _motion_fit(context, track)
        reading_fit = (
            0.86
            if context.reading_time_seconds >= 10 and track.energy in {"lively", "high"}
            else 0.92
        )
        language_fit = 0.78
        language = track.track_language.casefold()
        if language in {context.language.casefold(), "instrumental", "unknown", "multilingual"}:
            language_fit = 0.88
        preference_fit = 0.72 + (
            0.15 if any(pref.casefold() in moods for pref in preferences.preferred_moods) else 0
        )
        if any(
            favorite.get("title", "").casefold() == track.title.casefold()
            and favorite.get("artist", "").casefold() == track.artist.casefold()
            for favorite in preferences.favorites
        ):
            preference_fit = 1.0
        energy_fit = _track_energy_fit(context, track)
        freshness = _metadata_freshness(track.metadata_retrieved_at)
        situation_penalty = _situation_mismatch_penalty(context, track)
        score = (
            0.29 * category_fit
            + 0.24 * mood_fit
            + 0.14 * visual_fit
            + 0.06 * motion_fit
            + 0.10 * reading_fit
            + 0.07 * language_fit
            + 0.05 * energy_fit
            + 0.03 * preference_fit
            + 0.03 * freshness
            + 0.03 * track.editorial_confidence
            - situation_penalty
        )
        ident_key = f"{track.title.strip().casefold()}|{track.artist.strip().casefold()}"
        if is_live:
            if track.editorial_source == "live_ai_verified":
                # Respect the content-aware AI rank order strongly over blind chart rank.
                score += 0.34 + 0.16 * track.editorial_confidence
            elif (
                track.track_id in trending_track_ids
                or track.editorial_source == "live_chart_trending"
            ):
                score += 0.06
            else:
                score += 0.05
        if track.track_id in recent_track_ids or ident_key in recent_ident_set:
            score -= 0.18 if allow_live_discovered else 0.16
        if track.artist.casefold() in recent_artist_names:
            score -= 0.08
        ranked.append((score, track))
    ranked.sort(key=lambda row: (-row[0], row[1].artist.casefold(), row[1].title.casefold()))
    return ranked


def _motion_fit(context: MusicContext, track: MusicTrack) -> float:
    if context.background_type == "moving_footage":
        if track.tempo == "driving" and track.energy in {"lively", "high"}:
            return 0.96
        return 0.88 if track.tempo in {"steady", "gentle_pulse"} else 0.82
    if context.background_type == "animated_photo":
        return 0.94 if track.tempo in {"unhurried", "steady"} else 0.80
    return 0.92 if track.tempo in {"unhurried", "steady", "gentle_pulse"} else 0.76


def _track_energy_fit(context: MusicContext, track: MusicTrack) -> float:
    category = context.category.casefold()
    if category in {"humor", "friendship"}:
        return 0.94 if track.energy in {"moderate", "lively"} else 0.72
    if category in {"heartbreak", "sadness", "shayari"}:
        return 0.95 if track.energy in {"very_low", "low"} else 0.68
    if category == "motivation":
        return 0.94 if track.energy in {"moderate", "lively"} else 0.78
    return 0.88 if track.energy in {"low", "moderate"} else 0.78


def _situation_mismatch_penalty(context: MusicContext, track: MusicTrack) -> float:
    """Penalize clear narrative/music contradictions without claiming acoustic understanding."""
    categories = _context_categories(context)
    moods = {value.casefold() for value in track.mood_tags}
    tone = context.emotional_tone.casefold()
    text = context.text.casefold()
    heavy = any(
        any(word in mood for word in ("melanchol", "heartbreak", "sorrow", "tragic", "sad"))
        for mood in moods
    )
    explicitly_ironic = any(
        word in tone for word in ("bittersweet", "dark humor", "ironic", "sarcastic")
    )
    if "humor" in categories and heavy and not explicitly_ironic:
        return 0.28
    if (
        "friendship" in categories
        and any(
            any(word in mood for word in ("heartbreak", "betrayal", "sorrowful")) for mood in moods
        )
        and not any(word in tone for word in ("wistful", "bittersweet", "nostalg"))
    ):
        return 0.24
    planning_humor = any(
        word in text for word in ("planning", "permission", "no money", "broke", "adulting")
    )
    if planning_humor and track.energy in {"very_low", "low"} and heavy and not explicitly_ironic:
        return 0.34
    return 0.0


def _metadata_freshness(retrieved_at: str) -> float:
    try:
        retrieved = datetime.fromisoformat(retrieved_at)
        if retrieved.tzinfo is None:
            retrieved = retrieved.replace(tzinfo=UTC)
        age_days = max(0.0, (datetime.now(UTC) - retrieved.astimezone(UTC)).days)
    except ValueError:
        return 0.5
    return 1.0 if age_days <= 30 else 0.85 if age_days <= 180 else 0.65


def _context_categories(context: MusicContext) -> set[str]:
    """Use explicit text/tone cues for a format-led POV instead of a generic POV soundtrack."""
    category = context.category.casefold().strip()
    categories = {category} | {value.casefold().strip() for value in context.secondary_categories}
    if category == "pov":
        text = context.text.casefold()
        tone = context.emotional_tone.casefold()
        if any(cue in tone for cue in ("witty", "self-aware", "playful", "cheeky")) or any(
            cue in text for cue in ("tutorial", "yaad hi nahi", "kya scene", "3 baj")
        ):
            categories.add("humor")
        if any(cue in tone for cue in ("nostalg", "wistful")):
            categories.add("nostalgia")
        if any(cue in tone for cue in ("heartbreak", "melanchol", "hurt")):
            categories.add("heartbreak")
    return categories


def _diverse_tracks(
    ranked: list[tuple[float, MusicTrack]], *, limit: int
) -> list[tuple[float, MusicTrack]]:
    """Prefer distinct lead artists, then fill with the strongest remaining fits."""
    selected: list[tuple[float, MusicTrack]] = []
    artists: set[str] = set()
    moods: set[str] = set()
    deferred: list[tuple[float, MusicTrack]] = []
    for item in ranked:
        artist = item[1].artist.casefold()
        mood = item[1].mood_tags[0].casefold() if item[1].mood_tags else ""
        if artist in artists or (mood and mood in moods):
            deferred.append(item)
        elif len(selected) < limit:
            selected.append(item)
            artists.add(artist)
            if mood:
                moods.add(mood)
        else:
            deferred.append(item)
    selected.extend(deferred[: max(0, limit - len(selected))])
    return selected[:limit]


def _track_option(context: MusicContext, track: MusicTrack, score: float, rank: int) -> MusicOption:
    category = context.category.casefold()
    is_live = track.editorial_source in {"live_discovery", "live_chart_trending"}
    if is_live:
        rationale = (
            f"Live discovery ({track.editorial_source.replace('_', ' ')}): "
            f"{track.editorial_note} Matched for the {category} context and "
            f"{context.visual_atmosphere} background."
        )
    else:
        rationale = (
            f"Editorially tagged for {', '.join(track.category_tags)} and "
            f"{', '.join(track.mood_tags)}; selected for the {category} context and "
            f"{context.visual_atmosphere} background. Tags are subjective editorial guidance, "
            "not catalog facts or a prediction of engagement."
        )
    return MusicOption(
        option_id=f"{context.context_id}-track-{track.track_id}",
        rank=rank,
        title=f"{track.title} — {track.artist}",
        status="verified_track",
        suitability_status=(
            "owner_approved"
            if track.owner_approved_at
            else "unreviewed"
            if is_live
            else "editorially_assessed"
        ),
        track_title=track.title,
        artist_name=track.artist,
        track_version=track.version or None,
        metadata_source_id=track.source_record_id,
        metadata_source=track.source_provider,
        metadata_retrieved_at=track.metadata_retrieved_at,
        official_source=track.source_url,
        mood=", ".join(track.mood_tags),
        energy=track.energy
        if track.energy in {"very_low", "low", "moderate", "lively", "high"}
        else "moderate",  # type: ignore[arg-type]
        tempo=track.tempo
        if track.tempo in {"unhurried", "steady", "gentle_pulse", "playful", "driving"}
        else "steady",  # type: ignore[arg-type]
        vocal_preference=track.vocal_preference
        if track.vocal_preference
        in {"instrumental", "soft_vocals", "lyrics_optional", "playful_vocals"}
        else "lyrics_optional",  # type: ignore[arg-type]
        content_language_fit=(
            f"{context.language} is a soft preference; track language={track.track_language}"
        ),
        background_fit=(
            f"Editorial mood match for {context.background_type} / {context.visual_atmosphere}"
        ),
        search_terms=(f"{track.title} {track.artist}",),
        evidence_source=(
            f"Verified identity: {track.source_provider} ({track.source_record_id}); "
            "editorial tags are separate."
        ),
        evidence_timestamp=track.metadata_retrieved_at,
        trend_status="unknown; no attributable current chart or Instagram evidence",
        availability_status="unknown; confirm in the owner's Instagram account and region",
        licensing_note=(
            "Store identity does not grant music rights; verify account, region "
            "and intended use in Instagram."
        ),
        rationale=rationale,
        confidence=round(max(0.0, min(score * track.editorial_confidence + score * 0.32, 1.0)), 3),
        score_factors={
            "emotional_category_fit": round(min(1.0, score), 3),
            "situation_compatibility": round(
                1.0 - _situation_mismatch_penalty(context, track) / 0.34, 3
            ),
            "energy_fit": round(_track_energy_fit(context, track), 3),
            "reading_attention_fit": round(
                0.86
                if context.reading_time_seconds >= 10 and track.energy in {"lively", "high"}
                else 0.92,
                3,
            ),
            "editorial_tag_confidence": round(track.editorial_confidence, 3),
            "metadata_identity": 1.0,
            "popularity_evidence": 0.0,
            "instagram_availability": 0.0,
        },
    )


def _visual_fit(context: MusicContext, direction: Direction) -> float:
    atmosphere = context.visual_atmosphere.casefold()
    score = 0.75
    if (
        any(word in atmosphere for word in ("warm", "golden", "indoor"))
        and "warm" in direction.mood
    ):
        score += 0.16
    if any(word in atmosphere for word in ("rain", "night", "quiet", "reflective")) and any(
        word in direction.mood for word in ("reflective", "melancholic", "hushed", "still")
    ):
        score += 0.16
    if (
        context.background_motion in {"slow_pan", "subtle", "gentle"}
        and direction.tempo == "unhurried"
    ):
        score += 0.08
    if context.background_type == "moving_footage" and direction.tempo == "driving":
        score += 0.10
    return min(score, 1.0)


def _reading_fit(context: MusicContext, direction: Direction) -> float:
    if context.reading_time_seconds >= 10 and direction.energy in {"lively", "high"}:
        return 0.72
    if context.reading_time_seconds <= 4 and direction.energy in {"very_low", "low"}:
        return 0.84
    return 0.93


def _language_fit(language: str, direction: Direction) -> float:
    # Instrumental leaves original Latin-script text unobscured; vocal suggestions remain optional.
    if direction.voice == "instrumental":
        return 0.96
    if language == "Hindi" and "Hindi" in " ".join(direction.query):
        return 0.98
    if language == "Hinglish":
        return 0.86 if direction.voice in {"instrumental", "lyrics_optional"} else 0.78
    return 0.91


def _energy_fit(context: MusicContext, direction: Direction) -> float:
    if context.category.casefold() in {"humor", "friendship"} and direction.energy in {
        "moderate",
        "lively",
    }:
        return 0.94
    if context.category.casefold() in {"heartbreak", "sadness", "shayari"} and direction.energy in {
        "very_low",
        "low",
    }:
        return 0.96
    return 0.88


def _preference_fit(prefs: OwnerMusicPreferences, direction: Direction) -> float:
    score = 0.72
    if any(mood.casefold() in direction.mood.casefold() for mood in prefs.preferred_moods):
        score = 1.0
    if prefs.preferred_voice and prefs.preferred_voice == direction.voice:
        score = min(1.0, score + 0.2)
    if any(style.casefold() in direction.name.casefold() for style in prefs.avoid_styles):
        score = 0.15
    return score


def _option(
    context: MusicContext,
    direction: Direction,
    factors: dict[str, float],
    score: float,
    rank: int,
    historical_traits: dict[str, object],
) -> MusicOption:
    language_terms = {
        "English": ("English or language-neutral",),
        "Hindi": ("Hindi", "Roman Hindi"),
        "Hinglish": ("Hinglish-compatible or instrumental", "Roman Hindi"),
    }[context.language]
    background = (
        f"{context.background_type} background with {context.background_motion} motion; "
        f"fit assessed for {context.visual_atmosphere} atmosphere"
    )
    evidence = "local creative compatibility heuristics"
    if historical_traits:
        evidence += "; generalized local historical music traits"
    return MusicOption(
        option_id=f"{context.context_id}-music-{rank}",
        rank=rank,
        title=direction.name,
        status="mood_search_direction",
        suitability_status="unreviewed",
        track_title=None,
        artist_name=None,
        track_version=None,
        metadata_source_id=None,
        metadata_source=None,
        metadata_retrieved_at=None,
        official_source=None,
        mood=direction.mood,
        energy=direction.energy,  # type: ignore[arg-type]
        tempo=direction.tempo,  # type: ignore[arg-type]
        vocal_preference=direction.voice,  # type: ignore[arg-type]
        content_language_fit="; ".join(language_terms),
        background_fit=background,
        search_terms=direction.query,
        evidence_source=evidence,
        evidence_timestamp=None,
        trend_status="not_verified; no current chart or Instagram trend evidence",
        availability_status="unknown; manually check Instagram's music interface and region",
        licensing_note=(
            "Instagram availability does not establish rights for every account, region, or use."
        ),
        rationale=(
            f"Selected for {context.category} content with a {context.emotional_tone} tone. "
            f"It keeps energy {direction.energy} for an estimated "
            f"{context.reading_time_seconds}s read. "
            "Use the search terms to find an eligible track manually; "
            "these are not track identities."
        ),
        confidence=round(max(0.0, min(score, 1.0)), 3),
        score_factors=factors,
    )
