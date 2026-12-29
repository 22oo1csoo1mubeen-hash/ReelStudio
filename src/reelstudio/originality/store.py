"""Persistent local creative memory, lifecycle events and transparent owner overrides."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.originality.engine import OriginalityEvaluation
from reelstudio.originality.models import CreativeFingerprint

LIFECYCLE_STATES = {"generated", "evaluated", "rejected", "selected", "exported", "published"}


class CreativeMemory:
    """Store fingerprints and decisions in the existing ignored intelligence database."""

    def __init__(self, project_root: Path) -> None:
        self.path = project_root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS creative_fingerprints(
                    fingerprint_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    latest_state TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    fingerprint_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_creative_fingerprint_created
                    ON creative_fingerprints(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_creative_fingerprint_state
                    ON creative_fingerprints(latest_state, created_at DESC);
                CREATE TABLE IF NOT EXISTS creative_lifecycle_events(
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    note TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(fingerprint_id) REFERENCES creative_fingerprints(fingerprint_id)
                      ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_creative_lifecycle_state
                    ON creative_lifecycle_events(state, created_at DESC);
                CREATE TABLE IF NOT EXISTS originality_evaluations(
                    evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint_id TEXT NOT NULL,
                    evaluated_at TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    FOREIGN KEY(fingerprint_id) REFERENCES creative_fingerprints(fingerprint_id)
                      ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_originality_eval_fingerprint
                    ON originality_evaluations(fingerprint_id, evaluated_at DESC);
                CREATE TABLE IF NOT EXISTS originality_owner_overrides(
                    override_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    fingerprint_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(fingerprint_id) REFERENCES creative_fingerprints(fingerprint_id)
                      ON DELETE CASCADE
                );
                """
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def save_fingerprint(
        self, fingerprint: CreativeFingerprint, *, state: str = "generated"
    ) -> None:
        if state not in LIFECYCLE_STATES:
            raise ValueError("Unsupported creative lifecycle state.")
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self.connect() as db:
            db.execute(
                """INSERT INTO creative_fingerprints VALUES(?,?,?,?,?)
                   ON CONFLICT(fingerprint_id) DO UPDATE SET
                   provenance=excluded.provenance, fingerprint_json=excluded.fingerprint_json""",
                (
                    fingerprint.fingerprint_id,
                    fingerprint.created_at,
                    state,
                    fingerprint.provenance,
                    fingerprint.to_json(),
                ),
            )
            existing = db.execute(
                "SELECT state FROM creative_lifecycle_events WHERE fingerprint_id=? "
                "ORDER BY event_id DESC LIMIT 1",
                (fingerprint.fingerprint_id,),
            ).fetchone()
            if existing is None:
                self._insert_state(db, fingerprint.fingerprint_id, state, now, "")

    @staticmethod
    def _insert_state(
        db: sqlite3.Connection, fingerprint_id: str, state: str, created_at: str, note: str
    ) -> None:
        db.execute(
            "INSERT INTO creative_lifecycle_events(fingerprint_id,state,created_at,note) "
            "VALUES(?,?,?,?)",
            (fingerprint_id, state, created_at, note[:500]),
        )
        db.execute(
            "UPDATE creative_fingerprints SET latest_state=? WHERE fingerprint_id=?",
            (state, fingerprint_id),
        )

    def record_state(self, fingerprint_id: str, state: str, note: str = "") -> None:
        if state not in LIFECYCLE_STATES:
            raise ValueError(
                "Lifecycle must be generated, evaluated, rejected, selected, exported, "
                "or published."
            )
        if len(note) > 500:
            raise ValueError("Lifecycle note must be 500 characters or fewer.")
        with self.connect() as db:
            if not db.execute(
                "SELECT 1 FROM creative_fingerprints WHERE fingerprint_id=?", (fingerprint_id,)
            ).fetchone():
                raise ValueError("Unknown creative fingerprint.")
            self._insert_state(
                db, fingerprint_id, state, datetime.now(UTC).isoformat(timespec="seconds"), note
            )

    def get(self, fingerprint_id: str) -> CreativeFingerprint | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT fingerprint_json FROM creative_fingerprints WHERE fingerprint_id=?",
                (fingerprint_id,),
            ).fetchone()
        if row is None:
            return None
        return CreativeFingerprint.from_dict(json.loads(row[0]))

    def history(
        self,
        *,
        limit: int | None = 30,
        days: int = 3650,
        states: tuple[str, ...] = ("selected", "exported", "published"),
        include_rejected: bool = False,
    ) -> list[CreativeFingerprint]:
        if (limit is not None and limit < 1) or not 1 <= days <= 36500:
            raise ValueError("History limits must be within supported bounds.")
        valid_states = tuple(state for state in states if state in LIFECYCLE_STATES)
        if include_rejected:
            valid_states = tuple(dict.fromkeys((*valid_states, "rejected")))
        if not valid_states:
            return []
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        placeholders = ",".join("?" for _ in valid_states)
        limit_sql = " LIMIT ?" if limit is not None else ""
        params: list[object] = [cutoff, *valid_states]
        if limit is not None:
            params.append(limit)
        query = f"""
            SELECT fingerprint_json FROM creative_fingerprints
            WHERE created_at>=? AND latest_state IN ({placeholders})
            ORDER BY created_at DESC{limit_sql}
        """
        with self.connect() as db:
            rows = db.execute(query, tuple(params)).fetchall()
        return [CreativeFingerprint.from_dict(json.loads(row[0])) for row in rows]

    def recent_all(self, *, limit: int = 100, days: int = 3650) -> list[CreativeFingerprint]:
        if not 1 <= limit <= 1000 or not 1 <= days <= 36500:
            raise ValueError("History limits must be within supported bounds.")
        cutoff = (datetime.now(UTC) - timedelta(days=days)).isoformat(timespec="seconds")
        with self.connect() as db:
            rows = db.execute(
                "SELECT fingerprint_json FROM creative_fingerprints WHERE created_at>=? "
                "AND latest_state NOT IN ('rejected') ORDER BY created_at DESC LIMIT ?",
                (cutoff, limit),
            ).fetchall()
        return [CreativeFingerprint.from_dict(json.loads(row[0])) for row in rows]

    def save_evaluation(self, evaluation: OriginalityEvaluation) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO originality_evaluations(fingerprint_id,evaluated_at,result_json) "
                "VALUES(?,?,?)",
                (
                    evaluation.fingerprint_id,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    json.dumps(evaluation.to_dict(), ensure_ascii=False),
                ),
            )

    def latest_evaluation(self, fingerprint_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT result_json FROM originality_evaluations WHERE fingerprint_id=? "
                "ORDER BY evaluated_at DESC LIMIT 1",
                (fingerprint_id,),
            ).fetchone()
        return json.loads(row[0]) if row else None

    def recent_evaluations(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 1000:
            raise ValueError("Evaluation retrieval limit must be between 1 and 1000.")
        with self.connect() as db:
            rows = db.execute(
                "SELECT fingerprint_id,evaluated_at,result_json FROM originality_evaluations "
                "ORDER BY evaluated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            try:
                result = json.loads(row["result_json"])
            except (TypeError, json.JSONDecodeError):
                continue
            results.append(
                {
                    "fingerprint_id": str(row["fingerprint_id"]),
                    "evaluated_at": str(row["evaluated_at"]),
                    "decision": result.get("decision", "unknown"),
                    "matches": result.get("matches", []),
                    "guidance": result.get("guidance", []),
                }
            )
        return results

    def override(self, fingerprint_id: str, decision: str, rationale: str) -> None:
        if decision not in {"pass", "warning", "review_required", "reject"}:
            raise ValueError("Override decision must be pass, warning, review_required, or reject.")
        rationale = rationale.strip()
        if not rationale or len(rationale) > 500:
            raise ValueError("An owner override needs a 1–500 character rationale.")
        with self.connect() as db:
            if not db.execute(
                "SELECT 1 FROM creative_fingerprints WHERE fingerprint_id=?", (fingerprint_id,)
            ).fetchone():
                raise ValueError("Unknown creative fingerprint.")
            db.execute(
                "INSERT INTO originality_owner_overrides("
                "fingerprint_id,decision,rationale,created_at) "
                "VALUES(?,?,?,?)",
                (
                    fingerprint_id,
                    decision,
                    rationale,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                ),
            )

    def counts(self) -> dict[str, int]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT latest_state,COUNT(*) FROM creative_fingerprints GROUP BY latest_state"
            ).fetchall()
        return {str(row[0]): int(row[1]) for row in rows}
