"""Safe orchestration over Task Scheduler and the existing persistent pipeline."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.pipeline.engine import PipelineEngine, PipelineError, _validate_run_preferences
from reelstudio.scheduling.models import (
    ScheduleConfig,
    latest_due_occurrence,
    occurrence_key,
    timezone_for,
)
from reelstudio.scheduling.store import ScheduleStore
from reelstudio.scheduling.windows import TaskSchedulerError, WindowsTaskScheduler


class ScheduleService:
    def __init__(
        self,
        root: Path,
        *,
        store: ScheduleStore | None = None,
        tasks: WindowsTaskScheduler | None = None,
        clock=None,
    ) -> None:
        self.root = root.resolve()
        self.store = store or ScheduleStore(self.root)
        self.tasks = tasks or WindowsTaskScheduler()
        self.clock = clock or (lambda: datetime.now(UTC))

    def status(self) -> dict[str, Any]:
        config = self.store.config()
        try:
            task = self.tasks.status()
            available = True
            scheduler_error = None
        except TaskSchedulerError as exc:
            task = {"registered": False, "enabled": False, "state": "unavailable"}
            available = False
            scheduler_error = str(exc)
        latest = self.store.latest()
        if not available:
            state = "unavailable"
        elif config.enabled and task.get("registered") is not True:
            state = "registration_failed"
        elif latest and latest.get("state") == "running":
            state = "running"
        elif latest and latest.get("state") == "interrupted":
            state = "interrupted"
        elif latest and latest.get("state") == "blocked":
            state = "blocked_by_limits_or_eligibility"
        elif latest and latest.get("state") == "failed":
            state = "failed"
        elif latest and latest.get("state") == "missed":
            state = "missed"
        elif config.enabled and task.get("enabled") is True:
            state = "waiting"
        elif config.enabled:
            state = "disabled"
        else:
            state = "disabled"
        return {
            "available": available,
            "enabled": config.enabled,
            "registered": task.get("registered") is True,
            "state": state,
            "task_state": task.get("state"),
            "next_run": task.get("next_run"),
            "last_task_run": task.get("last_run"),
            "last_task_result": task.get("last_result"),
            "scheduler_error": scheduler_error,
            "config": config.to_dict(),
            "latest_execution": _public_execution(latest),
            "executions": [_public_execution(item) for item in self.store.recent(20)],
        }

    def configure(self, value: dict[str, Any], *, activation_confirmed: bool) -> dict[str, Any]:
        config = ScheduleConfig.from_dict(value)
        config = replace(
            config,
            preferences=_validate_run_preferences(config.preferences or {}),
        ).validated()
        if config.enabled:
            if not activation_confirmed:
                raise ValueError("Explicit confirmation is required to activate a recurring task.")
            task = self.tasks.register_daily(config, self.root)
            if task.get("registered") is not True or task.get("enabled") is not True:
                raise TaskSchedulerError("Windows did not confirm an enabled scheduled task.")
            self.store.save_config(config)
        else:
            task = self.tasks.status()
            if task.get("registered") is True and task.get("enabled") is True:
                task = self.tasks.disable()
            self.store.save_config(config)
        return self.status()

    def run_now(self, request_id: str) -> dict[str, Any]:
        if not request_id or len(request_id) > 80 or not request_id.replace("-", "").isalnum():
            raise ValueError("Run-now request identity is invalid.")
        config = self.store.config()
        local_day = self.clock().astimezone(timezone_for(config.timezone)).date()
        return self._execute(
            config,
            key=f"manual:{request_id}",
            local_day=local_day.isoformat(),
            intended_at=self.clock().isoformat(),
            trigger="manual",
            live=True,
            saved_only=False,
        )

    def scheduled_run(self) -> dict[str, Any]:
        config = self.store.config()
        if not config.enabled:
            return {"state": "disabled", "message": "Automatic generation is disabled."}
        due = latest_due_occurrence(self.clock(), config)
        if due is None:
            return {"state": "blocked", "message": "No daily execution time is configured."}
        local_day, local_due, due_utc = due
        delay = self.clock().astimezone(UTC) - due_utc
        if config.missed_policy == "skip" and delay > timedelta(minutes=5):
            return self._record_missed(
                config,
                local_day,
                local_due.isoformat(),
                "The scheduled time was missed; policy is skip.",
            )
        if delay > timedelta(hours=24):
            return self._record_missed(
                config,
                local_day,
                local_due.isoformat(),
                "The latest eligible catch-up window expired.",
            )
        return self._execute(
            config,
            key=occurrence_key(date.fromisoformat(local_day)),
            local_day=local_day,
            intended_at=local_due.isoformat(),
            trigger="scheduled",
            live=not config.saved_candidate_test,
            saved_only=config.saved_candidate_test,
        )

    def _record_missed(
        self, config: ScheduleConfig, local_day: str, intended_at: str, message: str
    ) -> dict[str, Any]:
        key = occurrence_key(date.fromisoformat(local_day))
        existing = self.store.by_occurrence(key)
        if existing is not None:
            return {
                "state": existing["state"],
                "duplicate": True,
                "execution": _public_execution(existing),
            }
        execution = self.store.mark_missed(
            execution_id=str(uuid.uuid4()),
            occurrence_key=key,
            local_date=local_day,
            intended_at=intended_at,
            trigger_source="scheduled",
            quantity=config.quantity,
            config_json=json.dumps(config.to_dict(), sort_keys=True),
            error_code="missed_run",
            error_message=message,
        )
        return {"state": "missed", "duplicate": False, "execution": _public_execution(execution)}

    def test_run(self, test_key: str, *, test_mode: bool) -> dict[str, Any]:
        if (
            test_mode is not True
            or not test_key.startswith("test_")
            or not test_key.replace("_", "").isalnum()
        ):
            raise ValueError(
                "An explicit, uniquely identified offline test-mode request is required."
            )
        config = replace(
            self.store.config(), enabled=False, mode="evaluation", saved_candidate_test=True
        ).validated()
        now = self.clock().astimezone(timezone_for(config.timezone))
        return self._execute(
            config,
            key=test_key,
            local_day=now.date().isoformat(),
            intended_at=now.isoformat(),
            trigger="test",
            live=False,
            saved_only=True,
        )

    def recover(self, execution_id: str | None = None) -> dict[str, Any]:
        execution = self.store.execution(execution_id) if execution_id else self.store.latest()
        if execution is None or execution["state"] not in {"failed", "interrupted", "running"}:
            raise ValueError("No recoverable interrupted or failed execution was found.")
        config = ScheduleConfig.from_dict(execution.get("config") or self.store.config().to_dict())
        return self._execute(
            config,
            key=str(execution["occurrence_key"]),
            local_day=str(execution["local_date"]),
            intended_at=str(execution["intended_at"]),
            trigger=str(execution["trigger_source"]),
            live=execution["trigger_source"] != "test",
            saved_only=execution["trigger_source"] == "test",
        )

    def _execute(
        self,
        config: ScheduleConfig,
        *,
        key: str,
        local_day: str,
        intended_at: str,
        trigger: str,
        live: bool,
        saved_only: bool,
    ) -> dict[str, Any]:
        config = config.validated()
        prior = self.store.by_occurrence(key)
        if prior and prior["state"] == "failed" and prior.get("completed_at"):
            last_attempt = datetime.fromisoformat(prior["completed_at"])
            if self.clock().astimezone(UTC) - last_attempt < timedelta(
                minutes=config.retry_cooldown_minutes
            ):
                return {"state": "retry_wait", "execution": _public_execution(prior)}
            if int(prior["attempt_count"]) > config.retry_limit:
                return {"state": "failed", "execution": _public_execution(prior)}
        execution_id = str(uuid.uuid4())
        owner = str(uuid.uuid4())
        execution, claimed = self.store.claim(
            execution_id=execution_id,
            occurrence_key=key,
            local_date=local_day,
            intended_at=intended_at,
            trigger_source=trigger,
            quantity=config.quantity,
            config_json=json.dumps(config.to_dict(), sort_keys=True),
            owner=owner,
            retry_limit=config.retry_limit,
        )
        if not claimed:
            return {
                "state": execution["state"],
                "duplicate": True,
                "execution": _public_execution(execution),
            }
        stop = threading.Event()
        pulse = threading.Thread(
            target=self._pulse,
            args=(stop, str(execution["execution_id"]), owner),
            name="reelstudio-schedule-heartbeat",
            daemon=True,
        )
        pulse.start()
        try:
            base = PipelineEngine(self.root).config
            pipeline_config = replace(base, final_count=config.quantity)
            engine = PipelineEngine(self.root, pipeline_config)
            plan = engine.plan(mode=config.mode, live=live)
            if config.mode == "production" and plan.blockers:
                self.store.finish(
                    str(execution["execution_id"]),
                    "blocked",
                    error_code="production_preflight",
                    error_message="Production preflight failed: " + "; ".join(plan.blockers),
                    resource={"provider_requests": 0},
                )
                return self._result(str(execution["execution_id"]), duplicate=False)
            session_id = execution.get("session_id")
            session = engine.store.session(str(session_id)) if session_id else None
            if session is None:
                session_id = str(uuid.uuid4())
                engine.store.create(session_id, config.mode, pipeline_config.to_dict())
                engine.store.record(
                    session_id,
                    "preflight",
                    "preflight",
                    "complete",
                    {"plan": plan.to_dict(), "trigger_source": trigger, "saved_only": saved_only},
                )
                self.store.set_session(str(execution["execution_id"]), session_id)
            result = engine.run(
                mode=config.mode,
                live=live,
                saved_only=saved_only,
                resume_session_id=str(session_id),
                preferences=config.preferences or {},
            )
            terminal = "completed" if result.status == "completed" else "blocked"
            self.store.finish(
                str(execution["execution_id"]),
                terminal,
                selected=result.selected,
                resource={
                    "provider_requests": result.provider_requests,
                    "elapsed_seconds": result.elapsed_seconds,
                    "generated": result.generated,
                    "rendered": result.rendered,
                },
                error_code=None if terminal == "completed" else result.status,
                error_message=None
                if terminal == "completed"
                else "The pipeline did not produce the requested eligible outputs.",
            )
        except (PipelineError, OSError, ValueError, RuntimeError, sqlite3.Error) as exc:
            self.store.finish(
                str(execution["execution_id"]),
                "failed",
                error_code=type(exc).__name__,
                error_message=str(exc)[:500],
            )
        finally:
            stop.set()
            pulse.join(timeout=2)
        return self._result(str(execution["execution_id"]), duplicate=False)

    def _pulse(self, stop: threading.Event, execution_id: str, owner: str) -> None:
        while not stop.wait(20):
            self.store.heartbeat(execution_id, owner)

    def _result(self, execution_id: str, *, duplicate: bool) -> dict[str, Any]:
        execution = self.store.execution(execution_id)
        if execution is None:
            raise RuntimeError("Scheduled execution disappeared from the local ledger.")
        return {
            "state": execution["state"],
            "duplicate": duplicate,
            "execution": _public_execution(execution),
        }


def _public_execution(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return None
    allowed = {
        "execution_id",
        "occurrence_key",
        "local_date",
        "intended_at",
        "trigger_source",
        "state",
        "session_id",
        "started_at",
        "completed_at",
        "requested_quantity",
        "selected_count",
        "attempt_count",
        "recovery_count",
        "resource",
        "error_code",
        "error_message",
    }
    return {key: value[key] for key in allowed if key in value}
