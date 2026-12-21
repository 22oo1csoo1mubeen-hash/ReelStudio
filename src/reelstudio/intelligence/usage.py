"""Private persistent request reservations and provider usage accounting."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path


class UsageLedger:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS intelligence_requests (
                    request_id INTEGER PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    task TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempt_count INTEGER NOT NULL DEFAULT 0,
                    estimated_input_tokens INTEGER NOT NULL,
                    estimated_output_token_reservation INTEGER NOT NULL DEFAULT 0,
                    reported_input_tokens INTEGER,
                    reported_output_tokens INTEGER,
                    latency_ms INTEGER,
                    http_status INTEGER,
                    error_code TEXT
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_intelligence_day "
                "ON intelligence_requests(created_at)"
            )
            columns = {row[1] for row in db.execute("PRAGMA table_info(intelligence_requests)")}
            if "estimated_output_token_reservation" not in columns:
                db.execute(
                    "ALTER TABLE intelligence_requests ADD COLUMN "
                    "estimated_output_token_reservation INTEGER NOT NULL DEFAULT 0"
                )
            db.execute(
                """CREATE TABLE IF NOT EXISTS intelligence_provider_state (
                    provider TEXT PRIMARY KEY,
                    next_request_at REAL NOT NULL DEFAULT 0,
                    cooldown_until REAL NOT NULL DEFAULT 0
                )"""
            )

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def reserve(
        self,
        provider: str,
        model: str,
        task: str,
        estimated_tokens: int,
        output_reservation: int,
        daily_limit: int,
    ) -> int:
        today = datetime.now(UTC).date().isoformat()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                """SELECT COUNT(*) FROM intelligence_requests
                   WHERE substr(created_at,1,10)=? AND provider=?""",
                (today, provider),
            ).fetchone()[0]
            if count >= daily_limit:
                raise RuntimeError("Local daily request budget is exhausted")
            cursor = db.execute(
                """INSERT INTO intelligence_requests
                   (created_at,provider,model,task,status,estimated_input_tokens,estimated_output_token_reservation)
                   VALUES (?,?,?,?,?,?,?)""",
                (
                    datetime.now(UTC).isoformat(),
                    provider,
                    model,
                    task,
                    "reserved",
                    estimated_tokens,
                    output_reservation,
                ),
            )
            return int(cursor.lastrowid)

    def cooldown_remaining(self, provider: str) -> float:
        import time

        with self.connect() as db:
            row = db.execute(
                "SELECT cooldown_until FROM intelligence_provider_state WHERE provider=?",
                (provider,),
            ).fetchone()
        return max(0.0, float(row[0]) - time.time()) if row else 0.0

    def schedule_attempt(self, provider: str, minimum_interval_seconds: float) -> float:
        """Reserve a provider request slot across concurrent processes and CLI runs."""
        import time

        now = time.time()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT next_request_at FROM intelligence_provider_state WHERE provider=?",
                (provider,),
            ).fetchone()
            scheduled = max(now, float(row[0]) if row else 0.0)
            db.execute(
                """INSERT INTO intelligence_provider_state(provider,next_request_at,cooldown_until)
                   VALUES (?,?,0) ON CONFLICT(provider)
                   DO UPDATE SET next_request_at=excluded.next_request_at""",
                (provider, scheduled + minimum_interval_seconds),
            )
            return max(0.0, scheduled - now)

    def set_cooldown(self, provider: str, seconds: float) -> None:
        import time

        with self.connect() as db:
            db.execute(
                """INSERT INTO intelligence_provider_state(provider,next_request_at,cooldown_until)
                   VALUES (?,0,?) ON CONFLICT(provider)
                   DO UPDATE SET cooldown_until=excluded.cooldown_until""",
                (provider, time.time() + max(1.0, seconds)),
            )

    def attempt(self, request_id: int) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE intelligence_requests SET attempt_count=attempt_count+1 WHERE request_id=?",
                (request_id,),
            )

    def finish(
        self,
        request_id: int,
        *,
        status: str,
        latency_ms: int,
        reported_input_tokens: int | None = None,
        reported_output_tokens: int | None = None,
        http_status: int | None = None,
        error_code: str | None = None,
    ) -> None:
        with self.connect() as db:
            db.execute(
                """UPDATE intelligence_requests SET status=?,latency_ms=?,reported_input_tokens=?,
                   reported_output_tokens=?,http_status=?,error_code=? WHERE request_id=?""",
                (
                    status,
                    latency_ms,
                    reported_input_tokens,
                    reported_output_tokens,
                    http_status,
                    error_code,
                    request_id,
                ),
            )

    def summary(self, *, day: str | None = None, provider: str | None = None) -> dict[str, int]:
        day = day or datetime.now(UTC).date().isoformat()
        provider_clause = " AND provider=?" if provider else ""
        parameters = (day, provider) if provider else (day,)
        with self.connect() as db:
            row = db.execute(
                """SELECT COUNT(*) reservations,
                   SUM(status='success') successful,
                   SUM(status='failed') failed,
                   SUM(status='reserved') pending,
                   SUM(COALESCE(reported_input_tokens,0)) reported_input_tokens,
                   SUM(COALESCE(reported_output_tokens,0)) reported_output_tokens,
                   SUM(estimated_input_tokens) estimated_input_tokens,
                   SUM(estimated_output_token_reservation) reserved_output_tokens
                   FROM intelligence_requests WHERE substr(created_at,1,10)=?"""
                + provider_clause,
                parameters,
            ).fetchone()
        return {key: int(row[key] or 0) for key in row.keys()}
