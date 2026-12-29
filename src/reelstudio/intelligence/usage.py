"""Private persistent request reservations and provider usage accounting."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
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
                columns.add("estimated_output_token_reservation")
            if "accounting_note" not in columns:
                db.execute("ALTER TABLE intelligence_requests ADD COLUMN accounting_note TEXT")
                columns.add("accounting_note")
            if "quota_day" not in columns:
                db.execute("ALTER TABLE intelligence_requests ADD COLUMN quota_day TEXT")
                columns.add("quota_day")
            for request_id, created_at in db.execute(
                "SELECT request_id,created_at FROM intelligence_requests WHERE quota_day IS NULL"
            ):
                instant = datetime.fromisoformat(created_at)
                if instant.tzinfo is None:
                    instant = instant.replace(tzinfo=UTC)
                db.execute(
                    "UPDATE intelligence_requests SET quota_day=? WHERE request_id=?",
                    (_pacific_quota_day(instant.astimezone(UTC)), request_id),
                )
            db.execute(
                """CREATE TABLE IF NOT EXISTS intelligence_provider_state (
                    provider TEXT PRIMARY KEY,
                    next_request_at REAL NOT NULL DEFAULT 0,
                    cooldown_until REAL NOT NULL DEFAULT 0
                )"""
            )
        self.reconcile_confirmed_pre_inference_failures()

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
        daily_limit: int | None,
    ) -> int:
        now = datetime.now(UTC)
        quota_day = _pacific_quota_day(now)
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count = db.execute(
                """SELECT COUNT(*) FROM intelligence_requests
                   WHERE quota_day=? AND provider=?
                     AND accounting_note IS NULL""",
                (quota_day, provider),
            ).fetchone()[0]
            if daily_limit is not None and count >= daily_limit:
                raise RuntimeError("Local daily request budget is exhausted")
            cursor = db.execute(
                """INSERT INTO intelligence_requests
                   (created_at,quota_day,provider,model,task,status,estimated_input_tokens,
                    estimated_output_token_reservation) VALUES (?,?,?,?,?,?,?,?)""",
                (
                    now.isoformat(),
                    quota_day,
                    provider,
                    model,
                    task,
                    "reserved",
                    estimated_tokens,
                    output_reservation,
                ),
            )
            return int(cursor.lastrowid)

    def reconcile_confirmed_pre_inference_failures(self) -> int:
        """Exclude only app-denied requests with definitive evidence inference never began."""
        with self.connect() as db:
            cursor = db.execute(
                """UPDATE intelligence_requests
                   SET accounting_note='confirmed_pre_inference_network_denial'
                   WHERE status='failed' AND error_code='network_permission_denied'
                     AND http_status IS NULL AND attempt_count>0 AND accounting_note IS NULL"""
            )
            return cursor.rowcount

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
        day = day or _pacific_quota_day(datetime.now(UTC))
        provider_clause = " AND provider=?" if provider else ""
        parameters = (day, provider) if provider else (day,)
        with self.connect() as db:
            row = db.execute(
                """SELECT SUM(accounting_note IS NULL) reservations,
                   SUM(status='success' AND accounting_note IS NULL) successful,
                   SUM(status='failed' AND accounting_note IS NULL) failed,
                   SUM(status='reserved' AND accounting_note IS NULL) pending,
                   SUM(COALESCE(reported_input_tokens,0)) reported_input_tokens,
                   SUM(COALESCE(reported_output_tokens,0)) reported_output_tokens,
                   SUM(CASE
                       WHEN accounting_note='confirmed_pre_inference_network_denial' THEN 0
                       WHEN status='success' AND reported_input_tokens IS NOT NULL
                           THEN reported_input_tokens
                       ELSE estimated_input_tokens END) estimated_input_tokens,
                   SUM(CASE
                       WHEN accounting_note='confirmed_pre_inference_network_denial' THEN 0
                       WHEN status='success' AND reported_output_tokens IS NOT NULL
                           THEN reported_output_tokens
                       ELSE estimated_output_token_reservation END) reserved_output_tokens,
                   SUM(accounting_note='confirmed_pre_inference_network_denial')
                       reconciled_pre_inference
                   FROM intelligence_requests WHERE quota_day=?"""
                + provider_clause,
                parameters,
            ).fetchone()
        return {key: int(row[key] or 0) for key in row.keys()}


def _pacific_quota_day(instant: datetime) -> str:
    """Return Google's midnight-Pacific quota date without a third-party tz database.

    U.S. Pacific daylight-saving boundaries use the current federal rules: second Sunday
    in March at 10:00 UTC through first Sunday in November at 09:00 UTC. Keep this
    fallback covered by boundary tests; update if U.S. time-zone law changes.
    """
    instant = instant.astimezone(UTC)
    year = instant.year
    march_sunday = _nth_sunday(year, 3, 2)
    november_sunday = _nth_sunday(year, 11, 1)
    daylight_start = datetime(year, 3, march_sunday, 10, tzinfo=UTC)
    daylight_end = datetime(year, 11, november_sunday, 9, tzinfo=UTC)
    offset = -7 if daylight_start <= instant < daylight_end else -8
    return (instant + timedelta(hours=offset)).date().isoformat()


def _nth_sunday(year: int, month: int, nth: int) -> int:
    first_weekday = datetime(year, month, 1).weekday()
    first_sunday = 1 + (6 - first_weekday) % 7
    return first_sunday + 7 * (nth - 1)
