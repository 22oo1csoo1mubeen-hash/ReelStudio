"""Append-only local assessment persistence in the existing intelligence database."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from reelstudio.quality.models import QualityAssessment


class QualityStore:
    def __init__(self, root: Path):
        self.path = root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """CREATE TABLE IF NOT EXISTS quality_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL,
                    rendered_asset_id TEXT,
                    stage TEXT NOT NULL,
                    version TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    assessed_at TEXT NOT NULL
                )"""
            )
            connection.execute(
                """CREATE INDEX IF NOT EXISTS idx_quality_candidate
                ON quality_assessments(candidate_id, assessed_at)"""
            )
            connection.execute(
                """CREATE TABLE IF NOT EXISTS quality_feedback (
                    feedback_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    assessment_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=20)
        connection.execute("PRAGMA journal_mode=WAL")
        return connection

    def save(self, assessment: QualityAssessment) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO quality_assessments VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    assessment.assessment_id,
                    assessment.candidate_id,
                    assessment.rendered_asset_id,
                    assessment.stage,
                    assessment.version,
                    assessment.decision,
                    json.dumps(assessment.to_dict(), ensure_ascii=False, sort_keys=True),
                    assessment.assessed_at,
                ),
            )

    def latest(self, candidate_id: str | None = None) -> dict[str, object] | None:
        with self._connect() as connection:
            if candidate_id:
                row = connection.execute(
                    "SELECT payload_json FROM quality_assessments WHERE candidate_id=? "
                    "ORDER BY assessed_at DESC LIMIT 1",
                    (candidate_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT payload_json FROM quality_assessments ORDER BY assessed_at DESC LIMIT 1"
                ).fetchone()
        return json.loads(row[0]) if row else None

    def count(self) -> int:
        with self._connect() as connection:
            return int(connection.execute("SELECT count(*) FROM quality_assessments").fetchone()[0])

    def record_feedback(self, assessment_id: str, decision: str, reason: str) -> None:
        if decision not in {"accepted", "rejected", "needs_changes"} or not reason.strip():
            raise ValueError(
                "Feedback needs an accepted/rejected/needs_changes decision and reason."
            )
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM quality_assessments WHERE assessment_id=?", (assessment_id,)
            ).fetchone()
            if not exists:
                raise ValueError("Assessment ID was not found.")
            connection.execute(
                "INSERT INTO quality_feedback(assessment_id, decision, reason) VALUES (?, ?, ?)",
                (assessment_id, decision, reason.strip()[:1000]),
            )
