"""Read-only local health and storage checks, plus isolated SQLite-safe backups."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import sys
import time
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from reelstudio.intelligence.usage import _pacific_quota_day
from reelstudio.rendering.tools import MediaToolError, resolve_media_tools
from reelstudio.scheduling.store import PipelineOperationLock, ScheduleConflict
from reelstudio.scheduling.windows import TaskSchedulerError, WindowsTaskScheduler


class BackupError(RuntimeError):
    """Raised when a backup is invalid or an operation could overwrite owner data."""


class InsufficientStorageSpace(RuntimeError):
    """Raised before generation when free disk is below the conservative local reserve."""


class CleanupError(RuntimeError):
    """Raised when a cleanup request is unsafe or cannot be completed."""


_STATE_DB = Path("data/intelligence.sqlite3")
MINIMUM_FREE_BYTES = 256 * 1024 * 1024
_CONFIG_FILES = (
    Path("config/backgrounds.yaml"),
    Path("config/creative-calibration.json"),
    Path("config/intelligence.yaml"),
    Path("config/pipeline.yaml"),
    Path("config/ranking.yaml"),
    Path("config/research.yaml"),
    Path("config/settings.yaml"),
    Path("config/styles.yaml"),
)
_SENSITIVE_NAMES = ("api_key", "access_token", "authorization", "credential", "password")


def require_free_space(root: Path, minimum_bytes: int = MINIMUM_FREE_BYTES) -> dict[str, int]:
    """Fail closed before generation when disk free space is below a bounded safety reserve."""
    if minimum_bytes <= 0:
        raise ValueError("minimum_bytes must be positive")
    free = shutil.disk_usage(root).free
    if free < minimum_bytes:
        raise InsufficientStorageSpace(
            f"Available disk space is {free} bytes; at least {minimum_bytes} bytes are required. "
            "Free space safely, then retry. ReelStudio did not delete files."
        )
    return {"available_bytes": free, "minimum_required_bytes": minimum_bytes}


def storage_snapshot(root: Path) -> dict[str, Any]:
    """Report existing data/cache/output usage without modifying any files."""
    root = root.resolve()
    areas: dict[str, Any] = {}
    for name in ("data", "cache", "output", "logs", "references/reports"):
        path = root / name
        areas[name] = {
            "path": str(path),
            "exists": path.exists(),
            "bytes": _tree_bytes(path) if path.exists() else 0,
            "files": _file_count(path) if path.exists() else 0,
        }
    disk = shutil.disk_usage(root)
    return {
        "root": str(root),
        "areas": areas,
        "disk_total_bytes": disk.total,
        "disk_used_bytes": disk.used,
        "disk_free_bytes": disk.free,
        "measured_at": datetime.now(UTC).isoformat(),
    }


def health_snapshot(root: Path) -> dict[str, Any]:
    """Check local prerequisites without contacting providers or reading secret values."""
    root = root.resolve()
    checks: list[dict[str, Any]] = [
        {
            "name": "python",
            "status": "verified",
            "detail": (
                f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
            ),
        },
        {
            "name": "project_write_access",
            "status": "verified" if os.access(root, os.W_OK) else "unavailable",
            "detail": "Project root is writable."
            if os.access(root, os.W_OK)
            else "Project root is not writable.",
        },
    ]
    try:
        tools = resolve_media_tools()
    except MediaToolError:
        checks.append(
            {
                "name": "ffmpeg_ffprobe",
                "status": "unavailable",
                "detail": "Installed FFmpeg/FFprobe could not be resolved.",
            }
        )
    else:
        checks.append(
            {
                "name": "ffmpeg_ffprobe",
                "status": "verified",
                "detail": "Installed FFmpeg and FFprobe resolved.",
                "ffmpeg_path": str(tools.ffmpeg),
                "ffprobe_path": str(tools.ffprobe),
            }
        )

    database = root / _STATE_DB
    if not database.is_file():
        checks.append(
            {
                "name": "pipeline_database",
                "status": "unverified",
                "detail": "Local pipeline database does not exist yet.",
            }
        )
    else:
        try:
            with closing(
                sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=3)
            ) as db:
                result = str(db.execute("PRAGMA quick_check").fetchone()[0])
                tables = {
                    str(row[0])
                    for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                pending = (
                    int(
                        db.execute(
                            "SELECT COUNT(*) FROM pipeline_sessions "
                            "WHERE status IN ('running','interrupted')"
                        ).fetchone()[0]
                    )
                    if "pipeline_sessions" in tables
                    else 0
                )
                lease_until = None
                if "pipeline_operation_lock" in tables:
                    lock = db.execute(
                        "SELECT lease_until FROM pipeline_operation_lock WHERE singleton=1"
                    ).fetchone()
                    lease_until = str(lock[0]) if lock else None
        except sqlite3.Error:
            checks.append(
                {
                    "name": "pipeline_database",
                    "status": "unavailable",
                    "detail": "Database read/check failed; no data was changed.",
                }
            )
        else:
            checks.append(
                {
                    "name": "pipeline_database",
                    "status": "verified" if result == "ok" else "unavailable",
                    "detail": "SQLite quick_check passed."
                    if result == "ok"
                    else "SQLite quick_check reported an integrity issue.",
                }
            )
            checks.append(
                {
                    "name": "pipeline_recovery_state",
                    "status": (
                        "review_required"
                        if pending
                        else "verified"
                        if "pipeline_sessions" in tables
                        else "unverified"
                    ),
                    "pending_or_interrupted_sessions": pending,
                    "pipeline_lease": (
                        "active"
                        if lease_until and lease_until > datetime.now(UTC).isoformat()
                        else "expired_or_absent"
                    ),
                    "detail": (
                        "Persisted session markers are counted without changing or resuming them; "
                        "a running marker may be stale when its lease is absent or expired."
                    ),
                }
            )

    try:
        schedule = WindowsTaskScheduler().status()
        scheduler_status = (
            "enabled"
            if schedule.get("registered") is True and schedule.get("enabled") is True
            else "disabled"
        )
        scheduler_detail = f"Task is {schedule.get('state', 'unknown')}; status-only inspection."
    except (OSError, RuntimeError, TaskSchedulerError):
        scheduler_status = "unavailable"
        scheduler_detail = "Task Scheduler status could not be read; no task was changed."
    checks.append(
        {
            "name": "windows_scheduler",
            "status": scheduler_status,
            "detail": scheduler_detail,
        }
    )

    local_names = _local_environment_names(root / ".env.local")
    for variable in (
        "GEMINI_API_KEY",
        "META_ACCESS_TOKEN",
        "TAVILY_API_KEY",
        "PIXABAY_API_KEY",
        "PEXELS_API_KEY",
    ):
        configured = bool(os.environ.get(variable)) or variable in local_names
        checks.append(
            {
                "name": f"provider:{variable}",
                "status": "configured" if configured else "unconfigured",
                "detail": "Credential presence only; no validity request was made.",
            }
        )
    storage = storage_snapshot(root)
    checks.append(
        {
            "name": "free_disk_reserve",
            "status": "verified"
            if storage["disk_free_bytes"] >= MINIMUM_FREE_BYTES
            else "unavailable",
            "available_bytes": storage["disk_free_bytes"],
            "minimum_required_bytes": MINIMUM_FREE_BYTES,
            "detail": "A 256 MiB safety reserve is required before pipeline execution.",
        }
    )
    return {
        "status": "attention_required"
        if any(c["status"] in {"unavailable", "review_required"} for c in checks)
        else "available",
        "checks": checks,
        "storage": storage,
        "provider_budget": provider_budget_snapshot(root),
    }


def provider_budget_snapshot(root: Path) -> dict[str, Any]:
    """Read configured local Gemini allowances, ledger use and cooldown without network calls."""
    root = root.resolve()
    config_path = root / "config" / "intelligence.yaml"
    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return {"status": "unavailable", "reason": "local_configuration_unreadable"}
    if not isinstance(config, dict):
        return {"status": "unavailable", "reason": "local_configuration_invalid"}
    provider = str(config.get("provider", "gemini"))
    request_cap = config.get("daily_request_limit")
    token_cap = config.get("daily_estimated_input_token_limit")
    database = root / _STATE_DB
    now = datetime.now(UTC)
    quota_day = _pacific_quota_day(now)
    reset_at = _next_quota_reset_utc(now).isoformat()
    if not database.is_file():
        return {
            "status": "ledger_missing",
            "provider": provider,
            "quota_day_pacific": quota_day,
            "quota_reset_at_utc": reset_at,
            "configured_request_limit": request_cap,
            "configured_estimated_input_token_limit": token_cap,
            "remaining_requests": request_cap if isinstance(request_cap, int) else None,
            "remaining_estimated_input_tokens": token_cap if isinstance(token_cap, int) else None,
            "cooldown_seconds_remaining": 0,
            "provider_validity": "not_checked",
        }
    with closing(sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=3)) as db:
        db.row_factory = sqlite3.Row
        tables = {
            str(row[0]) for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if "intelligence_requests" not in tables:
            usage = {
                "reservations": 0,
                "successful": 0,
                "failed": 0,
                "pending": 0,
                "estimated_input_tokens": 0,
                "reserved_output_tokens": 0,
                "reported_input_tokens": 0,
                "reported_output_tokens": 0,
                "failed_unconfirmed_estimated_tokens": 0,
            }
        else:
            row = db.execute(
                "SELECT COUNT(*) reservations, SUM(status='success') successful, "
                "SUM(status='failed') failed, SUM(status='reserved') pending, "
                "SUM(COALESCE(reported_input_tokens,0)) reported_input_tokens, "
                "SUM(COALESCE(reported_output_tokens,0)) reported_output_tokens, "
                "SUM(CASE WHEN status='failed' AND reported_input_tokens IS NULL "
                "THEN estimated_input_tokens + estimated_output_token_reservation ELSE 0 END) "
                "failed_unconfirmed_estimated_tokens, "
                "SUM(CASE WHEN status='success' AND "
                "reported_input_tokens IS NOT NULL THEN reported_input_tokens ELSE "
                "estimated_input_tokens END) input_tokens, SUM(CASE WHEN status='success' AND "
                "reported_output_tokens IS NOT NULL THEN reported_output_tokens ELSE "
                "estimated_output_token_reservation END) output_tokens FROM intelligence_requests "
                "WHERE quota_day=? AND provider=? AND COALESCE(accounting_note,'')=''",
                (quota_day, provider),
            ).fetchone()
            usage = {
                "reservations": int(row["reservations"] or 0),
                "successful": int(row["successful"] or 0),
                "failed": int(row["failed"] or 0),
                "pending": int(row["pending"] or 0),
                "estimated_input_tokens": int(row["input_tokens"] or 0),
                "reserved_output_tokens": int(row["output_tokens"] or 0),
                "reported_input_tokens": int(row["reported_input_tokens"] or 0),
                "reported_output_tokens": int(row["reported_output_tokens"] or 0),
                "failed_unconfirmed_estimated_tokens": int(
                    row["failed_unconfirmed_estimated_tokens"] or 0
                ),
            }
        cooldown = 0.0
        if "intelligence_provider_state" in tables:
            row = db.execute(
                "SELECT cooldown_until FROM intelligence_provider_state WHERE provider=?",
                (provider,),
            ).fetchone()
            if row:
                cooldown = max(0.0, float(row[0]) - time.time())
    token_use = usage["estimated_input_tokens"] + usage["reserved_output_tokens"]
    return {
        "status": "local_ledger_only",
        "provider": provider,
        "quota_day_pacific": quota_day,
        "quota_reset_at_utc": reset_at,
        "usage": usage,
        "configured_request_limit": request_cap,
        "configured_estimated_token_limit": token_cap,
        "remaining_requests": max(0, request_cap - usage["reservations"])
        if isinstance(request_cap, int)
        else None,
        "estimated_tokens_used": token_use,
        "remaining_estimated_tokens": max(0, token_cap - token_use)
        if isinstance(token_cap, int)
        else None,
        "cooldown_seconds_remaining": round(cooldown, 1),
        "provider_validity": "not_checked",
        "token_expiry": "not_stored_locally",
    }


def _next_quota_reset_utc(now: datetime) -> datetime:
    """Find the next exact UTC instant when the Pacific quota day changes."""
    current = now.astimezone(UTC)
    current_day = _pacific_quota_day(current)
    lower = int(current.timestamp())
    upper = int((current + timedelta(days=2)).timestamp())
    while upper - lower > 1:
        midpoint = (lower + upper) // 2
        if _pacific_quota_day(datetime.fromtimestamp(midpoint, UTC)) == current_day:
            lower = midpoint
        else:
            upper = midpoint
    return datetime.fromtimestamp(upper, UTC)


def recovery_snapshot(root: Path) -> dict[str, Any]:
    """Classify pending sessions without changing records or retrying external work."""
    root = root.resolve()
    database = root / _STATE_DB
    if not database.is_file():
        return {"sessions": [], "active_lease": False}
    with closing(sqlite3.connect(f"file:{database.as_posix()}?mode=ro", uri=True, timeout=3)) as db:
        db.row_factory = sqlite3.Row
        tables = {
            str(row[0]) for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        lock = (
            db.execute(
                "SELECT owner,pid,lease_until FROM pipeline_operation_lock WHERE singleton=1"
            ).fetchone()
            if "pipeline_operation_lock" in tables
            else None
        )
        lease_active = bool(lock and str(lock["lease_until"]) > datetime.now(UTC).isoformat())
        lease_pid = int(lock["pid"]) if lock and lock["pid"] is not None else None
        lease_process = _process_status(lease_pid) if lease_pid is not None else "not_recorded"
        lease_state = (
            "absent"
            if lock is None
            else "active"
            if lease_active and lease_process == "running"
            else "active_lease_process_unknown"
            if lease_active
            else "expired_lease_process_running"
            if lease_process == "running"
            else "expired"
        )
        rows = (
            db.execute(
                "SELECT session_id,mode,status,state_json,created_at,updated_at "
                "FROM pipeline_sessions WHERE status IN ('running','interrupted') "
                "ORDER BY created_at"
            ).fetchall()
            if "pipeline_sessions" in tables
            else []
        )
        sessions = []
        for row in rows:
            event_table = (
                "pipeline_event_history"
                if "pipeline_event_history" in tables
                else "pipeline_events"
            )
            events = (
                db.execute(
                    f"SELECT stage,status,created_at,payload_json FROM {event_table} "
                    "WHERE session_id=? ORDER BY event_id",
                    (row["session_id"],),
                ).fetchall()
                if event_table in tables
                else []
            )
            last_event = dict(events[-1]) if events else None
            if last_event:
                payload = json.loads(last_event.pop("payload_json", "{}"))
                last_event["provider_requests"] = payload.get("provider_requests")
                last_event["saved_only"] = payload.get("saved_only")
            state = json.loads(row["state_json"] or "{}")
            output = state.get("output_directory")
            artifact_state = "not_recorded"
            if isinstance(output, str):
                candidate = Path(output).resolve()
                if candidate.is_relative_to(root):
                    artifact_state = "present" if candidate.exists() else "missing"
                else:
                    artifact_state = "outside_project_not_inspected"
            stages = [str(event["stage"]) for event in events]
            generation_events = [event for event in events if event["stage"] == "generation"]
            generation_payloads = [
                json.loads(event["payload_json"] or "{}") for event in generation_events
            ]
            if lease_active:
                disposition = "active_or_lease_conflict"
            elif row["session_id"].startswith("correction-fixture-"):
                disposition = "test_fixture_orphan_no_resume"
            elif generation_events and any(
                payload.get("saved_only") is True or payload.get("provider_requests") == 0
                for payload in generation_payloads
            ):
                disposition = "recoverable_saved_only"
            elif generation_events:
                disposition = "generation_persisted_or_provider_outcome_review"
            elif any(stage in {"preflight", "brief_background_music"} for stage in stages):
                disposition = "local_recovery_candidate_review_artifacts_first"
            elif not events:
                disposition = "orphaned_external_outcome_uncertain"
            else:
                disposition = "orphaned_no_safe_resume_evidence"
            provider_outcome = (
                "no_provider_call_saved_only"
                if generation_events
                and all(
                    payload.get("saved_only") is True or payload.get("provider_requests") == 0
                    for payload in generation_payloads
                )
                else "generation_recorded_review_provider_count"
                if generation_events
                else "unknown_no_generation_event"
            )
            sessions.append(
                {
                    "session_id": row["session_id"],
                    "mode": row["mode"],
                    "status": row["status"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "last_event": last_event,
                    "event_count": len(events),
                    "output_artifact_state": artifact_state,
                    "provider_request_outcome": provider_outcome,
                    "disposition": disposition,
                }
            )
        terminal_failed = 0
        if "pipeline_sessions" in tables:
            failed_row = db.execute(
                "SELECT COUNT(*) FROM pipeline_sessions WHERE status='failed'"
            ).fetchone()
            terminal_failed = int(failed_row[0])
    return {
        "active_lease": lease_active,
        "lease_state": lease_state,
        "lease_process_status": lease_process,
        "terminal_failed_session_count": terminal_failed,
        "session_count": len(sessions),
        "sessions": sessions,
        "mutated": False,
        "provider_requests_retried": 0,
    }


def _process_status(pid: int) -> str:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "not_running"
    except PermissionError:
        return "unknown_permission_denied"
    except OSError:
        return "unknown_os_error"
    return "running"


def temporary_inventory(root: Path, *, minimum_age_hours: int = 24) -> dict[str, Any]:
    """Inventory only old known partial/temp files under fixed output/cache roots."""
    if not 1 <= minimum_age_hours <= 8760:
        raise ValueError("Minimum cleanup age must be between one hour and one year.")
    root = root.resolve()
    now = time.time()
    cutoff = now - minimum_age_hours * 3600
    allowed_names = ("output", "cache")
    endings = (".tmp.mp4", ".partial.mp4", ".partial.jpg", ".html.partial", ".tmp")
    matches: list[dict[str, Any]] = []
    skipped_recent = 0
    for name in allowed_names:
        base = root / name
        if not base.is_dir():
            continue
        for parent, directories, files in os.walk(base, followlinks=False):
            directories[:] = [d for d in directories if not (Path(parent) / d).is_symlink()]
            for filename in files:
                path = Path(parent) / filename
                if path.is_symlink() or not filename.endswith(endings):
                    continue
                try:
                    stat = path.stat(follow_symlinks=False)
                    resolved = path.resolve(strict=True)
                    if not resolved.is_relative_to(base.resolve()):
                        continue
                except OSError:
                    continue
                if stat.st_mtime > cutoff:
                    skipped_recent += 1
                    continue
                matches.append(
                    {
                        "path": str(path.relative_to(root)),
                        "bytes": stat.st_size,
                        "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
                    }
                )
    return {
        "minimum_age_hours": minimum_age_hours,
        "candidate_count": len(matches),
        "reclaimable_bytes": sum(item["bytes"] for item in matches),
        "recent_files_skipped": skipped_recent,
        "allowed_roots": list(allowed_names),
        "candidates": matches,
        "deleted": 0,
    }


def cleanup_temporary_files(
    root: Path, *, apply: bool = False, confirm: bool = False, minimum_age_hours: int = 24
) -> dict[str, Any]:
    """Preview known stale temporary files; delete only with explicit confirmation."""
    inventory = temporary_inventory(root, minimum_age_hours=minimum_age_hours)
    if not apply:
        return inventory
    if not confirm:
        raise CleanupError("Cleanup requires both --apply and --confirm.")
    removed = 0
    failed: list[str] = []
    base = root.resolve()
    try:
        with PipelineOperationLock(base).hold():
            inventory = temporary_inventory(base, minimum_age_hours=minimum_age_hours)
            for item in inventory["candidates"]:
                path = (base / item["path"]).resolve(strict=True)
                if not any(
                    path.is_relative_to((base / name).resolve()) for name in ("output", "cache")
                ):
                    raise CleanupError(
                        "Candidate escaped the fixed cleanup roots; nothing further removed."
                    )
                try:
                    stat = path.stat(follow_symlinks=False)
                    if (
                        stat.st_size != item["bytes"]
                        or datetime.fromtimestamp(stat.st_mtime, UTC).isoformat()
                        != item["modified_at"]
                    ):
                        failed.append(Path(item["path"]).as_posix())
                        continue
                    path.unlink()
                    removed += 1
                except OSError:
                    failed.append(Path(item["path"]).as_posix())
    except ScheduleConflict as exc:
        raise CleanupError("Pipeline lease is active; temporary cleanup is blocked.") from exc
    return {
        **inventory,
        "deleted": removed,
        "failed": failed,
        "reclaimed_bytes": sum(
            item["bytes"]
            for item in inventory["candidates"]
            if Path(item["path"]).as_posix() not in failed
        ),
    }


def backup_state(root: Path, destination: Path) -> dict[str, Any]:
    """Create a consistent local snapshot; environment credentials are deliberately excluded."""
    root, destination = root.resolve(), destination.resolve()
    if destination.exists():
        raise BackupError("Backup destination already exists; refusing to overwrite it.")
    if destination == root or root in destination.parents:
        raise BackupError("Backup destination must be outside the project root.")
    database = root / _STATE_DB
    if not database.is_file():
        raise BackupError("The local pipeline database does not exist; nothing was backed up.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir()
    try:
        state = destination / "state"
        state.mkdir()
        target_db = state / "intelligence.sqlite3"
        with (
            closing(sqlite3.connect(database, timeout=30)) as source,
            closing(sqlite3.connect(target_db)) as target,
        ):
            source.backup(target)
        with closing(sqlite3.connect(f"file:{target_db.as_posix()}?mode=ro", uri=True)) as check_db:
            check = str(check_db.execute("PRAGMA quick_check").fetchone()[0])
        if check != "ok":
            raise BackupError("SQLite backup failed its integrity check.")
        copied: list[dict[str, Any]] = []
        for relative in _CONFIG_FILES:
            source_path = root / relative
            if source_path.is_file() and not source_path.is_symlink():
                target_path = destination / relative
                target_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_path, target_path)
                copied.append({"path": relative.as_posix(), "sha256": _sha256(target_path)})
        manifest = {
            "schema_version": 1,
            "created_at": datetime.now(UTC).isoformat(),
            "database": {"path": "state/intelligence.sqlite3", "sha256": _sha256(target_db)},
            "configuration": copied,
            "excluded": [".env.local", "credentials", "media assets", "private references"],
        }
        (destination / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise
    return {
        "destination": str(destination),
        "files": 1 + len(copied) + 1,
        "database_integrity": check,
        "credentials_included": False,
    }


def verify_backup(backup: Path, restore_root: Path) -> dict[str, Any]:
    """Verify and restore a backup into a new isolated directory, never the live project."""
    backup, restore_root = backup.resolve(), restore_root.resolve()
    if restore_root.exists():
        raise BackupError("Restore destination already exists; refusing to overwrite it.")
    manifest_path = backup / "manifest.json"
    if not manifest_path.is_file() or manifest_path.is_symlink():
        raise BackupError("Backup manifest is missing.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        relative_db = Path(manifest["database"]["path"])
    except (KeyError, TypeError, json.JSONDecodeError) as exc:
        raise BackupError("Backup manifest is invalid.") from exc
    if relative_db.is_absolute() or ".." in relative_db.parts:
        raise BackupError("Backup database path is unsafe.")
    source_db = (backup / relative_db).resolve()
    if not source_db.is_relative_to(backup) or source_db.is_symlink() or not source_db.is_file():
        raise BackupError("Backup database must be a regular file inside its backup directory.")
    if _sha256(source_db) != manifest["database"]["sha256"]:
        raise BackupError("Backup database hash does not match its manifest.")
    restore_root.parent.mkdir(parents=True, exist_ok=True)
    restore_root.mkdir()
    try:
        state = restore_root / "data"
        state.mkdir()
        restored_db = state / "intelligence.sqlite3"
        shutil.copy2(source_db, restored_db)
        for item in manifest.get("configuration", []):
            relative = Path(item["path"])
            if (
                relative.is_absolute()
                or ".." in relative.parts
                or relative not in _CONFIG_FILES
                or any(x in relative.name.lower() for x in _SENSITIVE_NAMES)
            ):
                raise BackupError("Backup manifest contains an unsafe configuration path.")
            source = (backup / relative).resolve()
            if not source.is_relative_to(backup) or source.is_symlink() or not source.is_file():
                raise BackupError("Backup configuration must be a regular file inside its backup.")
            if _sha256(source) != item["sha256"]:
                raise BackupError(f"Configuration hash mismatch: {relative.as_posix()}")
            target = restore_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        with closing(sqlite3.connect(f"file:{restored_db.as_posix()}?mode=ro", uri=True)) as db:
            check = str(db.execute("PRAGMA quick_check").fetchone()[0])
        if check != "ok":
            raise BackupError("Restored database failed SQLite integrity check.")
    except Exception:
        shutil.rmtree(restore_root, ignore_errors=True)
        raise
    return {
        "restored_to": str(restore_root),
        "database_integrity": check,
        "active_project_overwritten": False,
    }


def _tree_bytes(path: Path) -> int:
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file():
                total += item.stat().st_size
        except OSError:
            continue
    return total


def _file_count(path: Path) -> int:
    return sum(1 for item in path.rglob("*") if item.is_file())


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _local_environment_names(path: Path) -> set[str]:
    """Read only variable names from .env.local; never include values in output."""
    if not path.is_file():
        return set()
    names: set[str] = set()
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            name = name.strip()
            if separator and value.strip() and name.replace("_", "").isalnum():
                names.add(name)
    except OSError:
        return set()
    return names
