"""Isolated tests for fresh & trending music discovery and permanent song cooldown memory."""

from __future__ import annotations

from pathlib import Path

from reelstudio.music.discovery import (
    FreshMusicDiscovery,
    _annotate_discovered_track,
    _normalize_rss_item,
)
from reelstudio.music.engine import MusicRecommendationEngine
from reelstudio.music.models import MusicContext, MusicTrack, utc_now
from reelstudio.music.store import MusicStore


def _ctx(cid: str, *, category: str = "heartbreak", language: str = "Hinglish") -> MusicContext:
    return MusicContext(
        context_id=cid,
        text="Baarish ruk jaati hai, par kuch yaadein nahi jaati.",
        language=language,
        category=category,
        emotional_tone="melancholic",
        writing_format="one-liner",
        background_type="static_photo",
        visual_atmosphere="rainy night window",
        reading_time_seconds=4,
    )


def _track(
    tid: str,
    title: str,
    artist: str,
    *,
    category: str = "heartbreak",
    source: str = "ReelStudio editorial",
    country: str = "IN",
) -> MusicTrack:
    return MusicTrack(
        track_id=f"apple-{country.casefold()}-{tid}",
        title=title,
        artist=artist,
        version="",
        source_provider="Apple iTunes Search API",
        source_record_id=tid,
        source_url=f"https://music.apple.com/{country.casefold()}/album/x/{tid}",
        metadata_retrieved_at=utc_now(),
        store_country=country,
        category_tags=(category,),
        mood_tags=("melancholic", "reflective"),
        energy="low",
        tempo="unhurried",
        vocal_preference="soft_vocals",
        editorial_source=source,
        editorial_note="test note",
        editorial_confidence=0.65,
        editorial_reviewed_at=utc_now() if source == "ReelStudio editorial" else None,
    )


def test_rss_normalizer_and_noise_filter() -> None:
    good = _normalize_rss_item(
        {
            "id": "123456",
            "name": "Fresh Monsoon Song",
            "artistName": "Indie Artist",
            "url": "https://music.apple.com/in/album/fresh/123456?uo=4",
            "genres": [{"name": "Pop"}],
        },
        country="IN",
        chart_label="India Top Songs",
        rank=1,
        now=utc_now(),
    )
    bad_karaoke = _normalize_rss_item(
        {
            "id": "999999",
            "name": "Hit Song (Karaoke Version)",
            "artistName": "Tribute Band",
            "url": "https://music.apple.com/in/album/k/999999",
        },
        country="IN",
        chart_label="India Top Songs",
        rank=2,
        now=utc_now(),
    )
    assert good is not None
    assert good.track_id == "apple-in-123456"
    assert good.editorial_source == "live_chart_trending"
    assert bad_karaoke is None


def test_trending_and_live_tracks_beat_old_curated_default() -> None:
    engine = MusicRecommendationEngine()
    ctx = _ctx("c1")
    old_curated = _track("1001", "Someone Like You", "Adele", source="ReelStudio editorial")
    fresh_trending = _track(
        "2002", "Fresh Trending Hit", "New Artist", source="live_chart_trending"
    )

    # Default (legacy Phase 15 mode) excludes unreviewed live tracks.
    legacy = engine.recommend(ctx, tracks=(old_curated, fresh_trending))
    assert legacy.options[0].track_title == "Someone Like You"

    # Fresh mode prioritizes live trending track and avoids recently used curated hit.
    fresh = engine.recommend(
        ctx,
        tracks=(old_curated, fresh_trending),
        recent_track_ids=(old_curated.track_id,),
        allow_live_discovered=True,
        trending_track_ids=frozenset({fresh_trending.track_id}),
    )
    assert fresh.options[0].track_title == "Fresh Trending Hit"
    assert "live" in fresh.provider_status.casefold()
    assert fresh.options[0].suitability_status == "unreviewed"


def test_permanent_music_cooldown_and_cursor_rotation(tmp_path: Path) -> None:
    store = MusicStore(tmp_path)
    store.record_music_usage(
        track_id="apple-in-1001",
        title="Someone Like You",
        artist="Adele",
        reel_id="reel-1",
    )
    assert "apple-in-1001" in store.recent_used_track_ids()
    assert "someone like you|adele" in store.recent_used_identity_keys()
    assert "adele" in store.recent_used_artists()

    seen = [store.next_query_cursor("heartbreak:hindi:0", 4) for _ in range(5)]
    assert seen == [0, 1, 2, 3, 0]


def test_fresh_discovery_rotates_queries_with_fake_catalog(tmp_path: Path) -> None:
    queries_called: list[str] = []

    class FakeCatalog:
        def search(self, term: str, *, limit: int = 25, country: str = "IN") -> list[MusicTrack]:
            queries_called.append(term)
            tid = str(5000 + len(queries_called))
            return [
                MusicTrack(
                    track_id=f"apple-in-{tid}",
                    title=f"Song {tid}",
                    artist=f"Artist {tid}",
                    version="",
                    source_provider="Apple iTunes Search API",
                    source_record_id=tid,
                    source_url=f"https://music.apple.com/in/album/a/{tid}",
                    metadata_retrieved_at=utc_now(),
                    store_country="IN",
                )
            ]

    disc = FreshMusicDiscovery(tmp_path, catalog=FakeCatalog())  # type: ignore[arg-type]
    # Pre-seed empty caches so unit test does not touch network.
    disc.store.set_discovery_cache("apple_rss_charts_in_us", {"tracks": []}, ttl_hours=6)
    disc.store.set_discovery_cache("youtube_trending_music_in", {"titles": []}, ttl_hours=6)

    b1 = disc.discover_for_context(_ctx("r1"), max_search_queries=1, use_ai_curator=False)
    b2 = disc.discover_for_context(_ctx("r2"), max_search_queries=1, use_ai_curator=False)
    assert len(queries_called) == 2
    assert queries_called[0] != queries_called[1]
    assert b1.tracks[0].track_id != b2.tracks[0].track_id
    annotated = _annotate_discovered_track(
        b1.tracks[0],
        category="heartbreak",
        language="Hinglish",
        query_term=queries_called[0],
        is_trending=False,
    )
    assert annotated.editorial_source == "live_discovery"


def test_batch_music_alternatives_never_overlap_across_two_reels() -> None:
    engine = MusicRecommendationEngine()
    tracks = tuple(
        _track(str(3000 + i), f"Track {i}", f"Artist {i}", source="live_discovery")
        for i in range(6)
    )
    r1 = engine.recommend(_ctx("reel-a"), tracks=tracks, allow_live_discovered=True)
    assert len(r1.options) == 3
    used_ids = frozenset(opt.option_id.rsplit("-track-", 1)[-1] for opt in r1.options)
    used_idents = frozenset(
        f"{(opt.track_title or '').casefold()}|{(opt.artist_name or '').casefold()}"
        for opt in r1.options
    )
    r2 = engine.recommend(
        _ctx("reel-b"),
        tracks=tracks,
        allow_live_discovered=True,
        exclude_track_ids=used_ids,
        exclude_identity_keys=used_idents,
    )
    assert len(r2.options) == 3
    r2_ids = {opt.option_id.rsplit("-track-", 1)[-1] for opt in r2.options}
    assert used_ids.isdisjoint(r2_ids)


def test_reel_duration_mix_stays_within_8_to_15_seconds() -> None:
    from reelstudio.direction.engine import _choose_reel_duration

    samples = [
        _choose_reel_duration(
            candidate_id=f"c-{i}",
            category=cat,
            reading_seconds=read,
            word_count=words,
            mode="animated_photo",
        )
        for i, (cat, read, words) in enumerate(
            [
                ("humor", 3, 7),
                ("pov", 4, 10),
                ("friendship", 5, 14),
                ("romance", 5, 12),
                ("nostalgia", 7, 22),
                ("heartbreak", 6, 18),
                ("shayari", 7, 20),
            ]
        )
    ]
    assert all(8.0 <= d <= 15.0 for d in samples)
    assert max(samples) - min(samples) >= 3.0
    # Moving footage sitting naturally inside 8-15s caps at clip length instead of looping.
    capped = _choose_reel_duration(
        candidate_id="vid-cap",
        category="heartbreak",
        reading_seconds=9,
        word_count=26,
        mode="moving_footage",
        source_duration_seconds=10.4,
    )
    assert capped == 10.4


def test_ai_curator_verifies_live_catalog_and_rejects_hallucinations_and_remixes(
    tmp_path: Path,
) -> None:
    from reelstudio.intelligence.contracts import IntelligenceResponse
    from reelstudio.music.discovery import _best_catalog_match

    class FakeAI:
        def generate(self, request, *, offline: bool = False):
            assert "Baarish ruk jaati hai" in request.prompt
            return IntelligenceResponse(
                content="",
                data={
                    "picks": [
                        {
                            "title": "Channa Mereya",
                            "artist": "Arijit Singh",
                            "mood_tags": ["melancholic", "nostalgic"],
                            "energy": "low",
                            "tempo": "unhurried",
                            "vocal_preference": "soft_vocals",
                            "why_it_fits": "Captures lingering unspoken heartbreak after rain.",
                        },
                        {
                            "title": "Fake Hallucinated Song",
                            "artist": "Nobody Real",
                            "why_it_fits": "Should be rejected by live catalog verification.",
                        },
                        {
                            "title": "Agar Tum Saath Ho",
                            "artist": "Alka Yagnik & Arijit Singh",
                            "mood_tags": ["melancholic", "tender"],
                            "energy": "low",
                            "tempo": "unhurried",
                            "vocal_preference": "soft_vocals",
                            "why_it_fits": "Matches quiet longing and memory.",
                        },
                        {
                            "title": "Kabira",
                            "artist": "Tochi Raina",
                            "mood_tags": ["reflective", "nostalgic"],
                            "energy": "low",
                            "tempo": "unhurried",
                            "vocal_preference": "soft_vocals",
                            "why_it_fits": "Gentle acoustic separation vibe.",
                        },
                    ]
                },
                provider="mock",
                model="mock",
                routing_reason="test",
                elapsed_seconds=0.01,
            )

    catalog_db = {
        "channa mereya": [
            MusicTrack(
                track_id="apple-in-7001",
                title="Channa Mereya (DJ Remix)",
                artist="Arijit Singh",
                version="remix",
                source_provider="Apple iTunes Search API",
                source_record_id="7001",
                source_url="https://music.apple.com/in/album/a/7001",
                metadata_retrieved_at=utc_now(),
                store_country="IN",
            ),
            MusicTrack(
                track_id="apple-in-7002",
                title="Channa Mereya",
                artist="Arijit Singh",
                version="",
                source_provider="Apple iTunes Search API",
                source_record_id="7002",
                source_url="https://music.apple.com/in/album/a/7002",
                metadata_retrieved_at=utc_now(),
                store_country="IN",
            ),
        ],
        "agar tum saath ho": [
            MusicTrack(
                track_id="apple-in-7003",
                title="Agar Tum Saath Ho",
                artist="Alka Yagnik & Arijit Singh",
                version="",
                source_provider="Apple iTunes Search API",
                source_record_id="7003",
                source_url="https://music.apple.com/in/album/a/7003",
                metadata_retrieved_at=utc_now(),
                store_country="IN",
            )
        ],
        "kabira": [
            MusicTrack(
                track_id="apple-in-7004",
                title="Kabira (Encore)",
                artist="Tochi Raina & Harshdeep Kaur",
                version="",
                source_provider="Apple iTunes Search API",
                source_record_id="7004",
                source_url="https://music.apple.com/in/album/a/7004",
                metadata_retrieved_at=utc_now(),
                store_country="IN",
            )
        ],
    }

    class FakeCatalog:
        def search(self, term: str, *, limit: int = 25, country: str = "IN") -> list[MusicTrack]:
            low = term.casefold()
            for key, hits in catalog_db.items():
                if key in low:
                    return hits
            return []

    disc = FreshMusicDiscovery(tmp_path, catalog=FakeCatalog(), ai_client=FakeAI())  # type: ignore[arg-type]
    disc.store.set_discovery_cache("apple_rss_charts_in_us", {"tracks": []}, ttl_hours=6)
    disc.store.set_discovery_cache("youtube_trending_music_in", {"titles": []}, ttl_hours=6)

    batch = disc.discover_for_context(_ctx("r-ai"))
    assert batch.ai_verified is True
    assert "gemini_semantic_curator" in batch.sources_used
    titles = [t.title for t in batch.tracks]
    assert "Channa Mereya" in titles
    assert "Channa Mereya (DJ Remix)" not in titles
    assert "Fake Hallucinated Song" not in titles
    assert all(t.editorial_source == "live_ai_verified" for t in batch.tracks)
    assert (
        _best_catalog_match(catalog_db["channa mereya"], "Channa Mereya", "Arijit Singh").track_id
        == "apple-in-7002"
    )  # type: ignore[union-attr]


def test_ai_verified_beats_blind_trending_chart_hit() -> None:
    engine = MusicRecommendationEngine()
    ctx = _ctx("c-ai")
    chart_hit = _track("9001", "Random Viral Party Hit", "Pop Star", source="live_chart_trending")
    ai_pick = _track("9002", "Channa Mereya", "Arijit Singh", source="live_ai_verified")

    rec = engine.recommend(
        ctx,
        tracks=(chart_hit, ai_pick),
        allow_live_discovered=True,
        trending_track_ids=frozenset({chart_hit.track_id}),
    )
    assert rec.options[0].track_title == "Channa Mereya"
    assert "ai content-matched" in rec.provider_status.casefold()


def test_genre_mismatch_blocks_dance_for_quiet_moods() -> None:
    from reelstudio.music.discovery import _genre_mismatch

    assert _genre_mismatch("Dance", "heartbreak") is True
    assert _genre_mismatch("Electronic", "romance") is True
    assert _genre_mismatch("Hip-Hop/Rap", "heartbreak") is True
    assert _genre_mismatch("Rap", "shayari") is True
    assert _genre_mismatch("Bollywood", "heartbreak") is False
    assert _genre_mismatch("Dance", "humor") is False


def test_regenerate_music_live_always_returns_three_fitting_songs_on_fallback(
    tmp_path: Path, monkeypatch
) -> None:
    from reelstudio.music.discovery import DiscoveryBatch, FreshMusicDiscovery
    from reelstudio.pipeline.regenerate import regenerate_music_live

    store = MusicStore(tmp_path)
    store.save_tracks(
        [
            _track("11", "Winning Speech", "Karan Aujla", category="motivation"),
            _track("21", "Agar Tum Saath Ho", "Arijit Singh", category="heartbreak"),
            _track("22", "Channa Mereya", "Pritam & Arijit", category="heartbreak"),
            _track("23", "Tum Hi Ho", "Mithoon", category="heartbreak"),
            _track("24", "Maahi Ve", "A.R. Rahman", category="heartbreak"),
        ]
    )

    def _fake_discover(self, context, **_kwargs):  # noqa: ARG001
        return DiscoveryBatch(
            tracks=(_track("11", "Winning Speech", "Karan Aujla", category="motivation"),),
            trending_track_ids=frozenset({"apple-in-11"}),
            queries_used=(),
            sources_used=("apple_music_rss_charts",),
            yt_trending_titles=(),
            errors=("dns_resolution_failed",),
            ai_verified=False,
            ai_error="dns_resolution_failed",
        )

    monkeypatch.setattr(FreshMusicDiscovery, "discover_for_context", _fake_discover)
    manifest = {
        "text": "tumne toh bade aaram se keh diya alvida",
        "language": "Hindi",
        "category": "heartbreak",
        "tone": "melancholic",
        "music_recommendation": {
            "options": [
                {
                    "option_id": "rec-track-apple-in-21",
                    "track_title": "Agar Tum Saath Ho",
                    "artist_name": "Arijit Singh",
                }
            ]
        },
    }
    res = regenerate_music_live(tmp_path, manifest)
    opts = res["options"]
    assert len(opts) == 3
    titles = [o["track_title"] for o in opts]
    assert "Agar Tum Saath Ho" not in titles
    assert "Winning Speech" not in titles
    assert set(titles) == {"Channa Mereya", "Tum Hi Ho", "Maahi Ve"}
