"""Transactional schedule settings, execution ledger and cross-process lease."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.scheduling.models import ScheduleConfig


class ScheduleConflict(RuntimeError):
    """Another execution currently owns the scheduler lease."""


class ScheduleStore:
    def __init__(self, root: Path) -> None:
        self.path = root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS schedule_settings (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    settings_json TEXT NOT NULL, updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS schedule_executions (
                    execution_id TEXT PRIMARY KEY, occurrence_key TEXT NOT NULL UNIQUE,
                    local_date TEXT NOT NULL, intended_at TEXT NOT NULL,
                    trigger_source TEXT NOT NULL,
                    state TEXT NOT NULL, session_id TEXT, started_at TEXT NOT NULL,
                    completed_at TEXT, requested_quantity INTEGER NOT NULL,
                    config_json TEXT NOT NULL,
                    selected_count INTEGER NOT NULL DEFAULT 0,
                    attempt_count INTEGER NOT NULL DEFAULT 1,
                    recovery_count INTEGER NOT NULL DEFAULT 0, resource_json TEXT NOT NULL,
                    error_code TEXT, error_message TEXT, lease_owner TEXT NOT NULL,
                    lease_until TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_schedule_execution_date
                    ON schedule_executions(local_date, started_at);
                """
            )
            columns = {str(row[1]) for row in db.execute("PRAGMA table_info(schedule_executions)")}
            if "config_json" not in columns:
                db.execute(
                    "ALTER TABLE schedule_executions ADD COLUMN config_json "
                    "TEXT NOT NULL DEFAULT '{}'"
                )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=30000")
        return db

    def config(self) -> ScheduleConfig:
        with self.connect() as db:
            row = db.execute(
                "SELECT settings_json FROM schedule_settings WHERE singleton=1"
            ).fetchone()
        return ScheduleConfig.from_dict(json.loads(row[0])) if row else ScheduleConfig()

    def save_config(self, config: ScheduleConfig) -> None:
        value = json.dumps(config.validated().to_dict(), sort_keys=True)
        with self.connect() as db:
            db.execute(
                "INSERT INTO schedule_settings VALUES(1,?,?) "
                "ON CONFLICT(singleton) DO UPDATE SET settings_json=excluded.settings_json, "
                "updated_at=excluded.updated_at",
                (value, _now()),
            )

    def claim(
        self,
        *,
        execution_id: str,
        occurrence_key: str,
        local_date: str,
        intended_at: str,
        trigger_source: str,
        quantity: int,
        config_json: str,
        owner: str,
        retry_limit: int,
    ) -> tuple[dict[str, Any], bool]:
        now = datetime.now(UTC)
        lease_until = (now + timedelta(seconds=90)).isoformat()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM schedule_executions WHERE occurrence_key=?", (occurrence_key,)
            ).fetchone()
            if row:
                existing = _row(row)
                if existing["state"] == "completed" or existing["state"] == "blocked":
                    db.rollback()
                    return existing, False
                if existing["state"] == "running" and existing["lease_until"] > now.isoformat():
                    db.rollback()
                    return existing, False
                if existing["attempt_count"] > retry_limit:
                    db.execute(
                        "UPDATE schedule_executions SET state='failed',completed_at=?, "
                        "error_code='retry_limit',error_message='Bounded retry limit reached', "
                        "lease_until=? WHERE execution_id=?",
                        (_now(), _now(), existing["execution_id"]),
                    )
                    db.commit()
                    return self.execution(existing["execution_id"]), False  # type: ignore[return-value]
                db.execute(
                    "UPDATE schedule_executions SET state='running',lease_owner=?,lease_until=?,"
                    "attempt_count=attempt_count+1,recovery_count=recovery_count+1,"
                    "completed_at=NULL "
                    "WHERE execution_id=?",
                    (owner, lease_until, existing["execution_id"]),
                )
                db.commit()
                return self.execution(existing["execution_id"]), True  # type: ignore[return-value]
            active = db.execute(
                "SELECT * FROM schedule_executions WHERE state='running' AND lease_until>? "
                "ORDER BY started_at DESC LIMIT 1",
                (now.isoformat(),),
            ).fetchone()
            if active:
                db.rollback()
                raise ScheduleConflict("Another ReelStudio generation is already running.")
            db.execute(
                "INSERT INTO schedule_executions VALUES(?,?,?,?,?,'running',NULL,?,NULL,?,?"
                ",0,1,0,'{}',NULL,NULL,?,?)",
                (
                    execution_id,
                    occurrence_key,
                    local_date,
                    intended_at,
                    trigger_source,
                    now.isoformat(),
                    quantity,
                    config_json,
                    owner,
                    lease_until,
                ),
            )
            db.commit()
        result = self.execution(execution_id)
        if result is None:
            raise RuntimeError("Scheduled execution was not persisted.")
        return result, True

    def set_session(self, execution_id: str, session_id: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE schedule_executions SET session_id=? WHERE execution_id=?",
                (session_id, execution_id),
            )

    def heartbeat(self, execution_id: str, owner: str) -> None:
        lease_until = (datetime.now(UTC) + timedelta(seconds=90)).isoformat()
        with self.connect() as db:
            db.execute(
                "UPDATE schedule_executions SET lease_until=? WHERE execution_id=? "
                "AND state='running' AND lease_owner=?",
                (lease_until, execution_id, owner),
            )

    def finish(
        self,
        execution_id: str,
        state: str,
        *,
        selected: int = 0,
        resource: dict[str, Any] | None = None,
        error_code: str | None = None,
        error_message: str | None = None,
    ) -> None:
        if state not in {"completed", "failed", "blocked", "interrupted"}:
            raise ValueError("Unsupported schedule execution state.")
        with self.connect() as db:
            db.execute(
                "UPDATE schedule_executions SET state=?,completed_at=?,selected_count=?,"
                "resource_json=?,error_code=?,error_message=?,lease_until=? WHERE execution_id=?",
                (
                    state,
                    _now(),
                    selected,
                    json.dumps(resource or {}, sort_keys=True),
                    error_code,
                    error_message[:500] if error_message else None,
                    _now(),
                    execution_id,
                ),
            )

    def mark_missed(
        self,
        *,
        execution_id: str,
        occurrence_key: str,
        local_date: str,
        intended_at: str,
        trigger_source: str,
        quantity: int,
        config_json: str,
        error_code: str,
        error_message: str,
    ) -> dict[str, Any]:
        """Persist a skipped occurrence once so the UI does not lose the missed run."""
        now = _now()
        with self.connect() as db:
            db.execute(
                "INSERT OR IGNORE INTO schedule_executions "
                "(execution_id,occurrence_key,local_date,intended_at,trigger_source,state,"
                "session_id,started_at,completed_at,requested_quantity,config_json,selected_count,"
                "attempt_count,recovery_count,resource_json,error_code,error_message,lease_owner,"
                "lease_until) VALUES(?,?,?,?,?,'missed',NULL,?,?,?, ?,0,0,0,'{}',?,?,?,?)",
                (
                    execution_id,
                    occurrence_key,
                    local_date,
                    intended_at,
                    trigger_source,
                    now,
                    now,
                    quantity,
                    config_json,
                    error_code,
                    error_message[:500],
                    "",
                    now,
                ),
            )
        value = self.by_occurrence(occurrence_key)
        if value is None:
            raise RuntimeError("Missed schedule occurrence was not persisted.")
        return value

    def execution(self, execution_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM schedule_executions WHERE execution_id=?", (execution_id,)
            ).fetchone()
        return _row(row) if row else None

    def by_occurrence(self, key: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM schedule_executions WHERE occurrence_key=?", (key,)
            ).fetchone()
        return _row(row) if row else None

    def latest(self) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM schedule_executions ORDER BY started_at DESC LIMIT 1"
            ).fetchone()
        return _row(row) if row else None

    def recent(self, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT * FROM schedule_executions ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [_row(row) for row in rows]


class PipelineOperationLock:
    """Short-lease SQLite lock shared by UI, CLI and scheduled pipeline processes."""

    def __init__(self, root: Path, lease_seconds: int = 45) -> None:
        self.path = root / "data" / "intelligence.sqlite3"
        self.lease_seconds = lease_seconds
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS pipeline_operation_lock ("
                "singleton INTEGER PRIMARY KEY CHECK(singleton=1), owner TEXT NOT NULL, "
                "pid INTEGER NOT NULL, lease_until TEXT NOT NULL)"
            )

    def acquire(self, owner: str) -> bool:
        now = datetime.now(UTC)
        lease = (now + timedelta(seconds=self.lease_seconds)).isoformat()
        with sqlite3.connect(self.path, timeout=30, isolation_level=None) as db:
            db.execute("PRAGMA busy_timeout=30000")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT owner,lease_until FROM pipeline_operation_lock WHERE singleton=1"
            ).fetchone()
            if row and row[0] != owner and row[1] > now.isoformat():
                db.rollback()
                return False
            db.execute(
                "INSERT INTO pipeline_operation_lock VALUES(1,?,?,?) "
                "ON CONFLICT(singleton) DO UPDATE SET owner=excluded.owner, "
                "pid=excluded.pid,lease_until=excluded.lease_until",
                (owner, os.getpid(), lease),
            )
            db.commit()
        return True

    def heartbeat(self, owner: str) -> None:
        lease = (datetime.now(UTC) + timedelta(seconds=self.lease_seconds)).isoformat()
        with sqlite3.connect(self.path, timeout=30) as db:
            db.execute(
                "UPDATE pipeline_operation_lock SET lease_until=? WHERE singleton=1 AND owner=?",
                (lease, owner),
            )

    def release(self, owner: str) -> None:
        with sqlite3.connect(self.path, timeout=30) as db:
            db.execute(
                "DELETE FROM pipeline_operation_lock WHERE singleton=1 AND owner=?", (owner,)
            )

    @contextmanager
    def hold(self):
        import uuid

        owner = str(uuid.uuid4())
        if not self.acquire(owner):
            raise ScheduleConflict("Another ReelStudio pipeline operation is already running.")
        stopped = threading.Event()

        def pulse() -> None:
            while not stopped.wait(max(1, self.lease_seconds // 3)):
                self.heartbeat(owner)

        thread = threading.Thread(target=pulse, name="reelstudio-pipeline-lock", daemon=True)
        thread.start()
        try:
            yield
        finally:
            stopped.set()
            thread.join(timeout=2)
            self.release(owner)


def _row(row: sqlite3.Row) -> dict[str, Any]:
    value = dict(row)
    value["resource"] = json.loads(value.pop("resource_json"))
    if value.get("config_json"):
        value["config"] = json.loads(value["config_json"])
    return value


def _now() -> str:
    return datetime.now(UTC).isoformat()
