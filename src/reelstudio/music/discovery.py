"""Continuous fresh & trending music metadata discovery (never downloads audio).

Sources (zero additional cost, official public/keyed metadata APIs only):
1. Apple Music RSS Most-Played Charts (`IN` & `US`, no API key required, 6h cache).
2. YouTube Data API v3 `mostPopular` Music India (optional `YOUTUBE_DATA_API_KEY`, 1 unit, 6h).
3. Apple iTunes Search API (no API key required) with rotating contextual mood/language queries.

Every result keeps verified `music.apple.com` HTTPS provenance (`MusicTrack`) and explicitly
labels suitability as `live_chart_trending` or `live_discovery` — never claiming Instagram
availability, rights clearance, or human acoustic review.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from reelstudio.media.background_providers import load_local_api_key
from reelstudio.music.catalog import AppleSearchCatalog, CatalogError
from reelstudio.music.models import MusicContext, MusicTrack, utc_now
from reelstudio.music.store import MusicStore

_UA = "ReelStudio/0.1 (local music metadata discovery)"
_CACHE_TTL_HOURS = 6
_NOISE_TITLE_RE = re.compile(
    r"\b(karaoke|ringtone|tribute|parody|workout mix|baby sleep|white noise|"
    r"sound effect|lullaby|made famous by|in the style of|8d audio)\b",
    re.IGNORECASE,
)

# Rich rotating query pools per category & language (diverse artists, eras & subgenres).
_DISCOVERY_QUERIES: dict[str, dict[str, tuple[str, ...]]] = {
    "heartbreak": {
        "hindi": (
            "hindi sad indie song",
            "arijit singh sad unplugged",
            "atif aslam emotional song",
            "jubin nautiyal heartbreak",
            "vishal mishra sad song",
            "bollywood acoustic heartbreak",
            "hindi lo-fi sad",
            "shreya ghoshal melancholic",
        ),
        "english": (
            "indie folk sad ballad",
            "acoustic heartbreak song",
            "phoebe bridgers melancholy",
            "lewis capaldi ballad",
            "cigarettes after sex",
            "gracie abrams sad",
            "billie eilish quiet ballad",
            "kodaline emotional song",
        ),
    },
    "sadness": {
        "hindi": (
            "hindi quiet emotional song",
            "mohit chauhan soulful",
            "papon acoustic hindi",
            "amit trivedi emotional",
            "hindi rain melody",
            "ghazal modern hindi",
        ),
        "english": (
            "soft piano melancholy",
            "dream pop sad indie",
            "bon iver acoustic",
            "lord huron night song",
            "sufjan stevens quiet",
            "daughter indie sad",
        ),
    },
    "love": {
        "hindi": (
            "hindi romantic indie",
            "ritviz acoustic love",
            "darshan raval romantic",
            "armaan malik soft love",
            "bollywood soulful romance",
            "punjabi soft romantic",
            "sufi romantic hindi",
            "shreya ghoshal love song",
        ),
        "english": (
            "soft indie love song",
            "stephen sanchez romantic",
            "laufey romantic jazz",
            "john mayer acoustic love",
            "ed sheeran gentle ballad",
            "arctic monkeys romantic",
            "hozier love song",
            "beach house dreamy love",
        ),
    },
    "romance": {
        "hindi": (
            "hindi velvet romantic",
            "zaeden indie romance",
            "amit trivedi love song",
            "diljit dosanjh romantic",
            "hindi acoustic love",
            "bollywood timeless love",
        ),
        "english": (
            "intimate indie romance",
            "clairo soft love",
            "men i trust dreamy",
            "cas ambient romance",
            "rex orange county love",
            "daniel caesar soul",
        ),
    },
    "nostalgia": {
        "hindi": (
            "bollywood 2000s nostalgia",
            "kk classic hindi song",
            "shaan nostalgic bollywood",
            "the local train indie",
            "when chai met toast",
            "hindi childhood nostalgia",
            "lucky ali acoustic",
            "ar rahman timeless classic",
        ),
        "english": (
            "indie nostalgia coming of age",
            "vampire weekend warm",
            "the paper kites acoustic",
            "novo amor ambient",
            "m83 nostalgic dream",
            "keane nostalgic pop",
            "lumineers folk nostalgia",
            "mac demarco chill",
        ),
    },
    "friendship": {
        "hindi": (
            "hindi friendship anthem",
            "bollywood dosti roadtrip",
            "sanam band upbeat",
            "amit trivedi road trip",
            "indie hindi feel good",
            "punjabi chill roadtrip",
        ),
        "english": (
            "indie feel good roadtrip",
            "foster the people upbeat",
            "surface sunday best",
            "wallows indie fun",
            "dominic fike sunny",
            "glass animals chill groove",
        ),
    },
    "motivation": {
        "hindi": (
            "hindi inspirational song",
            "ar rahman uplifting",
            "shankar ehsaan loy anthem",
            "amit trivedi inspiring",
            "hindi comeback anthem",
            "seedhe maut energy",
        ),
        "english": (
            "uplifting indie anthem",
            "imagine dragons inspiring",
            "onerepublic hopeful",
            "the script motivational",
            "bastille soaring indie",
            "ryan tedder uplifting",
        ),
    },
    "humor": {
        "hindi": (
            "hindi quirky upbeat pop",
            "bollywood playful fun",
            "badshah fun party",
            "diljit fun upbeat",
            "amit trivedi quirky",
        ),
        "english": (
            "playful indie pop groove",
            "still woozy groovy",
            "dayglow upbeat indie",
            "two door cinema club",
            "benson boone upbeat",
        ),
    },
    "life": {
        "hindi": (
            "hindi indie peaceful",
            "lucky ali journey",
            "lifafa indie hindi",
            "osho jain acoustic",
            "twin strings indie",
            "bollywood reflective song",
            "bharat chauhan indie",
            "the yellow diary",
        ),
        "english": (
            "indie reflective acoustic",
            "vance joy warm folk",
            "hollow coves peaceful",
            "ben howard acoustic",
            "gregory alan isakov",
            "tame impala chill",
            "khruangbin chill groove",
            "feist mellow indie",
        ),
    },
}

_CATEGORY_DEFAULTS: dict[str, tuple[tuple[str, ...], str, str, str]] = {
    "heartbreak": (("melancholic", "reflective", "restrained"), "low", "unhurried", "soft_vocals"),
    "sadness": (("quiet", "reflective", "gentle"), "low", "unhurried", "soft_vocals"),
    "love": (("warm", "intimate", "tender"), "low", "gentle_pulse", "soft_vocals"),
    "romance": (("tender", "dreamy", "warm"), "low", "gentle_pulse", "soft_vocals"),
    "nostalgia": (("wistful", "warm", "nostalgic"), "low", "unhurried", "soft_vocals"),
    "friendship": (("warm", "upbeat", "candid"), "moderate", "steady", "lyrics_optional"),
    "motivation": (
        ("hopeful", "determined", "uplifting"),
        "moderate",
        "driving",
        "lyrics_optional",
    ),
    "humor": (("playful", "light", "witty"), "moderate", "playful", "playful_vocals"),
    "life": (("grounded", "reflective", "calm"), "low", "steady", "soft_vocals"),
    "shayari": (("poetic", "quiet", "tender"), "low", "unhurried", "soft_vocals"),
    "pov": (("intimate", "atmospheric", "grounded"), "low", "steady", "soft_vocals"),
}


@dataclass(frozen=True)
class DiscoveryBatch:
    tracks: tuple[MusicTrack, ...]
    trending_track_ids: frozenset[str]
    queries_used: tuple[str, ...]
    sources_used: tuple[str, ...]
    yt_trending_titles: tuple[str, ...]
    errors: tuple[str, ...]


class FreshMusicDiscovery:
    """Zero-cost live music metadata discovery combining Apple Charts, YT Trending & iTunes."""

    apple_rss_in = "https://rss.marketingtools.apple.com/api/v2/in/music/most-played/50/songs.json"
    apple_rss_us = "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/25/songs.json"

    def __init__(self, project_root: Path, *, catalog: AppleSearchCatalog | None = None) -> None:
        self.root = project_root.resolve()
        self.store = MusicStore(self.root)
        self.catalog = catalog or AppleSearchCatalog()

    def fetch_trending_charts(
        self, *, force_refresh: bool = False
    ) -> tuple[list[MusicTrack], list[str]]:
        """Fetch live Apple Music India & Global charts (cached 6h, zero key required)."""
        cache_key = "apple_rss_charts_in_us"
        if not force_refresh:
            cached = self.store.get_discovery_cache(cache_key)
            if cached is not None:
                tracks = _tracks_from_cache(cached.get("tracks", []))
                return tracks, []
        errors: list[str] = []
        found: dict[str, MusicTrack] = {}
        now = utc_now()
        for url, country, label in (
            (self.apple_rss_in, "IN", "India Top Songs"),
            (self.apple_rss_us, "US", "Global/US Top Songs"),
        ):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": _UA})
                with urllib.request.urlopen(req, timeout=15) as resp:
                    payload = json.loads(resp.read(2_000_000))
                results = (payload.get("feed") or {}).get("results", [])
                for rank, item in enumerate(results, start=1):
                    if not isinstance(item, dict):
                        continue
                    track = _normalize_rss_item(
                        item, country=country, chart_label=label, rank=rank, now=now
                    )
                    if track is not None and track.track_id not in found:
                        found[track.track_id] = track
            except Exception as exc:
                errors.append(f"Apple RSS ({country}): {type(exc).__name__}")
        tracks = list(found.values())
        if tracks:
            self.store.save_tracks(tracks)
            self.store.set_discovery_cache(
                cache_key,
                {"tracks": [t.to_dict() for t in tracks]},
                ttl_hours=_CACHE_TTL_HOURS,
            )
        return tracks, errors

    def fetch_youtube_trending_titles(
        self, *, force_refresh: bool = False
    ) -> tuple[list[str], list[str]]:
        """Optional 1-quota-unit YouTube Trending Music India check (if key set, cached 6h)."""
        key = load_local_api_key(self.root, "YOUTUBE_DATA_API_KEY")
        if not key:
            return [], []
        cache_key = "youtube_trending_music_in"
        if not force_refresh:
            cached = self.store.get_discovery_cache(cache_key)
            if cached is not None:
                return [str(x) for x in cached.get("titles", [])], []
        params = urllib.parse.urlencode(
            {
                "part": "snippet",
                "chart": "mostPopular",
                "videoCategoryId": "10",
                "regionCode": "IN",
                "maxResults": "20",
                "key": key,
            }
        )
        try:
            req = urllib.request.Request(
                f"https://www.googleapis.com/youtube/v3/videos?{params}",
                headers={"User-Agent": _UA},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read(1_000_000))
            titles: list[str] = []
            for item in payload.get("items", []):
                snip = item.get("snippet") if isinstance(item, dict) else None
                if isinstance(snip, dict) and snip.get("title"):
                    titles.append(str(snip["title"])[:100])
            if titles:
                self.store.set_discovery_cache(
                    cache_key, {"titles": titles}, ttl_hours=_CACHE_TTL_HOURS
                )
            return titles, []
        except Exception as exc:
            return [], [f"YouTube Trending: {type(exc).__name__}"]

    def discover_for_context(
        self,
        context: MusicContext,
        *,
        exclude_track_ids: set[str] | None = None,
        max_search_queries: int = 2,
        country: str = "IN",
    ) -> DiscoveryBatch:
        """Discover fresh & trending tracks matching a Reel's language, category and mood."""
        category = context.category.casefold().strip() or "life"
        lang_key = (
            "hindi"
            if context.language.casefold().strip() in {"hindi", "roman hindi", "hinglish"}
            else "english"
        )
        errors: list[str] = []
        sources_used: list[str] = []
        excluded = exclude_track_ids or set()

        chart_tracks, chart_errs = self.fetch_trending_charts()
        errors.extend(chart_errs)
        trending_ids = {t.track_id for t in chart_tracks}
        if chart_tracks:
            sources_used.append("apple_music_rss_charts")

        yt_titles, yt_errs = self.fetch_youtube_trending_titles()
        errors.extend(yt_errs)
        if yt_titles:
            sources_used.append("youtube_trending_music")

        # Enrich chart tracks with matching category/mood tags so they can rank on fitting Reels.
        enriched_pool: dict[str, MusicTrack] = {}
        for t in chart_tracks:
            if t.track_id in excluded:
                continue
            enriched_pool[t.track_id] = _annotate_chart_track(t, category)

        # Rotate live contextual Apple iTunes Search queries so every run explores fresh songs.
        queries_used: list[str] = []
        pool_map = _DISCOVERY_QUERIES.get(category, _DISCOVERY_QUERIES["life"])
        query_pool = list(pool_map.get(lang_key, pool_map["english"]))
        # Also mix the opposite language slightly for Hinglish variety.
        if context.language.casefold().strip() == "hinglish":
            alt_pool = list(pool_map.get("english", ()))
            if alt_pool:
                query_pool.append(alt_pool[0])

        for idx in range(min(max_search_queries, len(query_pool))):
            cursor = self.store.next_query_cursor(f"{category}:{lang_key}:{idx}", len(query_pool))
            term = query_pool[(cursor + idx) % len(query_pool)]
            if term in queries_used:
                continue
            queries_used.append(term)
            delay = self.store.reserve_catalog_request(minimum_interval_seconds=0.8)
            if delay > 0:
                time.sleep(min(delay, 2.0))
            try:
                hits = self.catalog.search(term, limit=18, country=country)
            except (CatalogError, ValueError) as exc:
                errors.append(f"iTunes ({term}): {exc}")
                continue
            if "apple_itunes_live_search" not in sources_used:
                sources_used.append("apple_itunes_live_search")
            to_save: list[MusicTrack] = []
            for track in hits:
                if _NOISE_TITLE_RE.search(track.title) or track.track_id in excluded:
                    continue
                tagged = _annotate_discovered_track(
                    track,
                    category=category,
                    language=context.language,
                    query_term=term,
                    is_trending=track.track_id in trending_ids,
                )
                enriched_pool[tagged.track_id] = tagged
                to_save.append(tagged)
            if to_save:
                self.store.save_tracks(to_save)

        return DiscoveryBatch(
            tracks=tuple(enriched_pool.values()),
            trending_track_ids=frozenset(trending_ids),
            queries_used=tuple(queries_used),
            sources_used=tuple(sources_used),
            yt_trending_titles=tuple(yt_titles[:10]),
            errors=tuple(errors),
        )


def _normalize_rss_item(
    item: dict[str, Any], *, country: str, chart_label: str, rank: int, now: str
) -> MusicTrack | None:
    track_id = str(item.get("id") or "").strip()
    title = str(item.get("name") or "").strip()
    artist = str(item.get("artistName") or "").strip()
    url = str(item.get("url") or "").split("?", 1)[0].strip()
    if (
        not track_id.isdigit()
        or not title
        or not artist
        or not url.startswith("https://music.apple.com/")
        or _NOISE_TITLE_RE.search(title)
    ):
        return None
    genres = item.get("genres") if isinstance(item.get("genres"), list) else []
    genre_name = (
        str(genres[0].get("name", ""))[:80] if genres and isinstance(genres[0], dict) else None
    )
    return MusicTrack(
        track_id=f"apple-{country.casefold()}-{track_id}",
        title=title[:240],
        artist=artist[:240],
        version="",
        source_provider="Apple iTunes Search API",
        source_record_id=track_id,
        source_url=url,
        metadata_retrieved_at=now,
        store_country=country.upper(),
        store_genre=genre_name,
        editorial_source="live_chart_trending",
        editorial_note=(
            f"Ranked #{rank} on Apple Music {chart_label} ({country.upper()}); "
            "live chart metadata, check Instagram availability and rights manually."
        ),
        editorial_confidence=0.62,
    )


def _annotate_chart_track(track: MusicTrack, category: str) -> MusicTrack:
    moods, energy, tempo, vocal = _CATEGORY_DEFAULTS.get(category, _CATEGORY_DEFAULTS["life"])
    title_cf = track.title.casefold()
    # Tag chart songs strictly by title mood cues — never blindly slap every category
    # onto one chart hit so each mood/language receives genuinely distinct songs.
    inferred_cats: list[str] = []
    if any(w in title_cf for w in ("love", "dil", "ishq", "pyar", "tum", "jaan", "heart", "baby")):
        inferred_cats.extend(["love", "romance"])
    if any(
        w in title_cf
        for w in ("yaad", "dard", "sad", "alone", "cry", "rain", "afsos", "bewafa", "gone", "miss")
    ):
        inferred_cats.extend(["heartbreak", "sadness", "nostalgia"])
    if any(w in title_cf for w in ("yaar", "dost", "friend", "squad")):
        inferred_cats.append("friendship")
    if any(w in title_cf for w in ("rise", "win", "dream", "hausla", "sky")):
        inferred_cats.append("motivation")
    if not inferred_cats:
        return track
    return replace(
        track,
        category_tags=tuple(dict.fromkeys([*track.category_tags, *inferred_cats])),
        mood_tags=track.mood_tags or moods,
        energy=track.energy if track.energy != "unknown" else energy,
        tempo=track.tempo if track.tempo != "unknown" else tempo,
        vocal_preference=track.vocal_preference if track.vocal_preference != "unknown" else vocal,
        editorial_source="live_chart_trending",
    )


def _annotate_discovered_track(
    track: MusicTrack,
    *,
    category: str,
    language: str,
    query_term: str,
    is_trending: bool,
) -> MusicTrack:
    if track.curated:
        return track
    moods, energy, tempo, vocal = _CATEGORY_DEFAULTS.get(category, _CATEGORY_DEFAULTS["life"])
    source_tag = "live_chart_trending" if is_trending else "live_discovery"
    note = (
        f"Live Apple Music {'chart + ' if is_trending else ''}iTunes discovery match "
        f"for '{query_term}' ({category}, {language}). Metadata match only — not human "
        "acoustic review or Instagram rights clearance."
    )
    return replace(
        track,
        track_language=language
        if language.casefold() in {"english", "hindi", "hinglish"}
        else "unknown",
        category_tags=tuple(dict.fromkeys([*track.category_tags, category])),
        mood_tags=track.mood_tags or moods,
        energy=track.energy if track.energy != "unknown" else energy,
        tempo=track.tempo if track.tempo != "unknown" else tempo,
        vocal_preference=track.vocal_preference if track.vocal_preference != "unknown" else vocal,
        editorial_source=source_tag,
        editorial_note=note,
        editorial_confidence=0.64 if is_trending else 0.56,
    )


def _tracks_from_cache(raw: list[Any]) -> list[MusicTrack]:
    output: list[MusicTrack] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        try:
            payload = dict(item)
            for key in ("category_tags", "mood_tags"):
                payload[key] = tuple(payload.get(key, ()))
            output.append(MusicTrack(**payload))
        except (TypeError, ValueError):
            continue
    return output
