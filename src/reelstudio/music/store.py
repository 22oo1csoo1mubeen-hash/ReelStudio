"""Local persistence for recommendations, preferences and owner feedback."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from reelstudio.music.models import MusicRecommendation, MusicTrack, OwnerMusicPreferences


class MusicStore:
    """Additive tables in the existing local intelligence database."""

    def __init__(self, project_root: Path) -> None:
        self.path = project_root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_recommendations (
                    recommendation_id TEXT PRIMARY KEY,
                    context_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    recommendation_json TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_preferences (
                    preference_key TEXT PRIMARY KEY,
                    preference_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_feedback (
                    option_id TEXT PRIMARY KEY,
                    recommendation_id TEXT NOT NULL,
                    decision TEXT NOT NULL CHECK(decision IN ('selected','rejected')),
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_tracks (
                    track_id TEXT PRIMARY KEY,
                    source_provider TEXT NOT NULL,
                    source_record_id TEXT NOT NULL,
                    track_json TEXT NOT NULL,
                    metadata_retrieved_at TEXT NOT NULL,
                    editorial_reviewed_at TEXT
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_catalog_request_clock (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    requested_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_discovery_cache (
                    cache_key TEXT PRIMARY KEY,
                    payload_json TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_query_cursors (
                    cursor_key TEXT PRIMARY KEY,
                    next_index INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                )"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS music_usage_memory (
                    usage_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_id TEXT NOT NULL,
                    identity_key TEXT NOT NULL,
                    artist_key TEXT NOT NULL,
                    reel_id TEXT NOT NULL UNIQUE,
                    source_type TEXT NOT NULL DEFAULT 'live_discovery',
                    used_at TEXT NOT NULL
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_music_usage_identity "
                "ON music_usage_memory(identity_key)"
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        return db

    def save_recommendation(self, recommendation: MusicRecommendation) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO music_recommendations VALUES(?,?,?,?)",
                (
                    recommendation.recommendation_id,
                    recommendation.context_id,
                    recommendation.created_at,
                    json.dumps(recommendation.to_dict(), ensure_ascii=False),
                ),
            )

    def get_recommendation(self, recommendation_id: str) -> dict[str, object] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT recommendation_json FROM music_recommendations WHERE recommendation_id=?",
                (recommendation_id,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def recent(self, limit: int = 20) -> list[dict[str, object]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT recommendation_json FROM music_recommendations "
                "ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            )
            return [json.loads(row[0]) for row in rows]

    def preferences(self) -> OwnerMusicPreferences:
        with self.connect() as db:
            rows = db.execute(
                "SELECT preference_key,preference_json FROM music_preferences"
            ).fetchall()
        values = {str(row[0]): json.loads(row[1]) for row in rows}
        return OwnerMusicPreferences(
            preferred_moods=tuple(values.get("preferred_moods", [])),
            preferred_voice=values.get("preferred_voice"),
            avoid_styles=tuple(values.get("avoid_styles", [])),
            favorites=tuple(values.get("favorites", [])),
        )

    def set_preferences(self, preferences: OwnerMusicPreferences) -> None:
        from reelstudio.music.models import utc_now

        values = {
            "preferred_moods": preferences.preferred_moods,
            "preferred_voice": preferences.preferred_voice,
            "avoid_styles": preferences.avoid_styles,
            "favorites": preferences.favorites,
        }
        with self.connect() as db:
            for key, value in values.items():
                db.execute(
                    "INSERT INTO music_preferences(preference_key,preference_json,updated_at) "
                    "VALUES(?,?,?) ON CONFLICT(preference_key) DO UPDATE SET "
                    "preference_json=excluded.preference_json,updated_at=excluded.updated_at",
                    (key, json.dumps(value, ensure_ascii=False), utc_now()),
                )

    def record_feedback(
        self, recommendation_id: str, option_id: str, decision: str, note: str = ""
    ) -> None:
        if decision not in {"selected", "rejected"}:
            raise ValueError("decision must be selected or rejected")
        if len(note) > 300:
            raise ValueError("feedback note must be 300 characters or fewer")
        recommendation = self.get_recommendation(recommendation_id)
        if recommendation is None or not any(
            option.get("option_id") == option_id for option in recommendation.get("options", [])
        ):
            raise ValueError("option does not belong to the saved recommendation")
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO music_feedback(option_id,recommendation_id,decision,note) "
                "VALUES(?,?,?,?)",
                (option_id, recommendation_id, decision, note),
            )

    def recent_primary_styles(self, limit: int = 6) -> tuple[str, ...]:
        styles: list[str] = []
        for item in self.recent(limit):
            options = item.get("options", [])
            if options:
                styles.append(str(options[0].get("title", "")))
        return tuple(style for style in styles if style)

    def recent_primary_artists(self, limit: int = 12) -> tuple[str, ...]:
        artists: list[str] = []
        for item in self.recent(max(1, min(limit, 100))):
            options = item.get("options", [])
            if options and options[0].get("artist_name"):
                artists.append(str(options[0]["artist_name"]).casefold())
        return tuple(artists)

    def feedback_counts(self) -> dict[str, int]:
        with self.connect() as db:
            rows = db.execute("SELECT decision,COUNT(*) FROM music_feedback GROUP BY decision")
            return {str(row[0]): int(row[1]) for row in rows}

    def save_tracks(self, tracks: list[MusicTrack]) -> int:
        """Persist only parsed identity fields, never preview/audio/artwork API fields."""
        saved = 0
        with self.connect() as db:
            for track in tracks:
                row = db.execute(
                    "SELECT track_json FROM music_tracks WHERE track_id=?", (track.track_id,)
                ).fetchone()
                if row:
                    previous = json.loads(row[0])
                    for key in ("category_tags", "mood_tags"):
                        previous[key] = tuple(previous.get(key, ()))
                    existing = MusicTrack(**previous)
                    editorial = existing if existing.curated else track
                    track = MusicTrack(
                        **{
                            **track.to_dict(),
                            "category_tags": editorial.category_tags,
                            "mood_tags": editorial.mood_tags,
                            "energy": editorial.energy,
                            "tempo": editorial.tempo,
                            "vocal_preference": editorial.vocal_preference,
                            "editorial_note": editorial.editorial_note,
                            "editorial_confidence": editorial.editorial_confidence,
                            "editorial_source": editorial.editorial_source,
                            "editorial_reviewed_at": editorial.editorial_reviewed_at,
                            "owner_approved_at": editorial.owner_approved_at,
                        }
                    )
                db.execute(
                    """INSERT INTO music_tracks(
                        track_id,source_provider,source_record_id,track_json,
                        metadata_retrieved_at,editorial_reviewed_at
                    ) VALUES(?,?,?,?,?,?) ON CONFLICT(track_id) DO UPDATE SET
                        track_json=excluded.track_json,
                        metadata_retrieved_at=excluded.metadata_retrieved_at,
                        editorial_reviewed_at=excluded.editorial_reviewed_at""",
                    (
                        track.track_id,
                        track.source_provider,
                        track.source_record_id,
                        json.dumps(track.to_dict(), ensure_ascii=False),
                        track.metadata_retrieved_at,
                        track.editorial_reviewed_at,
                    ),
                )
                saved += 1
        return saved

    def tracks(self, *, curated_only: bool = False) -> list[MusicTrack]:
        with self.connect() as db:
            rows = db.execute("SELECT track_json FROM music_tracks ORDER BY track_id").fetchall()
        tracks: list[MusicTrack] = []
        for row in rows:
            try:
                payload = json.loads(row[0])
                for key in ("category_tags", "mood_tags"):
                    payload[key] = tuple(payload.get(key, ()))
                track = MusicTrack(**payload)
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            if not curated_only or track.curated:
                tracks.append(track)
        return tracks

    def curate_track(self, track_id: str, **changes: object) -> MusicTrack:
        from dataclasses import replace

        from reelstudio.music.models import utc_now

        existing = next((item for item in self.tracks() if item.track_id == track_id), None)
        if existing is None:
            raise KeyError("Track metadata record was not found.")
        curated = replace(
            existing,
            **changes,
            editorial_source="ReelStudio editorial",
            editorial_reviewed_at=utc_now(),
        )
        self.save_tracks([curated])
        return curated

    def track_status(self) -> dict[str, int]:
        tracks = self.tracks()
        return {"total": len(tracks), "curated": sum(track.curated for track in tracks)}

    def recent_track_ids(self, limit: int = 12) -> tuple[str, ...]:
        output: list[str] = []
        for record in self.recent(limit):
            for option in record.get("options", []):
                track_id = option.get("option_id", "")
                if "-track-" in track_id:
                    output.append(track_id.rsplit("-track-", 1)[-1])
                    break
        return tuple(output)

    def recently_selected_track_ids(self, limit: int = 12) -> tuple[str, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT option_id FROM music_feedback WHERE decision='selected' "
                "ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return tuple(
            str(row[0]).rsplit("-track-", 1)[-1] for row in rows if "-track-" in str(row[0])
        )

    def reserve_catalog_request(self, minimum_interval_seconds: float = 4.0) -> float:
        """Persist a pacing reservation and return the delay needed before one lookup."""
        from datetime import UTC, datetime

        from reelstudio.music.models import utc_now

        with self.connect() as db:
            row = db.execute(
                "SELECT requested_at FROM music_catalog_request_clock WHERE singleton=1"
            ).fetchone()
            delay = 0.0
            if row:
                try:
                    previous = datetime.fromisoformat(str(row[0]))
                    elapsed = (datetime.now(UTC) - previous).total_seconds()
                    delay = max(0.0, minimum_interval_seconds - elapsed)
                except ValueError:
                    delay = minimum_interval_seconds
            db.execute(
                "INSERT INTO music_catalog_request_clock(singleton,requested_at) VALUES(1,?) "
                "ON CONFLICT(singleton) DO UPDATE SET requested_at=excluded.requested_at",
                (utc_now(),),
            )
        return delay

    def get_discovery_cache(self, cache_key: str) -> dict[str, object] | None:
        from datetime import UTC, datetime

        now_iso = datetime.now(UTC).isoformat(timespec="seconds")
        with self.connect() as db:
            row = db.execute(
                "SELECT payload_json, expires_at FROM music_discovery_cache WHERE cache_key=?",
                (cache_key,),
            ).fetchone()
        if not row or str(row["expires_at"]) <= now_iso:
            return None
        try:
            data = json.loads(row["payload_json"])
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            return None

    def set_discovery_cache(
        self, cache_key: str, payload: dict[str, object], *, ttl_hours: int = 6
    ) -> None:
        from datetime import UTC, datetime, timedelta

        now = datetime.now(UTC)
        expires = now + timedelta(hours=max(1, ttl_hours))
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO music_discovery_cache"
                "(cache_key, payload_json, expires_at, updated_at) VALUES(?,?,?,?)",
                (
                    cache_key,
                    json.dumps(payload, ensure_ascii=False),
                    expires.isoformat(timespec="seconds"),
                    now.isoformat(timespec="seconds"),
                ),
            )

    def next_query_cursor(self, cursor_key: str, pool_size: int) -> int:
        from reelstudio.music.models import utc_now

        size = max(1, pool_size)
        with self.connect() as db:
            row = db.execute(
                "SELECT next_index FROM music_query_cursors WHERE cursor_key=?", (cursor_key,)
            ).fetchone()
            current = int(row[0]) % size if row else 0
            db.execute(
                "INSERT OR REPLACE INTO music_query_cursors(cursor_key, next_index, updated_at) "
                "VALUES(?,?,?)",
                (cursor_key, (current + 1) % size, utc_now()),
            )
        return current

    def record_music_usage(
        self,
        *,
        track_id: str,
        title: str,
        artist: str,
        reel_id: str,
        source_type: str = "live_discovery",
        used_at: str | None = None,
    ) -> None:
        from reelstudio.music.models import utc_now

        ident = f"{title.strip().casefold()}|{artist.strip().casefold()}"
        artist_key = artist.strip().casefold()
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO music_usage_memory"
                "(track_id, identity_key, artist_key, reel_id, source_type, used_at) "
                "VALUES(?,?,?,?,?,?)",
                (track_id, ident, artist_key, reel_id, source_type, used_at or utc_now()),
            )

    def recent_used_track_ids(self, limit: int = 60) -> tuple[str, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT track_id FROM music_usage_memory ORDER BY usage_id DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        return tuple(str(r[0]) for r in rows if r[0])

    def recent_used_identity_keys(self, limit: int = 60) -> tuple[str, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT identity_key FROM music_usage_memory ORDER BY usage_id DESC LIMIT ?",
                (max(1, min(limit, 500)),),
            ).fetchall()
        return tuple(str(r[0]) for r in rows if r[0])

    def recent_used_artists(self, limit: int = 12) -> tuple[str, ...]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT artist_key FROM music_usage_memory ORDER BY usage_id DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return tuple(str(r[0]) for r in rows if r[0])

    def backfill_music_usage_from_manifests(self, project_root: Path) -> int:
        """Seed permanent song cooldown memory from existing packaged Reel manifests."""
        manifests = sorted(
            (project_root / "references" / "reports" / "pipeline").rglob("manifest.json")
        )
        added = 0
        for m in manifests:
            if "packages" not in str(m):
                continue
            try:
                data = json.loads(m.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            rec = data.get("music_recommendation") or {}
            opts = rec.get("options") or []
            if not opts or not opts[0].get("track_title"):
                continue
            opt = opts[0]
            opt_id = str(opt.get("option_id") or "")
            track_id = (
                opt_id.rsplit("-track-", 1)[-1]
                if "-track-" in opt_id
                else f"apple-in-{opt.get('metadata_source_id') or ''}"
            )
            reel_id = f"{data.get('candidate_id')}:{data.get('revision_id')}"
            with self.connect() as db:
                cur = db.execute(
                    "INSERT OR IGNORE INTO music_usage_memory"
                    "(track_id, identity_key, artist_key, reel_id, source_type, used_at) "
                    "VALUES(?,?,?,?,?,?)",
                    (
                        track_id,
                        f"{str(opt.get('track_title', '')).strip().casefold()}|"
                        f"{str(opt.get('artist_name', '')).strip().casefold()}",
                        str(opt.get("artist_name") or "").strip().casefold(),
                        reel_id,
                        "historical_backfill",
                        str(rec.get("created_at") or utc_now_fallback()),
                    ),
                )
                added += cur.rowcount
        return added


def utc_now_fallback() -> str:
    from reelstudio.music.models import utc_now

    return utc_now()
