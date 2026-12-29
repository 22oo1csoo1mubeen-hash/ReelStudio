"""Additive private persistence for versioned pipeline sessions and recovery events."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.reliability.logging import log_pipeline_transition


class PipelineStore:
    def __init__(self, project_root: Path) -> None:
        self.path = project_root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS pipeline_sessions (
                    session_id TEXT PRIMARY KEY, schema_version INTEGER NOT NULL,
                    mode TEXT NOT NULL, status TEXT NOT NULL, config_json TEXT NOT NULL,
                    state_json TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS pipeline_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES pipeline_sessions(session_id),
                    stage TEXT NOT NULL, operation_key TEXT NOT NULL, status TEXT NOT NULL,
                    payload_json TEXT NOT NULL, created_at TEXT NOT NULL,
                    UNIQUE(session_id, operation_key)
                );
                CREATE INDEX IF NOT EXISTS idx_pipeline_events_session
                    ON pipeline_events(session_id,event_id);
                CREATE TABLE IF NOT EXISTS pipeline_event_history (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL REFERENCES pipeline_sessions(session_id),
                    stage TEXT NOT NULL, operation_key TEXT NOT NULL, status TEXT NOT NULL,
                    payload_json TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_pipeline_event_history_session
                    ON pipeline_event_history(session_id,event_id);
                """
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def create(self, session_id: str, mode: str, config: dict[str, Any]) -> None:
        now = _now()
        with self.connect() as db:
            db.execute(
                "INSERT INTO pipeline_sessions VALUES(?,?,?,?,?,?,?,?)",
                (
                    session_id,
                    1,
                    mode,
                    "running",
                    json.dumps(config, ensure_ascii=False),
                    "{}",
                    now,
                    now,
                ),
            )

    def session(self, session_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM pipeline_sessions WHERE session_id=?", (session_id,)
            ).fetchone()
        if row is None:
            return None
        value = dict(row)
        value["config"] = json.loads(value.pop("config_json"))
        value["state"] = json.loads(value.pop("state_json"))
        return value

    def latest(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT session_id FROM pipeline_sessions ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        return self.session(str(row[0])) if row else None

    def recent_sessions(self, limit: int = 20) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("Session listing limit must be between 1 and 100.")
        with self.connect() as db:
            rows = db.execute(
                "SELECT session_id FROM pipeline_sessions "
                "ORDER BY created_at DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [session for row in rows if (session := self.session(str(row[0])))]

    def event(self, session_id: str, operation_key: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM pipeline_events WHERE session_id=? AND operation_key=?",
                (session_id, operation_key),
            ).fetchone()
        if row is None:
            return None
        value = dict(row)
        value["payload"] = json.loads(value.pop("payload_json"))
        return value

    def events(self, session_id: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM pipeline_events WHERE session_id=? ORDER BY event_id",
                (session_id,),
            ).fetchall()
        output = []
        for row in rows:
            value = dict(row)
            value["payload"] = json.loads(value.pop("payload_json"))
            output.append(value)
        return output

    def history(self, session_id: str) -> list[dict[str, Any]]:
        """Return append-only operation transitions in chronological insertion order."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM pipeline_event_history WHERE session_id=? ORDER BY event_id",
                (session_id,),
            ).fetchall()
        return [{**dict(row), "payload": json.loads(row["payload_json"])} for row in rows]

    def record(
        self,
        session_id: str,
        stage: str,
        operation_key: str,
        status: str,
        payload: dict[str, Any],
    ) -> None:
        with self.connect() as db:
            now = _now()
            db.execute(
                "INSERT INTO pipeline_events(session_id,stage,operation_key,status,payload_json,"
                "created_at) VALUES(?,?,?,?,?,?) ON CONFLICT(session_id,operation_key) DO UPDATE "
                "SET status=excluded.status,payload_json=excluded.payload_json,"
                "created_at=excluded.created_at",
                (
                    session_id,
                    stage,
                    operation_key,
                    status,
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            db.execute(
                "INSERT INTO pipeline_event_history(session_id,stage,operation_key,status,"
                "payload_json,created_at) VALUES(?,?,?,?,?,?)",
                (
                    session_id,
                    stage,
                    operation_key,
                    status,
                    json.dumps(payload, ensure_ascii=False, sort_keys=True),
                    now,
                ),
            )
            db.execute(
                "UPDATE pipeline_sessions SET updated_at=? WHERE session_id=?",
                (now, session_id),
            )
        log_pipeline_transition(
            self.path.parent.parent,
            session_id=session_id,
            stage=stage,
            status=status,
            payload=payload,
        )

    def finish(self, session_id: str, status: str, state: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE pipeline_sessions SET status=?,state_json=?,updated_at=? "
                "WHERE session_id=?",
                (status, json.dumps(state, ensure_ascii=False), _now(), session_id),
            )


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
