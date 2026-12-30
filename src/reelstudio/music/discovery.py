"""Continuous fresh, content-matched & externally verified music metadata discovery.

Primary strategy (live runs, zero additional API keys or paid services):
1. Ask the configured free-tier Gemini intelligence client to curate 10 real songs matched
   specifically to the Reel's EXACT text, subtext, emotional beat, visual atmosphere,
   language, duration, and Instagram Reels replay/share fit — excluding recently used songs.
2. Verify EVERY AI-suggested song live against the Apple iTunes Search API (`IN`), strictly
   checking title + artist similarity and filtering karaoke/remix/tribute/ringtone noise.
3. Only if AI curation is unavailable (cooldown/503/offline), fall back to contextual Apple
   iTunes Search with genre-mismatch filtering and Apple Music RSS charts (cached 6h).

Never downloads audio, never uploads private reference media or exact reference texts, and
never claims Instagram availability, trend certainty, or rights clearance.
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

from reelstudio.intelligence.config import load_intelligence_client
from reelstudio.intelligence.contracts import Capability, IntelligenceRequest
from reelstudio.media.background_providers import load_local_api_key
from reelstudio.music.catalog import AppleSearchCatalog, CatalogError
from reelstudio.music.models import MusicContext, MusicTrack, utc_now
from reelstudio.music.store import MusicStore

_UA = "ReelStudio/0.1 (local music metadata discovery)"
_CACHE_TTL_HOURS = 6
_NOISE_TITLE_RE = re.compile(
    r"\b(karaoke|ringtone|tribute|parody|workout mix|baby sleep|white noise|"
    r"sound effect|lullaby|made famous by|in the style of|8d audio|"
    r"sped up|slowed|nightcore|bass boosted|cover version|dj mix)\b",
    re.IGNORECASE,
)
_REMIX_TITLE_RE = re.compile(r"\b(remix|mashup|edit|club mix|extended mix|trap mix)\b", re.I)
_PAREN_NOISE_RE = re.compile(r"\((?:from|feat|ft\.|original motion picture)[^)]*\)", re.I)
_TOKEN_RE = re.compile(r"[a-z0-9]+")

_QUIET_GENRE_BLOCK = frozenset(
    {
        "dance",
        "electronic",
        "edm",
        "metal",
        "hard rock",
        "techno",
        "hip-hop",
        "hip hop",
        "rap",
        "trap",
        "punk",
        "club",
    }
)
_VALID_ENERGY = frozenset({"very_low", "low", "moderate", "lively", "high"})
_VALID_TEMPO = frozenset({"unhurried", "steady", "gentle_pulse", "playful", "driving"})
_VALID_VOCAL = frozenset({"instrumental", "soft_vocals", "lyrics_optional", "playful_vocals"})

_AI_MUSIC_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "picks": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "title": {"type": "STRING"},
                    "artist": {"type": "STRING"},
                    "mood_tags": {"type": "ARRAY", "items": {"type": "STRING"}},
                    "energy": {"type": "STRING"},
                    "tempo": {"type": "STRING"},
                    "vocal_preference": {"type": "STRING"},
                    "why_it_fits": {"type": "STRING"},
                },
                "required": ["title", "artist", "why_it_fits"],
            },
        }
    },
    "required": ["picks"],
}

# Fallback query pools used ONLY when AI curation is unavailable (cooldown / offline).
_DISCOVERY_QUERIES: dict[str, dict[str, tuple[str, ...]]] = {
    "heartbreak": {
        "hindi": (
            "arijit singh sad unplugged",
            "vishal mishra heartbreak",
            "atif aslam emotional ballad",
            "jubin nautiyal sad acoustic",
            "hindi lo-fi heartbreak",
            "prateek kuhad sad",
        ),
        "english": (
            "indie folk heartbreak ballad",
            "cigarettes after sex",
            "gracie abrams acoustic",
            "lewis capaldi sad ballad",
            "phoebe bridgers quiet",
            "billie eilish sad",
        ),
    },
    "sadness": {
        "hindi": (
            "mohit chauhan soulful",
            "papon acoustic hindi",
            "amit trivedi emotional",
            "bharat chauhan indie",
        ),
        "english": (
            "bon iver acoustic",
            "lord huron night",
            "daughter indie sad",
            "novo amor ambient",
        ),
    },
    "love": {
        "hindi": (
            "hindi acoustic love song",
            "prateek kuhad love",
            "anuv jain romantic",
            "shreya ghoshal soft love",
            "amit trivedi romance",
            "armaan malik acoustic",
        ),
        "english": (
            "stephen sanchez love",
            "laufey romantic",
            "hozier love song",
            "daniel caesar soul",
            "john mayer acoustic",
            "clairo soft love",
        ),
    },
    "romance": {
        "hindi": (
            "anuv jain indie",
            "aditya rikhari romantic",
            "prateek kuhad indie",
            "zaeden acoustic love",
            "amit trivedi love",
            "hindi soft romance",
        ),
        "english": (
            "cigarettes after sex romance",
            "men i trust dreamy",
            "clairo love",
            "daniel caesar acoustic",
            "beach house dreamy",
            "rex orange county",
        ),
    },
    "nostalgia": {
        "hindi": (
            "lucky ali acoustic",
            "kk classic bollywood",
            "when chai met toast",
            "the local train indie",
            "shaan nostalgic hindi",
            "ar rahman classic",
        ),
        "english": (
            "the paper kites acoustic",
            "novo amor nostalgic",
            "keane nostalgic",
            "lord huron acoustic",
            "hollow coves folk",
            "lumineers folk",
        ),
    },
    "friendship": {
        "hindi": (
            "bollywood dosti roadtrip",
            "amit trivedi roadtrip",
            "when chai met toast",
            "the yellow diary",
            "sanam band",
        ),
        "south": (
            "anirudh friendship tamil",
            "telugu friendship feel good",
            "sai abhyankkar tamil",
            "devi sri prasad melody",
        ),
        "english": (
            "coldplay feel good",
            "lauv friendship pop",
            "harry styles warm pop",
            "taylor swift nostalgia",
        ),
    },
    "motivation": {
        "hindi": (
            "ar rahman inspiring",
            "amit trivedi uplifting",
            "shankar ehsaan loy inspiring",
            "hindi comeback song",
        ),
        "english": (
            "uplifting indie anthem",
            "onerepublic hopeful",
            "bastille uplifting",
            "the script anthem",
        ),
    },
    "humor": {
        "hindi": (
            "bollywood quirky fun",
            "amit trivedi quirky",
            "hindi comedy playful",
            "badshah fun pop",
        ),
        "english": (
            "quirky indie pop",
            "still woozy groovy",
            "dayglow upbeat",
            "benny sings playful",
        ),
    },
    "life": {
        "hindi": (
            "lucky ali peaceful",
            "osho jain acoustic",
            "lifafa indie hindi",
            "prateek kuhad reflective",
            "anuv jain calm",
            "twin strings acoustic",
        ),
        "english": (
            "hollow coves peaceful",
            "ben howard acoustic",
            "gregory alan isakov",
            "vance joy acoustic",
            "sufjan stevens quiet",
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
    ai_verified: bool = False
    ai_error: str | None = None


class FreshMusicDiscovery:
    """Content-first live music metadata discovery: Gemini curation + Apple iTunes verify."""

    apple_rss_in = "https://rss.marketingtools.apple.com/api/v2/in/music/most-played/50/songs.json"
    apple_rss_us = "https://rss.marketingtools.apple.com/api/v2/us/music/most-played/25/songs.json"

    def __init__(
        self,
        project_root: Path,
        *,
        catalog: AppleSearchCatalog | None = None,
        ai_client: Any | None = None,
    ) -> None:
        self.root = project_root.resolve()
        self.store = MusicStore(self.root)
        self.catalog = catalog or AppleSearchCatalog()
        self._ai_client = ai_client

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

    def curate_and_verify_with_ai(
        self,
        context: MusicContext,
        *,
        exclude_track_ids: set[str] | None = None,
        exclude_identity_keys: set[str] | None = None,
        trending_ids: frozenset[str] = frozenset(),
        chart_tracks: tuple[MusicTrack, ...] = (),
        country: str = "IN",
        target_verified: int = 6,
    ) -> tuple[list[MusicTrack], list[str], str | None]:
        """Ask Gemini for exact content-matched songs, then verify each live on Apple iTunes."""
        excluded_ids = exclude_track_ids or set()
        excluded_idents = {k.casefold() for k in (exclude_identity_keys or set())}
        queries_used: list[str] = []
        try:
            client = self._ai_client or load_intelligence_client(self.root)
        except Exception as exc:
            return [], queries_used, f"AI client unavailable: {type(exc).__name__}"

        # Pass sanitized recent song names so Gemini never repeats recently used tracks.
        avoid_lines: list[str] = []
        for ident in list(dict.fromkeys(sorted(excluded_idents)))[:28]:
            if "|" in ident:
                t_name, a_name = ident.split("|", 1)
                if t_name:
                    avoid_lines.append(f"- {t_name.title()} — {a_name.title()}")
        avoid_block = (
            "\nDo NOT recommend any of these recently used or excluded songs:\n"
            + "\n".join(avoid_lines)
            if avoid_lines
            else ""
        )

        in_chart_lines = [
            f"- {t.title} — {t.artist}" for t in chart_tracks if t.store_country == "IN"
        ][:20]
        chart_block = (
            "\nCurrent Apple Music India Top Songs (use any that genuinely match the mood):\n"
            + "\n".join(in_chart_lines)
            if in_chart_lines
            else ""
        )

        system_instruction = (
            "You are a top Indian Instagram Reels music curator. You know the exact songs "
            "Indian Instagram users hear EVERY SINGLE DAY on trending Reels — Bollywood hits, "
            "beloved Indian indie, viral Telugu & Tamil melodies, and only genuinely trending "
            "modern English Instagram audios.\n\n"
            "STRICT INDUSTRY & LANGUAGE PRIORITY (APPLY EVEN WHEN THE REEL TEXT IS IN ENGLISH!):\n"
            "1. FIRST PRIORITY — HINDI (Bollywood & Indian Indie): e.g. Arijit Singh, Anuv Jain, "
            "Pritam, A.R. Rahman, Vishal Mishra, Aditya Rikhari, Mitraz, Atif Aslam, KK, "
            "Lucky Ali, Shreya Ghoshal, Sachin-Jigar, Amit Trivedi, Prateek Kuhad, Faheem "
            "Abdullah, Diljit Dosanjh, Karan Aujla, AP Dhillon, Shilpa Rao, Jubin Nautiyal, "
            "Mohit Chauhan.\n"
            "2. SECOND PRIORITY — TELUGU & TAMIL (South Indian viral melodies & chartbusters): "
            "e.g. Anirudh Ravichander, Sai Abhyankkar, Sid Sriram, Devi Sri Prasad, Thaman S, "
            "Hesham Abdul Wahab, A.R. Rahman (Tamil/Telugu), Yuvan Shankar Raja, Harris Jayaraj, "
            "Ilaiyaraaja, G.V. Prakash, Santhosh Narayanan.\n"
            "3. THIRD PRIORITY — TRENDING ENGLISH INSTAGRAM REELS AUDIO ONLY: e.g. Billie Eilish, "
            "Laufey, Gracie Abrams, Benson Boone, Sabrina Carpenter, The Weeknd, Lana Del Rey, "
            "Cigarettes After Sex, Coldplay, Taylor Swift, SZA, Bruno Mars, Harry Styles, Tame "
            "Impala, Arctic Monkeys, Frank Ocean, Stephen Sanchez.\n\n"
            "COMPOSITION RULE FOR YOUR 10 PICKS (BEST FIRST):\n"
            "- At least 5 Hindi/Bollywood/Indian Indie songs.\n"
            "- At least 2-3 Telugu or Tamil viral/beloved songs.\n"
            "- At most 2 genuinely trending modern English Instagram songs.\n"
            "- Your TOP 3 picks should almost ALWAYS lead with Hindi, Telugu, or Tamil hits "
            "(at most 1 trending English track in top 3 if it is truly iconic).\n\n"
            "STRICTLY FORBIDDEN (DO NOT RECOMMEND):\n"
            "- Cartoon/TV/film-gimmick themes (e.g. Pink Panther Theme, Mission Impossible).\n"
            "- Dated 60s-90s-2000s Western novelty/punk/funk/rock filler that nobody uses on "
            "Indian Instagram Reels (e.g. Sabotage, Beastie Boys, Mr. Blue Sky, Virtual Insanity, "
            "Unwritten, Walking on a Dream).\n"
            "- Obscure indie tracks people have never heard of.\n"
            "- Karaoke, tribute, ringtone, parody, sped-up, or random DJ/club remixes for quiet "
            "or emotional Reels.\n"
            "- Match the EXACT emotional vibe (warm/romantic -> soulful melody; heartbreak -> "
            "heart-touching ballad; nostalgia -> iconic throwback; friendship/fun -> feel-good "
            "popular groove). Return 10 real, widely recognized songs from 10 distinct "
            "lead artists."
        )
        prompt = (
            f'Reel text:\n"{context.text.strip()}"\n\n'
            f"Language: {context.language}\n"
            f"Category: {context.category}\n"
            f"Emotional tone: {context.emotional_tone}\n"
            f"Format: {context.writing_format or 'short text'}\n"
            f"Visual atmosphere: {context.visual_atmosphere}\n"
            f"Background motion: {context.background_type}\n"
            f"Duration: {context.duration_seconds}s (reading time ~{context.reading_time_seconds}s)"
            f"{chart_block}"
            f"{avoid_block}\n\n"
            "Pick 10 REAL songs that actually rule Indian Instagram Reels right now — prioritize "
            "Hindi (Bollywood/Indie) and Telugu/Tamil FIRST, then trending modern English Reels "
            "hits ONLY. Ordered #1 strongest emotional + viral Instagram fit to #10 backup. "
            "Provide exact official title, primary artist, 2-4 mood_tags, "
            "energy (very_low|low|moderate|lively|high), "
            "tempo (unhurried|steady|gentle_pulse|playful|driving), "
            "vocal_preference (instrumental|soft_vocals|lyrics_optional|playful_vocals), "
            "and a concise 1-sentence why_it_fits tied directly to this Reel text."
        )

        try:
            resp = client.generate(
                IntelligenceRequest(
                    task="music_curation",
                    prompt=prompt,
                    system_instruction=system_instruction,
                    capabilities=frozenset({Capability.STRUCTURED}),
                    response_schema=_AI_MUSIC_SCHEMA,
                    language=context.language,
                    temperature=0.65,
                    max_output_tokens=2200,
                ),
                offline=False,
            )
        except Exception as exc:
            return [], queries_used, f"AI curation skipped: {exc}"

        raw_picks: list[dict[str, Any]] = []
        if isinstance(resp.data, dict) and isinstance(resp.data.get("picks"), list):
            raw_picks = [p for p in resp.data["picks"] if isinstance(p, dict)]
        elif resp.content:
            try:
                parsed = json.loads(resp.content)
                if isinstance(parsed, dict) and isinstance(parsed.get("picks"), list):
                    raw_picks = [p for p in parsed["picks"] if isinstance(p, dict)]
            except json.JSONDecodeError:
                pass
        if not raw_picks:
            return [], queries_used, "AI returned no structured song picks."

        verified: list[MusicTrack] = []
        seen_ids: set[str] = set()
        seen_idents: set[str] = set()
        seen_artists: set[str] = set()
        category = context.category.casefold().strip() or "life"
        default_moods, default_energy, default_tempo, default_vocal = _CATEGORY_DEFAULTS.get(
            category, _CATEGORY_DEFAULTS["life"]
        )
        allow_remix = any(
            w in context.text.casefold() for w in ("party", "club", "dj", "dance", "shaadi")
        )

        for rank, pick in enumerate(raw_picks, start=1):
            if len(verified) >= target_verified:
                break
            p_title = str(pick.get("title") or "").strip()
            p_artist = str(pick.get("artist") or "").strip()
            why = " ".join(str(pick.get("why_it_fits") or "").split())[:280]
            if not p_title or not p_artist:
                continue
            ident_guess = f"{p_title.casefold()}|{p_artist.casefold()}"
            if ident_guess in excluded_idents or ident_guess in seen_idents:
                continue
            # Clean primary artist for Apple query (avoids "Artist A, Artist B & Artist C" misses).
            primary_artist = re.split(r"\s*(?:,|&|feat\.?|ft\.?)\s*", p_artist, maxsplit=1)[
                0
            ].strip()
            term = f"{p_title} {primary_artist}"[:100]
            queries_used.append(term)
            delay = self.store.reserve_catalog_request(minimum_interval_seconds=0.35)
            if delay > 0:
                time.sleep(min(delay, 1.0))
            try:
                hits = self.catalog.search(term, limit=6, country=country)
            except (CatalogError, ValueError):
                continue

            match = _best_catalog_match(hits, p_title, primary_artist, allow_remix=allow_remix)
            if match is None:
                continue
            m_ident = f"{match.title.strip().casefold()}|{match.artist.strip().casefold()}"
            m_lead_artist = re.split(
                r"\s*(?:,|&|feat\.?|ft\.?)\s*", match.artist.casefold(), maxsplit=1
            )[0].strip()
            if (
                match.track_id in excluded_ids
                or match.track_id in seen_ids
                or m_ident in excluded_idents
                or m_ident in seen_idents
                or m_lead_artist in seen_artists
            ):
                continue

            raw_moods = pick.get("mood_tags")
            moods = (
                tuple(
                    str(m).strip().casefold()[:32]
                    for m in raw_moods
                    if isinstance(m, str) and str(m).strip()
                )[:4]
                if isinstance(raw_moods, list) and raw_moods
                else default_moods
            )
            energy = str(pick.get("energy") or "").strip().casefold()
            tempo = str(pick.get("tempo") or "").strip().casefold()
            vocal = str(pick.get("vocal_preference") or "").strip().casefold()
            confidence = round(max(0.70, 0.96 - (rank - 1) * 0.03), 2)
            note = (
                f"{why} (Live verified on Apple Music; check Instagram audio availability.)"
                if why
                else "Content-matched AI pick verified live on Apple Music metadata."
            )[:395]
            is_trending = match.track_id in trending_ids
            tagged = replace(
                match,
                track_language=context.language
                if context.language.casefold() in {"english", "hindi", "hinglish"}
                else "unknown",
                category_tags=tuple(dict.fromkeys([*match.category_tags, category])),
                mood_tags=moods or default_moods,
                energy=energy if energy in _VALID_ENERGY else default_energy,
                tempo=tempo if tempo in _VALID_TEMPO else default_tempo,
                vocal_preference=vocal if vocal in _VALID_VOCAL else default_vocal,
                editorial_source="live_ai_verified",
                editorial_note=note
                + (" · On Apple chart." if is_trending and len(note) < 370 else ""),
                editorial_confidence=confidence,
            )
            verified.append(tagged)
            seen_ids.add(tagged.track_id)
            seen_idents.add(m_ident)
            seen_artists.add(m_lead_artist)

        if verified:
            self.store.save_tracks(verified)
        return verified, queries_used, None if verified else "No AI picks matched live catalog."

    def discover_for_context(
        self,
        context: MusicContext,
        *,
        exclude_track_ids: set[str] | None = None,
        exclude_identity_keys: set[str] | None = None,
        max_search_queries: int = 2,
        country: str = "IN",
        use_ai_curator: bool = True,
    ) -> DiscoveryBatch:
        """Discover fresh, content-accurate songs externally for a Reel."""
        category = context.category.casefold().strip() or "life"
        lang_key = (
            "hindi"
            if context.language.casefold().strip() in {"hindi", "roman hindi", "hinglish"}
            else "english"
        )
        errors: list[str] = []
        sources_used: list[str] = []
        excluded = set(exclude_track_ids or set())
        excluded_idents = {k.casefold() for k in (exclude_identity_keys or set())}

        chart_tracks, chart_errs = self.fetch_trending_charts()
        errors.extend(chart_errs)
        trending_ids = {t.track_id for t in chart_tracks}
        if chart_tracks:
            sources_used.append("apple_music_rss_charts")

        yt_titles, yt_errs = self.fetch_youtube_trending_titles()
        errors.extend(yt_errs)
        if yt_titles:
            sources_used.append("youtube_trending_music")

        # 1. PRIMARY: Content-aware AI curation + live Apple iTunes verification!
        ai_error: str | None = None
        if use_ai_curator:
            ai_tracks, ai_queries, ai_err = self.curate_and_verify_with_ai(
                context,
                exclude_track_ids=excluded,
                exclude_identity_keys=excluded_idents,
                trending_ids=frozenset(trending_ids),
                chart_tracks=tuple(chart_tracks),
                country=country,
                target_verified=6,
            )
            ai_error = ai_err
            if ai_tracks:
                sources_used.insert(0, "gemini_semantic_curator")
                if "apple_itunes_live_search" not in sources_used:
                    sources_used.append("apple_itunes_live_search")
            if len(ai_tracks) >= 3:
                return DiscoveryBatch(
                    tracks=tuple(ai_tracks),
                    trending_track_ids=frozenset(trending_ids),
                    queries_used=tuple(ai_queries),
                    sources_used=tuple(sources_used),
                    yt_trending_titles=tuple(yt_titles[:10]),
                    errors=tuple(errors),
                    ai_verified=True,
                    ai_error=ai_error,
                )
        else:
            ai_tracks = []
            ai_queries = []

        # 2. FALLBACK ONLY (AI unavailable / cooldown / < 3 verified):
        # Rotate targeted contextual Apple iTunes Search queries + filter genre mismatches.
        enriched_pool: dict[str, MusicTrack] = {t.track_id: t for t in ai_tracks}
        quiet_mood = category in {
            "heartbreak",
            "sadness",
            "shayari",
            "nostalgia",
            "life",
            "romance",
        }
        for t in chart_tracks:
            if t.track_id in excluded:
                continue
            ident = f"{t.title.strip().casefold()}|{t.artist.strip().casefold()}"
            if ident in excluded_idents:
                continue
            if quiet_mood and _genre_mismatch(t.store_genre, category):
                continue
            annotated = _annotate_chart_track(t, category)
            # Do NOT pollute quiet/emotional fallback pools with untagged hype chart hits
            # (e.g. 'Winning Speech' on a heartbreak Reel).
            if quiet_mood and category not in {c.casefold() for c in annotated.category_tags}:
                continue
            enriched_pool[t.track_id] = annotated

        queries_used: list[str] = list(ai_queries)
        pool_map = _DISCOVERY_QUERIES.get(category, _DISCOVERY_QUERIES["life"])
        query_pool = list(pool_map.get(lang_key, pool_map["english"]))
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
            delay = self.store.reserve_catalog_request(minimum_interval_seconds=0.6)
            if delay > 0:
                time.sleep(min(delay, 1.5))
            try:
                hits = self.catalog.search(term, limit=18, country=country)
            except (CatalogError, ValueError) as exc:
                errors.append(f"iTunes ({term}): {exc}")
                continue
            if "apple_itunes_live_search" not in sources_used:
                sources_used.append("apple_itunes_live_search")
            to_save: list[MusicTrack] = []
            for track in hits:
                ident = f"{track.title.strip().casefold()}|{track.artist.strip().casefold()}"
                if (
                    _NOISE_TITLE_RE.search(track.title)
                    or (_REMIX_TITLE_RE.search(track.title) and quiet_mood)
                    or track.track_id in excluded
                    or ident in excluded_idents
                    or _genre_mismatch(track.store_genre, category)
                ):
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
            ai_verified=bool(ai_tracks),
            ai_error=ai_error,
        )


def _norm_tokens(text: str) -> set[str]:
    cleaned = _PAREN_NOISE_RE.sub(" ", text.casefold())
    return {t for t in _TOKEN_RE.findall(cleaned) if len(t) > 1 or t.isdigit()}


def _best_catalog_match(
    hits: list[MusicTrack],
    want_title: str,
    want_artist: str,
    *,
    allow_remix: bool = False,
) -> MusicTrack | None:
    wt = _norm_tokens(want_title)
    wa = _norm_tokens(want_artist)
    wt_str = " ".join(sorted(wt))
    if not wt:
        return None
    best: tuple[float, MusicTrack] | None = None
    for track in hits:
        if _NOISE_TITLE_RE.search(track.title):
            continue
        if (
            not allow_remix
            and _REMIX_TITLE_RE.search(track.title)
            and "remix" not in want_title.casefold()
        ):
            continue
        ht = _norm_tokens(track.title)
        ha = _norm_tokens(track.artist)
        if not ht:
            continue
        title_overlap = len(wt & ht) / max(1, len(wt))
        title_prec = len(wt & ht) / max(1, len(ht))
        artist_overlap = len(wa & ha) / max(1, len(wa)) if wa else 0.5
        exact_substr = wt_str and want_title.casefold().strip() in track.title.casefold()
        if not exact_substr and title_overlap < 0.65:
            continue
        if wa and artist_overlap == 0.0 and want_artist.casefold() not in track.artist.casefold():
            continue
        score = 0.50 * title_overlap + 0.20 * title_prec + 0.30 * artist_overlap
        if best is None or score > best[0]:
            best = (score, track)
    return best[1] if best is not None else None


def _genre_mismatch(store_genre: str | None, category: str) -> bool:
    if not store_genre:
        return False
    g = store_genre.casefold()
    if category in {"heartbreak", "sadness", "shayari", "nostalgia", "romance"}:
        return any(bad in g for bad in _QUIET_GENRE_BLOCK)
    return False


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
    inferred_cats: list[str] = []
    if any(w in title_cf for w in ("love", "dil", "ishq", "pyar", "heart")):
        inferred_cats.extend(["love", "romance"])
    if any(w in title_cf for w in ("yaad", "dard", "sad", "alone", "cry", "afsos", "bewafa")):
        inferred_cats.extend(["heartbreak", "sadness", "nostalgia"])
    if any(w in title_cf for w in ("yaar", "dost", "friend")):
        inferred_cats.append("friendship")
    if any(w in title_cf for w in ("rise", "win", "dream", "hausla")):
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
