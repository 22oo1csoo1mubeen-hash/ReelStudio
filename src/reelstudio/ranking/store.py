"""Append-only local ranking sessions, revisions and correction attempts."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.ranking.models import CandidateRecord, RankingSession


class RankingStore:
    """Persist Phase 18 state in the existing ignored intelligence database."""

    def __init__(self, root: Path) -> None:
        self.path = root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS ranking_sessions(
                    session_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ranking_session_history(
                    snapshot_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    saved_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES ranking_sessions(session_id)
                );
                CREATE TABLE IF NOT EXISTS ranking_revisions(
                    revision_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL,
                    parent_revision_id TEXT,
                    created_at TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES ranking_sessions(session_id)
                );
                CREATE INDEX IF NOT EXISTS idx_ranking_revision_candidate
                    ON ranking_revisions(candidate_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS ranking_corrections(
                    action_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES ranking_sessions(session_id)
                );
                CREATE INDEX IF NOT EXISTS idx_ranking_correction_candidate
                    ON ranking_corrections(session_id,candidate_id,attempt);
                CREATE TABLE IF NOT EXISTS ranking_correction_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    action_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                """
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def save_session(self, session: RankingSession) -> None:
        payload = session.to_json()
        with self.connect() as db:
            db.execute(
                "INSERT INTO ranking_sessions VALUES(?,?,?,?,?) "
                "ON CONFLICT(session_id) DO UPDATE SET status=excluded.status,"
                "payload_json=excluded.payload_json",
                (session.session_id, session.created_at, session.status, session.mode, payload),
            )
            db.execute(
                "INSERT OR IGNORE INTO ranking_session_history VALUES(?,?,?,?)",
                (
                    hashlib.sha256(payload.encode("utf-8")).hexdigest(),
                    session.session_id,
                    datetime.now(UTC).isoformat(timespec="microseconds"),
                    payload,
                ),
            )
            for record in session.candidate_records:
                db.execute(
                    "INSERT OR IGNORE INTO ranking_revisions VALUES(?,?,?,?,?,?)",
                    (
                        record.revision_id,
                        record.candidate_id,
                        record.parent_revision_id,
                        record.created_at,
                        session.session_id,
                        json.dumps(record.to_dict(), ensure_ascii=False, separators=(",", ":")),
                    ),
                )

    def save_revision(
        self, session_id: str, record: CandidateRecord, *, allow_replace: bool = False
    ) -> None:
        mode = "INSERT OR REPLACE" if allow_replace else "INSERT OR IGNORE"
        with self.connect() as db:
            if not db.execute(
                "SELECT 1 FROM ranking_sessions WHERE session_id=?", (session_id,)
            ).fetchone():
                raise ValueError("Ranking session does not exist.")
            db.execute(
                f"{mode} INTO ranking_revisions VALUES(?,?,?,?,?,?)",
                (
                    record.revision_id,
                    record.candidate_id,
                    record.parent_revision_id,
                    record.created_at,
                    session_id,
                    json.dumps(record.to_dict(), ensure_ascii=False, separators=(",", ":")),
                ),
            )

    def record_action(self, action: dict[str, Any], *, max_attempts: int = 3) -> None:
        session_id = str(action.get("session_id", ""))
        candidate_id = str(action.get("candidate_id", ""))
        attempt = int(action.get("attempt", 0))
        if not session_id or not candidate_id or not 1 <= attempt <= max_attempts:
            raise ValueError("Correction action is outside its session or attempt budget.")
        with self.connect() as db:
            count = db.execute(
                "SELECT COUNT(DISTINCT attempt) FROM ranking_corrections "
                "WHERE session_id=? AND candidate_id=?",
                (session_id, candidate_id),
            ).fetchone()[0]
            prior_rows = db.execute(
                "SELECT attempt,payload_json FROM ranking_corrections "
                "WHERE session_id=? AND candidate_id=?",
                (session_id, candidate_id),
            ).fetchall()
            existing_action = db.execute(
                "SELECT 1 FROM ranking_corrections WHERE action_id=?", (action["action_id"],)
            ).fetchone()
            known_attempts = {int(row[0]) for row in prior_rows}
            if not existing_action and attempt not in known_attempts and attempt != count + 1:
                raise ValueError("Correction attempts must advance sequentially without skipping.")
            if not existing_action and count >= max_attempts and attempt not in known_attempts:
                raise ValueError("Candidate correction attempt limit is exhausted.")
            rerender_count = sum(
                1
                for row in prior_rows
                if json.loads(row[1]).get("rerender_required") is True
                and json.loads(row[1]).get("status") in {"applied", "verified"}
            )
            if (
                not existing_action
                and action.get("rerender_required") is True
                and rerender_count >= 2
            ):
                raise ValueError("Candidate rerender limit is exhausted.")
            db.execute(
                "INSERT INTO ranking_corrections VALUES(?,?,?,?,?,?,?,?) "
                "ON CONFLICT(action_id) DO UPDATE SET status=excluded.status,"
                "payload_json=excluded.payload_json",
                (
                    action["action_id"],
                    session_id,
                    candidate_id,
                    action["source_revision_id"],
                    attempt,
                    action.get("status", "planned"),
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    json.dumps(action, ensure_ascii=False, separators=(",", ":")),
                ),
            )
            db.execute(
                "INSERT INTO ranking_correction_events(action_id,status,created_at,payload_json) "
                "VALUES(?,?,?,?)",
                (
                    action["action_id"],
                    action.get("status", "planned"),
                    datetime.now(UTC).isoformat(timespec="microseconds"),
                    json.dumps(action, ensure_ascii=False, separators=(",", ":")),
                ),
            )

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload_json FROM ranking_sessions WHERE session_id=?", (session_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def latest_session(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload_json FROM ranking_sessions ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        return json.loads(row[0]) if row else None

    def revision_history(self, candidate_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM ranking_revisions WHERE candidate_id=? "
                "ORDER BY created_at,revision_id",
                (candidate_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def correction_history(self, session_id: str, candidate_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM ranking_corrections "
                "WHERE session_id=? AND candidate_id=? "
                "ORDER BY attempt",
                (session_id, candidate_id),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def session_corrections(self, session_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM ranking_corrections WHERE session_id=? "
                "ORDER BY candidate_id,attempt,created_at",
                (session_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def session_history(self, session_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM ranking_session_history WHERE session_id=? "
                "ORDER BY saved_at,snapshot_id",
                (session_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def action_events(self, action_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT payload_json FROM ranking_correction_events WHERE action_id=? "
                "ORDER BY event_id",
                (action_id,),
            ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def get_revision(self, revision_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload_json FROM ranking_revisions WHERE revision_id=?", (revision_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None

    def get_action(self, action_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT payload_json FROM ranking_corrections WHERE action_id=?", (action_id,)
            ).fetchone()
        return json.loads(row[0]) if row else None
