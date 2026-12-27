from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from typer.testing import CliRunner

from reelstudio.cli import app
from reelstudio.creativity.models import ContentCandidate
from reelstudio.creativity.store import ContentStore
from reelstudio.music import (
    MusicContext,
    MusicRecommendationEngine,
    MusicStore,
    MusicValidationError,
    OwnerMusicPreferences,
)
from reelstudio.music.catalog import AppleSearchCatalog, CatalogError
from reelstudio.music.gallery import write_phase15_gallery
from reelstudio.music.models import MusicTrack, provider_failure_state, track_identity_status


def _context(**updates: object) -> MusicContext:
    values: dict[str, object] = {
        "context_id": "case-1",
        "text": "Aaj bhi uss raaste se guzarna thoda mushkil lagta hai.",
        "category": "heartbreak",
        "language": "Hindi",
        "emotional_tone": "restrained and reflective",
        "reading_time_seconds": 6,
        "background_type": "moving_footage",
        "background_motion": "gentle natural movement",
        "visual_atmosphere": "rainy city reflections",
    }
    values.update(updates)
    return MusicContext(**values)  # type: ignore[arg-type]


def test_context_rejects_non_latin_production_text() -> None:
    with pytest.raises(MusicValidationError, match="non-Latin letters"):
        _context(text="अब तुम नहीं हो")
    with pytest.raises(MusicValidationError, match="only unchanged historical Hindi"):
        _context(text="अब तुम नहीं हो", script="Devanagari", source_kind="brief")


def test_historical_saved_hindi_candidate_keeps_its_original_script() -> None:
    context = MusicContext.from_candidate(
        {
            "candidate_id": "historical-hindi",
            "display_text": "अब तुम नहीं हो",
            "language": "Hindi",
            "script": "devanagari",
            "primary_category": "heartbreak",
        }
    )
    assert context.script == "devanagari"
    assert context.text == "अब तुम नहीं हो"


def test_context_uses_creative_brief_fields() -> None:
    brief = SimpleNamespace(
        content=SimpleNamespace(
            candidate_id="brief-candidate",
            display_text="The quiet parts make the day feel lighter.",
            script="Latin",
            category="life",
            language="English",
            emotional_tone="calm",
            writing_format="one-liner",
            reading_time_seconds=5,
        ),
        background=SimpleNamespace(mode="moving_footage", atmosphere="rainy street"),
        playback=SimpleNamespace(photo_motion="static", duration_seconds=15),
    )
    context = MusicContext.from_brief(brief)  # type: ignore[arg-type]
    assert context.context_id == "brief-candidate"
    assert context.background_type == "moving_footage"
    assert context.visual_atmosphere == "rainy street"
    assert context.duration_seconds == 15


def test_music_context_preserves_secondary_content_categories() -> None:
    context = MusicContext.from_candidate(
        {
            "candidate_id": "secondary-category",
            "display_text": "A small laugh about the daily routine.",
            "primary_category": "life",
            "secondary_categories": ["routine", "humor"],
            "language": "English",
        }
    )
    assert context.secondary_categories == ("routine", "humor")


def test_recommendations_are_local_specific_and_have_three_options() -> None:
    result = MusicRecommendationEngine().recommend(_context())
    assert len(result.options) == 3
    assert len({option.title for option in result.options}) == 3
    assert all(option.status == "mood_search_direction" for option in result.options)
    assert all(
        option.track_title is None and option.artist_name is None for option in result.options
    )
    assert all("unknown" in option.availability_status for option in result.options)
    assert all("not_verified" in option.trend_status for option in result.options)
    assert all(option.confidence > 0 for option in result.options)
    assert "no sufficiently matched curated verified track" in result.provider_status


@pytest.mark.parametrize(
    ("status_code", "expected"),
    [
        (None, "not_configured_or_unreachable"),
        (429, "rate_limited; respect_retry_after"),
        (503, "temporarily_unavailable; bounded_retry_then_fallback"),
        (401, "authentication_or_access_denied"),
        (403, "authentication_or_access_denied"),
        (500, "provider_error"),
        (200, "provider_response_received"),
    ],
)
def test_provider_failures_keep_local_fallback(status_code: int | None, expected: str) -> None:
    assert expected in provider_failure_state(status_code)
    assert MusicRecommendationEngine().recommend(_context()).options


def test_track_identity_requires_verified_title_artist_and_source() -> None:
    assert track_identity_status("Track", "Artist", "https://music.apple.com/in/album/track/1") == (
        "verified_track"
    )
    assert track_identity_status("Track", "Artist", "https://unverified.example/track") == (
        "mood_search_direction"
    )
    assert track_identity_status("Track", None, None) == "mood_search_direction"


def test_category_and_background_change_ranked_suggestions() -> None:
    engine = MusicRecommendationEngine()
    heartbreak = engine.recommend(_context())
    humor = engine.recommend(
        _context(
            context_id="case-2",
            category="humor",
            language="Hinglish",
            emotional_tone="playful",
            text="Plan ban gaya, bas sabka budget abhi meeting mein hai.",
            visual_atmosphere="bright candid movement",
        )
    )
    assert heartbreak.options[0].title != humor.options[0].title
    assert heartbreak.options[0].energy in {"low", "very_low"}
    assert humor.options[0].energy in {"moderate", "lively"}


def test_preferences_and_repetition_adjust_recommendations() -> None:
    engine = MusicRecommendationEngine()
    context = _context()
    default = engine.recommend(context)
    preferred = engine.recommend(
        context,
        preferences=OwnerMusicPreferences(preferred_voice="instrumental"),
        recent_styles=(default.options[0].title,),
    )
    assert preferred.options[0].title != default.options[0].title
    assert preferred.options[0].vocal_preference == "instrumental"


def test_music_store_persists_recommendation_preferences_and_feedback(tmp_path: Path) -> None:
    store = MusicStore(tmp_path)
    result = MusicRecommendationEngine().recommend(_context())
    store.save_recommendation(result)
    store.set_preferences(
        OwnerMusicPreferences(preferred_moods=("warm",), preferred_voice="instrumental")
    )
    assert store.get_recommendation(result.recommendation_id) == json.loads(
        json.dumps(result.to_dict(), ensure_ascii=False)
    )
    assert store.preferences().preferred_moods == ("warm",)
    store.record_feedback(result.recommendation_id, result.options[0].option_id, "selected", "fits")
    assert store.feedback_counts() == {"selected": 1}
    with pytest.raises(ValueError, match="does not belong"):
        store.record_feedback(result.recommendation_id, "other", "selected")


def test_feedback_rejects_invalid_values_and_oversize_note(tmp_path: Path) -> None:
    store = MusicStore(tmp_path)
    result = MusicRecommendationEngine().recommend(_context())
    store.save_recommendation(result)
    with pytest.raises(ValueError, match="decision"):
        store.record_feedback(result.recommendation_id, result.options[0].option_id, "maybe")
    with pytest.raises(ValueError, match="300"):
        store.record_feedback(
            result.recommendation_id, result.options[0].option_id, "selected", "x" * 301
        )


def test_saved_candidate_context_and_cli_recommendation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[project]\nname='reelstudio'\n", encoding="utf-8")
    content = ContentStore(tmp_path)
    content.start("run-1", "2026-12-24T00:00:00Z", "phase15-test", {})
    candidate = ContentCandidate(
        candidate_id="candidate-1",
        display_text="Some days, showing up is already progress.",
        language="English",
        script="Latin",
        primary_category="motivation",
        secondary_categories=(),
        emotional_tone="hopeful",
        format="one_liner",
        creative_intent="gentle encouragement",
        audience_hint="general",
        reading_time_seconds=4,
        knowledge_context=(),
        provider="synthetic fixture",
        model="none",
        prompt_version="fixture",
        generated_at="2026-12-24T00:00:00Z",
        validation_status="usable",
        run_id="run-1",
    )
    content.save_candidate(candidate, status="usable")
    result = CliRunner().invoke(app, ["music", "recommend", "candidate-1"])
    assert result.exit_code == 0, result.output
    payload = json.loads(result.output)
    assert payload["context_id"] == "candidate-1"
    assert len(payload["options"]) == 3


def test_music_cli_status_and_gallery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "pyproject.toml").write_text("[project]\nname='reelstudio'\n", encoding="utf-8")
    content = ContentStore(tmp_path)
    content.start("run-1", "2026-12-24T00:00:00Z", "phase15-test", {})
    for index in range(15):
        language = ("English", "Hindi", "Hinglish")[index % 3]
        text = {
            "English": "A small hopeful thought for the road ahead.",
            "Hindi": "Dheere sahi, par hum aage badh rahe hain.",
            "Hinglish": "Aaj thoda slow hai, par give up nahi.",
        }[language]
        content.save_candidate(
            ContentCandidate(
                candidate_id=f"candidate-{index}",
                display_text=text,
                language=language,
                script="Latin",
                primary_category=(
                    "love",
                    "heartbreak",
                    "friendship",
                    "nostalgia",
                    "humor",
                    "motivation",
                    "life",
                    "pov",
                )[index % 8],
                secondary_categories=(),
                emotional_tone="reflective",
                format="short",
                creative_intent="fixture",
                audience_hint="general",
                reading_time_seconds=5,
                knowledge_context=(),
                provider="fixture",
                model="none",
                prompt_version="fixture",
                generated_at="2026-12-24T00:00:00Z",
                validation_status="usable",
                run_id="run-1",
            ),
            status="usable",
        )
    briefs = tmp_path / "references/reports/creative-direction/phase12-review"
    briefs.mkdir(parents=True)
    for index in range(1, 10):
        mode = "moving_footage" if index in {1, 2, 5, 7} else "static_photo"
        suffix = ".mp4" if mode == "moving_footage" else ".jpg"
        asset = tmp_path / "assets" / f"background-{index}{suffix}"
        asset.parent.mkdir(parents=True, exist_ok=True)
        asset.write_bytes(b"fixture")
        (briefs / f"brief-{index:02d}.json").write_text(
            json.dumps(
                {
                    "background": {
                        "mode": mode,
                        "source_path": str(asset),
                        "provider": "fixture",
                        "creator": "test",
                        "license_name": "synthetic fixture",
                        "dimensions": [1080, 1920],
                        "desired_subject": "synthetic test image",
                        "source_page": "https://example.test/asset",
                        "evaluation_only": True,
                    }
                }
            ),
            encoding="utf-8",
        )
    path = write_phase15_gallery(tmp_path)
    page = path.read_text(encoding="utf-8")
    assert page.count("<article class='case'>") == 15
    assert "No audio, previews, lyrics, or artwork" in page
    assert "moving_footage" in page and "static_photo" in page
    assert "5 Roman Hindi" in page
    assert "Actual background" in page
    status = CliRunner().invoke(app, ["music", "status"])
    assert status.exit_code == 0
    assert '"current_popularity": "unknown"' in status.output


def test_apple_catalog_parses_identity_only_and_drops_promotional_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import json

    payload = {
        "results": [
            {
                "trackId": 123,
                "trackName": "Song (Acoustic)",
                "artistName": "Artist",
                "collectionName": "Album",
                "trackViewUrl": "https://music.apple.com/in/album/song/456?uo=4",
                "primaryGenreName": "Pop",
                "previewUrl": "https://example.invalid/preview.m4a",
                "artworkUrl100": "https://example.invalid/art.jpg",
            }
        ]
    }

    class Response:
        status = 200

        def __enter__(self) -> Response:
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def read(self, size: int) -> bytes:
            assert size <= 2_000_001
            return json.dumps(payload).encode()

    monkeypatch.setattr("reelstudio.music.catalog.urlopen", lambda *args, **kwargs: Response())
    tracks = AppleSearchCatalog().search("Song Artist", limit=1)
    assert len(tracks) == 1
    assert tracks[0].title == "Song (Acoustic)"
    assert tracks[0].artist == "Artist"
    assert tracks[0].version == "Acoustic"
    assert tracks[0].album_title == "Album"
    assert tracks[0].source_url == "https://music.apple.com/in/album/song/456"
    serialized = json.dumps(tracks[0].to_dict())
    assert "preview.m4a" not in serialized and "art.jpg" not in serialized


def test_music_track_rejects_non_store_source_and_preview_url() -> None:
    base = {
        "track_id": "apple-in-1",
        "title": "Song",
        "artist": "Artist",
        "version": "",
        "source_provider": "Apple iTunes Search API",
        "source_record_id": "1",
        "source_url": "https://music.apple.com/in/album/song/1",
        "metadata_retrieved_at": "2026-12-24T00:00:00Z",
        "store_country": "IN",
    }
    assert MusicTrack(**base).to_dict()["title"] == "Song"
    with pytest.raises(MusicValidationError, match="Apple Store URL"):
        MusicTrack(**{**base, "source_url": "https://example.com/preview/song"})
    with pytest.raises(MusicValidationError, match="allowlist"):
        MusicTrack(**{**base, "source_provider": "Unknown catalog"})


def test_curated_track_recommendations_are_named_and_repetition_aware() -> None:
    from reelstudio.music.catalog import editorially_tag

    first = editorially_tag(
        MusicTrack(
            track_id="apple-in-1",
            title="Soft Song",
            artist="Artist A",
            version="",
            source_provider="Apple iTunes Search API",
            source_record_id="1",
            source_url="https://music.apple.com/in/album/soft/1",
            metadata_retrieved_at="2026-12-24T00:00:00Z",
            store_country="IN",
        ),
        categories=("heartbreak",),
        moods=("reflective", "melancholic"),
        energy="low",
        tempo="unhurried",
        vocal="soft_vocals",
        rationale="A restrained reflective editorial fit.",
    )
    second = editorially_tag(
        MusicTrack(
            track_id="apple-in-2",
            title="Quiet Song",
            artist="Artist B",
            version="",
            source_provider="Apple iTunes Search API",
            source_record_id="2",
            source_url="https://music.apple.com/in/album/quiet/2",
            metadata_retrieved_at="2026-12-24T00:00:00Z",
            store_country="IN",
        ),
        categories=("heartbreak",),
        moods=("reflective", "accepting"),
        energy="low",
        tempo="unhurried",
        vocal="soft_vocals",
        rationale="A quieter editorial fit for acceptance.",
    )
    result = MusicRecommendationEngine().recommend(_context(), tracks=(first, second))
    assert result.options
    assert result.options[0].status == "verified_track"
    assert result.options[0].suitability_status == "editorially_assessed"
    assert result.options[0].track_title in {first.title, second.title}
    assert result.options[0].trend_status.startswith("unknown")
    assert result.options[0].availability_status.startswith("unknown")
    assert result.options[0].search_terms == (
        f"{result.options[0].track_title} {result.options[0].artist_name}",
    )
    repeated = MusicRecommendationEngine().recommend(
        _context(), tracks=(first, second), recent_track_ids=(first.track_id,)
    )
    assert repeated.options[0].track_title != result.options[0].track_title
    artist_repeated = MusicRecommendationEngine().recommend(
        _context(), tracks=(first, second), recent_artist_names=(first.artist.casefold(),)
    )
    assert artist_repeated.options[0].artist_name != first.artist


def test_self_aware_pov_uses_curated_humor_track_when_available() -> None:
    from reelstudio.music.catalog import editorially_tag

    track = editorially_tag(
        MusicTrack(
            track_id="apple-in-31",
            title="Playful Song",
            artist="Verified Artist",
            version="",
            source_provider="Apple iTunes Search API",
            source_record_id="31",
            source_url="https://music.apple.com/in/album/playful/31",
            metadata_retrieved_at="2026-12-24T00:00:00Z",
            store_country="IN",
        ),
        categories=("humor",),
        moods=("playful", "cheeky"),
        energy="moderate",
        tempo="steady",
        vocal="lyrics_optional",
        rationale="A light editorial fit for self-aware humor.",
    )
    context = _context(
        category="pov",
        language="Hinglish",
        emotional_tone="Self-aware",
        text="POV: Jab tum plan bana rahe ho but budget abhi tak nahi aaya.",
    )
    result = MusicRecommendationEngine().recommend(context, tracks=(track,))
    assert result.provider_status.startswith("offline verified metadata catalog")
    assert result.options[0].track_title == "Playful Song"
    assert result.options[0].artist_name == "Verified Artist"


def test_situation_mismatch_penalty_prefers_light_music_for_everyday_humor() -> None:
    from reelstudio.music.catalog import editorially_tag

    def track(track_id: str, title: str, mood: tuple[str, ...], energy: str) -> MusicTrack:
        return editorially_tag(
            MusicTrack(
                track_id=f"apple-in-{track_id}",
                title=title,
                artist=f"Artist {track_id}",
                version="",
                source_provider="Apple iTunes Search API",
                source_record_id=track_id,
                source_url=f"https://music.apple.com/in/album/{track_id}/{track_id}",
                metadata_retrieved_at="2026-12-24T00:00:00Z",
                store_country="IN",
            ),
            categories=("humor",),
            moods=mood,
            energy=energy,  # type: ignore[arg-type]
            tempo="steady",
            vocal="lyrics_optional",
            rationale="Controlled editorial fit fixture.",
        )

    dark = track("1", "Somber track", ("humor", "melancholic", "heartbreak"), "low")
    light = track("2", "Playful track", ("humor", "playful", "warm"), "moderate")
    context = _context(
        text="My friends and I planning a trip with no money and no permission.",
        category="humor",
        language="English",
        emotional_tone="playful, relatable humor",
        background_type="static_photo",
    )
    result = MusicRecommendationEngine().recommend(context, tracks=(dark, light))
    assert result.options[0].track_title == "Playful track"
    assert result.options[0].score_factors["situation_compatibility"] > 0.9


def test_track_store_persists_curated_editorial_state(tmp_path: Path) -> None:
    from reelstudio.music.catalog import editorially_tag

    store = MusicStore(tmp_path)
    track = MusicTrack(
        track_id="apple-in-9",
        title="Verified",
        artist="Performer",
        version="",
        source_provider="Apple iTunes Search API",
        source_record_id="9",
        source_url="https://music.apple.com/in/album/verified/9",
        metadata_retrieved_at="2026-12-24T00:00:00Z",
        store_country="IN",
    )
    store.save_tracks([track])
    curated = editorially_tag(
        track,
        categories=("friendship",),
        moods=("warm", "fond"),
        energy="moderate",
        tempo="steady",
        vocal="lyrics_optional",
        rationale="Editorially selected for friendly shared-memory content.",
    )
    store.save_tracks([curated])
    store.save_tracks([track])
    assert store.track_status() == {"total": 1, "curated": 1}
    saved = store.tracks(curated_only=True)[0]
    assert saved.artist == "Performer"
    assert saved.category_tags == ("friendship",)
    assert saved.editorial_note == "Editorially selected for friendly shared-memory content."


def test_apple_catalog_failure_is_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise OSError("private socket diagnostic")

    monkeypatch.setattr("reelstudio.music.catalog.urlopen", fail)
    with pytest.raises(CatalogError, match="OSError") as error:
        AppleSearchCatalog().search("Artist")
    assert "private socket diagnostic" not in str(error.value)
