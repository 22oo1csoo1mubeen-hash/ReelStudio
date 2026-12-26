from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from reelstudio.pipeline.models import PipelineConfig
from reelstudio.scheduling.models import ScheduleConfig, latest_due_occurrence
from reelstudio.scheduling.service import ScheduleService
from reelstudio.scheduling.store import PipelineOperationLock, ScheduleStore
from reelstudio.scheduling.windows import WindowsTaskScheduler


class _Tasks:
    def __init__(self) -> None:
        self.registered = False
        self.enabled = False

    def status(self):
        return {
            "registered": self.registered,
            "enabled": self.enabled,
            "state": "ready" if self.enabled else "disabled",
        }

    def register_daily(self, _config, _root):
        self.registered = self.enabled = True
        return {"registered": True, "enabled": True}

    def disable(self):
        self.enabled = False
        return self.status()

    def remove(self):
        self.registered = self.enabled = False
        return self.status()


class _Engine:
    calls: list[dict[str, object]] = []
    blockers: tuple[str, ...] = ()
    result_status = "completed"
    raises: Exception | None = None

    def __init__(self, root: Path, config=None) -> None:
        self.root = root
        self.config = PipelineConfig()
        self.store = _SessionStore()

    def plan(self, *, mode, live):
        return SimpleNamespace(blockers=self.blockers, to_dict=lambda: {"mode": mode, "live": live})

    def run(self, **kwargs):
        self.calls.append(kwargs)
        if self.raises:
            raise self.raises
        return SimpleNamespace(
            status=self.result_status,
            selected=2 if self.result_status == "completed" else 0,
            provider_requests=0,
            elapsed_seconds=0.1,
            generated=0,
            rendered=0,
        )


class _SessionStore:
    def session(self, _session_id):
        return None

    def create(self, _session_id, _mode, _config):
        return None

    def record(self, *_args):
        return None


def test_config_validates_zone_and_activation_time() -> None:
    assert ScheduleConfig().to_dict()["preferences"] == {}
    with pytest.raises(ValueError, match="Choose a daily time"):
        ScheduleConfig(enabled=True).validated()
    with pytest.raises(ValueError, match="supported IANA"):
        ScheduleConfig(timezone="Mars/Olympus").validated()
    with pytest.raises(ValueError, match="HH:MM"):
        ScheduleConfig(daily_time="9:30").validated()
    with pytest.raises(ValueError, match="unsupported fields"):
        from reelstudio.pipeline.engine import _validate_run_preferences

        _validate_run_preferences({"private": "value"})


def test_daily_identity_uses_owner_timezone_and_latest_due_occurrence() -> None:
    config = ScheduleConfig(enabled=True, daily_time="08:30", timezone="Asia/Kolkata")
    key, local_due, due_utc = latest_due_occurrence(
        datetime(2026, 12, 26, 4, 0, tzinfo=UTC), config
    )
    assert key == "2026-12-26"
    assert local_due.isoformat() == "2026-12-26T08:30:00+05:30"
    assert due_utc == datetime(2026, 12, 26, 3, 0, tzinfo=UTC)
    previous, _, _ = latest_due_occurrence(datetime(2026, 12, 26, 2, 0, tzinfo=UTC), config)
    assert previous == "2026-12-25"


def test_store_claim_is_transactional_and_duplicate_occurrence_is_once(tmp_path: Path) -> None:
    store = ScheduleStore(tmp_path)
    kwargs = {
        "local_date": "2026-12-26",
        "intended_at": "2026-12-26T08:30:00+05:30",
        "trigger_source": "scheduled",
        "quantity": 2,
        "config_json": "{}",
        "retry_limit": 2,
    }
    first, claimed = store.claim(
        execution_id="first",
        occurrence_key="daily:2026-12-26",
        owner="owner-a",
        **kwargs,
    )
    duplicate, duplicate_claimed = store.claim(
        execution_id="second",
        occurrence_key="daily:2026-12-26",
        owner="owner-b",
        **kwargs,
    )
    assert claimed is True
    assert duplicate_claimed is False
    assert duplicate["execution_id"] == first["execution_id"]
    assert duplicate["attempt_count"] == 1


def test_pipeline_lock_is_shared_between_instances(tmp_path: Path) -> None:
    first = PipelineOperationLock(tmp_path)
    second = PipelineOperationLock(tmp_path)
    assert first.acquire("one")
    assert not second.acquire("two")
    first.release("one")
    assert second.acquire("two")
    second.release("two")


def test_saved_candidate_test_run_uses_offline_pipeline_and_persists(tmp_path, monkeypatch) -> None:
    import reelstudio.scheduling.service as service_module

    _Engine.calls = []
    monkeypatch.setattr(service_module, "PipelineEngine", _Engine)
    service = ScheduleService(tmp_path, tasks=_Tasks())
    result = service.test_run("test_occurrence_1", test_mode=True)
    assert result["state"] == "completed"
    assert _Engine.calls[0]["live"] is False
    assert _Engine.calls[0]["saved_only"] is True
    record = service.store.by_occurrence("test_occurrence_1")
    assert record is not None
    assert record["attempt_count"] == 1
    assert record["resource"]["provider_requests"] == 0


def test_enabled_schedule_duplicate_trigger_starts_one_fresh_run(tmp_path, monkeypatch) -> None:
    import reelstudio.scheduling.service as service_module

    _Engine.calls = []
    monkeypatch.setattr(service_module, "PipelineEngine", _Engine)
    now = datetime(2026, 12, 26, 4, 0, tzinfo=UTC)
    tasks = _Tasks()
    store = ScheduleStore(tmp_path)
    store.save_config(ScheduleConfig(enabled=True, daily_time="08:30"))
    service = ScheduleService(tmp_path, store=store, tasks=tasks, clock=lambda: now)
    first = service.scheduled_run()
    second = service.scheduled_run()
    assert first["state"] == "completed"
    assert second["duplicate"] is True
    assert len(_Engine.calls) == 1
    assert _Engine.calls[0]["live"] is True
    assert _Engine.calls[0]["saved_only"] is False


def test_production_preflight_blocks_before_pipeline_run(tmp_path, monkeypatch) -> None:
    import reelstudio.scheduling.service as service_module

    _Engine.calls = []
    _Engine.blockers = ("no production-authorized background",)
    monkeypatch.setattr(service_module, "PipelineEngine", _Engine)
    service = ScheduleService(tmp_path, tasks=_Tasks())
    config = ScheduleConfig(enabled=False, mode="production")
    service.store.save_config(config)
    result = service.run_now("production-request")
    assert result["state"] == "blocked"
    assert _Engine.calls == []
    _Engine.blockers = ()


def test_retry_cooldown_prevents_immediate_provider_retry(tmp_path, monkeypatch) -> None:
    import reelstudio.scheduling.service as service_module

    _Engine.calls = []
    _Engine.raises = RuntimeError("synthetic local failure")
    monkeypatch.setattr(service_module, "PipelineEngine", _Engine)
    now = datetime(2026, 12, 26, 4, 0, tzinfo=UTC)
    service = ScheduleService(tmp_path, tasks=_Tasks(), clock=lambda: now)
    failed = service.run_now("request-failure")
    retry = service.recover(failed["execution"]["execution_id"])
    assert failed["state"] == "failed"
    assert retry["state"] == "retry_wait"
    assert len(_Engine.calls) == 1
    _Engine.raises = None


def test_skip_policy_persists_missed_occurrence_once(tmp_path) -> None:
    now = datetime(2026, 12, 26, 4, 0, tzinfo=UTC)
    store = ScheduleStore(tmp_path)
    store.save_config(ScheduleConfig(enabled=True, daily_time="08:30", missed_policy="skip"))
    service = ScheduleService(tmp_path, store=store, tasks=_Tasks(), clock=lambda: now)
    result = service.scheduled_run()
    duplicate = service.scheduled_run()
    assert result["state"] == "missed"
    assert result["execution"]["error_code"] == "missed_run"
    assert duplicate["duplicate"] is True
    assert len(store.recent()) == 1


def test_task_registration_uses_exact_name_and_limited_user_task(tmp_path, monkeypatch) -> None:
    import reelstudio.scheduling.windows as windows_module

    executable = tmp_path / ".venv" / "Scripts" / "reel.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    scripts: list[str] = []

    def fake_run(args, **kwargs):
        scripts.append(args[-1])
        return SimpleNamespace(returncode=0, stdout='{"registered":true,"enabled":true}', stderr="")

    monkeypatch.setattr(windows_module.shutil, "which", lambda _name: "powershell.exe")
    monkeypatch.setattr(windows_module.subprocess, "run", fake_run)
    result = WindowsTaskScheduler().register_daily(
        ScheduleConfig(enabled=True, daily_time="08:30"), tmp_path
    )
    assert result["registered"] is True
    assert "ReelStudio-DailyGeneration" in scripts[0]
    assert "RunLevel = 'Limited'" in scripts[0]
    assert "LogonType = 'Interactive'" in scripts[0]
    assert "schedule run --trigger scheduled" in scripts[0]
    assert "password" not in scripts[0].casefold()
    assert "AllowStartIfOnBatteries" not in scripts[0]


def test_one_time_test_task_allows_battery_but_never_enables_recurrence(
    tmp_path, monkeypatch
) -> None:
    import reelstudio.scheduling.windows as windows_module

    executable = tmp_path / ".venv" / "Scripts" / "reel.exe"
    executable.parent.mkdir(parents=True)
    executable.touch()
    scripts: list[str] = []

    def fake_run(args, **kwargs):
        scripts.append(args[-1])
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(windows_module.shutil, "which", lambda _name: "powershell.exe")
    monkeypatch.setattr(windows_module.subprocess, "run", fake_run)
    WindowsTaskScheduler().register_test(
        tmp_path,
        "ReelStudio-Phase21-Test-ab12cd34ef56",
        "schedule status",
        2,
    )
    assert "AllowStartIfOnBatteries = $true" in scripts[0]
    assert "DontStopIfGoingOnBatteries = $true" in scripts[0]
    assert "-Once" in scripts[0]
    assert "ReelStudio-DailyGeneration" not in scripts[0]


def test_schedule_store_uses_existing_private_database(tmp_path: Path) -> None:
    store = ScheduleStore(tmp_path)
    assert store.path == tmp_path / "data" / "intelligence.sqlite3"
    with sqlite3.connect(store.path) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"schedule_settings", "schedule_executions"} <= tables
