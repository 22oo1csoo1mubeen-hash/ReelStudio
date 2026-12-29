from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest

from reelstudio.intelligence.usage import UsageLedger, _pacific_quota_day
from reelstudio.pipeline.store import PipelineStore
from reelstudio.reliability.operations import (
    BackupError,
    CleanupError,
    InsufficientStorageSpace,
    _next_quota_reset_utc,
    backup_state,
    cleanup_temporary_files,
    health_snapshot,
    provider_budget_snapshot,
    recovery_snapshot,
    require_free_space,
    verify_backup,
)
from reelstudio.rendering.spec import MotionSpec, ReelRenderSpec
from reelstudio.rendering.tools import resolve_media_tools
from reelstudio.rendering.validation import VideoValidationError, validate_motion
from reelstudio.scheduling.store import PipelineOperationLock


def test_backup_restore_isolated_and_excludes_local_environment(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "data").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "config" / "settings.yaml").write_text("example: true\n", encoding="utf-8")
    (root / ".env.local").write_text("GEMINI_API_KEY=do-not-copy\n", encoding="utf-8")
    with sqlite3.connect(root / "data" / "intelligence.sqlite3") as db:
        db.execute("CREATE TABLE sample(value TEXT)")
        db.execute("INSERT INTO sample VALUES('kept')")

    backup = tmp_path / "backup"
    result = backup_state(root, backup)
    assert result["database_integrity"] == "ok"
    assert result["credentials_included"] is False
    assert not (backup / ".env.local").exists()
    with pytest.raises(BackupError, match="already exists"):
        backup_state(root, backup)

    restore = tmp_path / "isolated-restore"
    restored = verify_backup(backup, restore)
    assert restored["active_project_overwritten"] is False
    with sqlite3.connect(restore / "data" / "intelligence.sqlite3") as db:
        assert db.execute("SELECT value FROM sample").fetchone()[0] == "kept"
    with pytest.raises(BackupError, match="already exists"):
        verify_backup(backup, restore)


def test_backup_corruption_is_detected_before_restore(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "data").mkdir(parents=True)
    with sqlite3.connect(root / "data" / "intelligence.sqlite3") as db:
        db.execute("CREATE TABLE sample(value TEXT)")
    backup = tmp_path / "backup"
    backup_state(root, backup)
    database = backup / "state" / "intelligence.sqlite3"
    database.write_bytes(database.read_bytes() + b"corrupt")
    with pytest.raises(BackupError, match="hash does not match"):
        verify_backup(backup, tmp_path / "restore")
    assert not (tmp_path / "restore").exists()


def test_backup_restore_rejects_manifest_path_escape(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "data").mkdir(parents=True)
    with sqlite3.connect(root / "data" / "intelligence.sqlite3") as db:
        db.execute("CREATE TABLE sample(value TEXT)")
    backup = tmp_path / "backup"
    backup_state(root, backup)
    manifest_path = backup / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["database"]["path"] = "../../outside.sqlite3"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(BackupError, match="path is unsafe"):
        verify_backup(backup, tmp_path / "restore")
    assert not (tmp_path / "restore").exists()


def test_online_backup_is_consistent_during_concurrent_database_writes(tmp_path: Path) -> None:
    root = tmp_path / "project"
    (root / "data").mkdir(parents=True)
    database = root / "data" / "intelligence.sqlite3"
    with sqlite3.connect(database) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE sample(value INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO sample VALUES(?)", ((i,) for i in range(100)))
    started = threading.Event()

    def writer() -> None:
        with sqlite3.connect(database, timeout=5) as db:
            started.set()
            for number in range(100, 500):
                db.execute("INSERT INTO sample VALUES(?)", (number,))
                if number % 20 == 0:
                    db.commit()

    thread = threading.Thread(target=writer)
    thread.start()
    assert started.wait(2)
    backup = tmp_path / "consistent-backup"
    result = backup_state(root, backup)
    thread.join(timeout=5)
    assert not thread.is_alive()
    assert result["database_integrity"] == "ok"
    with sqlite3.connect(backup / "state" / "intelligence.sqlite3") as db:
        assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
        count = db.execute("SELECT COUNT(*) FROM sample").fetchone()[0]
    assert 100 <= count <= 500


def test_health_reports_secret_presence_without_disclosing_value(tmp_path: Path) -> None:
    (tmp_path / ".env.local").write_text("GEMINI_API_KEY=super-secret-value\n", encoding="utf-8")
    result = health_snapshot(tmp_path)
    encoded = json.dumps(result)
    assert "super-secret-value" not in encoded
    gemini = next(item for item in result["checks"] if item["name"] == "provider:GEMINI_API_KEY")
    assert gemini["status"] == "configured"
    assert "request" in gemini["detail"]


def test_low_disk_preflight_blocks_without_removing_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import reelstudio.reliability.operations as operations

    protected = tmp_path / "approved-reel.mp4"
    protected.write_bytes(b"keep")
    monkeypatch.setattr(
        operations.shutil,
        "disk_usage",
        lambda _root: type("Disk", (), {"free": 4})(),
    )
    with pytest.raises(InsufficientStorageSpace, match="did not delete files"):
        require_free_space(tmp_path, minimum_bytes=100)
    assert protected.read_bytes() == b"keep"


def test_pipeline_stops_before_session_creation_when_storage_preflight_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import reelstudio.pipeline.engine as pipeline_engine
    from reelstudio.pipeline.engine import PipelineEngine, PipelineError

    config_dir = tmp_path / "config"
    config_dir.mkdir()
    shutil.copy2(Path(__file__).resolve().parents[1] / "config" / "pipeline.yaml", config_dir)
    engine = PipelineEngine(tmp_path)

    def fail_preflight(_root: Path) -> dict[str, int]:
        raise InsufficientStorageSpace("fixture low-space condition")

    monkeypatch.setattr(pipeline_engine, "require_free_space", fail_preflight)
    with pytest.raises(PipelineError, match="Storage preflight blocked"):
        engine.run(saved_only=True)
    assert engine.store.latest() is None


def test_pipeline_log_records_stage_without_candidate_text_or_credentials(tmp_path: Path) -> None:
    store = PipelineStore(tmp_path)
    store.create("session-test", "evaluation", {})
    store.record(
        "session-test",
        "generation",
        "private-op-key",
        "completed",
        {"elapsed_seconds": 1.25, "text": "private candidate text", "token": "secret-token"},
    )
    log = (tmp_path / "logs" / "pipeline.jsonl").read_text(encoding="utf-8")
    assert '"stage":"generation"' in log
    assert '"elapsed_seconds":1.25' in log
    assert "private candidate text" not in log
    assert "secret-token" not in log
    assert "private-op-key" not in log


def test_recovery_preview_classifies_without_mutating_or_retrying(tmp_path: Path) -> None:
    store = PipelineStore(tmp_path)
    store.create("recoverable-fixture", "evaluation", {})
    store.record("recoverable-fixture", "preflight", "preflight", "complete", {})
    store.record("recoverable-fixture", "brief_background_music", "brief", "blocked", {})
    result = recovery_snapshot(tmp_path)
    item = result["sessions"][0]
    assert item["disposition"] == "local_recovery_candidate_review_artifacts_first"
    assert result["mutated"] is False
    assert result["provider_requests_retried"] == 0
    assert store.session("recoverable-fixture")["status"] == "running"


def test_temp_cleanup_requires_confirmation_and_preserves_protected_files(tmp_path: Path) -> None:
    (tmp_path / "output").mkdir()
    (tmp_path / "cache").mkdir()
    stale = tmp_path / "output" / ".render-123.tmp.mp4"
    recent = tmp_path / "cache" / "still-warming.tmp"
    protected = tmp_path / "approved.mp4"
    stale.write_bytes(b"partial")
    recent.write_bytes(b"recent")
    protected.write_bytes(b"approved")
    old = 1_700_000_000
    os.utime(stale, (old, old))
    preview = cleanup_temporary_files(tmp_path)
    assert preview["candidate_count"] == 1
    assert preview["reclaimable_bytes"] == len(b"partial")
    assert stale.exists() and protected.exists()
    with pytest.raises(CleanupError, match="--apply and --confirm"):
        cleanup_temporary_files(tmp_path, apply=True)
    applied = cleanup_temporary_files(tmp_path, apply=True, confirm=True)
    assert applied["deleted"] == 1
    assert not stale.exists()
    assert recent.exists() and protected.read_bytes() == b"approved"


def test_temp_cleanup_blocks_when_pipeline_lease_is_active(tmp_path: Path) -> None:
    (tmp_path / "output").mkdir()
    stale = tmp_path / "output" / ".render-123.tmp.mp4"
    stale.write_bytes(b"partial")
    old = 1_700_000_000
    os.utime(stale, (old, old))
    lock = PipelineOperationLock(tmp_path, lease_seconds=120)
    assert lock.acquire("fixture-owner") is True
    with pytest.raises(CleanupError, match="lease is active"):
        cleanup_temporary_files(tmp_path, apply=True, confirm=True)
    assert stale.exists()


def test_temp_cleanup_reports_locked_file_without_removing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "output").mkdir()
    stale = tmp_path / "output" / ".render-locked.tmp.mp4"
    stale.write_bytes(b"partial")
    old = 1_700_000_000
    os.utime(stale, (old, old))
    original = Path.unlink

    def fail_target(path: Path, *args: object, **kwargs: object) -> None:
        if path == stale:
            raise PermissionError("controlled Windows lock fixture")
        original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", fail_target)
    result = cleanup_temporary_files(tmp_path, apply=True, confirm=True)
    assert result["deleted"] == 0
    assert result["failed"] == ["output/.render-locked.tmp.mp4"]
    assert stale.exists()


def test_stale_lease_is_replaced_without_reusing_an_active_lease(tmp_path: Path) -> None:
    lock = PipelineOperationLock(tmp_path)
    path = tmp_path / "data" / "intelligence.sqlite3"
    with sqlite3.connect(path) as db:
        db.execute(
            "INSERT INTO pipeline_operation_lock VALUES(1,?,?,?)",
            ("dead-owner", 99999999, "2000-01-01T00:00:00+00:00"),
        )
    assert lock.acquire("controlled-recovery") is True
    snapshot = recovery_snapshot(tmp_path)
    assert snapshot["active_lease"] is True
    assert snapshot["lease_state"] == "active"
    assert snapshot["lease_process_status"] == "running"
    lock.release("controlled-recovery")
    snapshot = recovery_snapshot(tmp_path)
    assert snapshot["active_lease"] is False
    assert snapshot["lease_state"] == "absent"


def test_provider_budget_diagnostics_use_local_ledger_without_secrets(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "intelligence.yaml").write_text(
        "provider: gemini\ndaily_request_limit: 16\ndaily_estimated_input_token_limit: 20000\n",
        encoding="utf-8",
    )
    data = tmp_path / "data"
    data.mkdir()
    database = data / "intelligence.sqlite3"
    quota_day = _pacific_quota_day(datetime.now(UTC))
    with sqlite3.connect(database) as db:
        db.execute(
            "CREATE TABLE intelligence_requests(provider TEXT,quota_day TEXT,status TEXT,"
            "accounting_note TEXT,estimated_input_tokens INTEGER,"
            "estimated_output_token_reservation INTEGER,reported_input_tokens INTEGER,"
            "reported_output_tokens INTEGER)"
        )
        db.execute(
            "INSERT INTO intelligence_requests VALUES('gemini',?,'success',NULL,100,50,80,25)",
            (quota_day,),
        )
        db.execute(
            "INSERT INTO intelligence_requests VALUES('gemini',?,'failed',NULL,20,40,NULL,NULL)",
            (quota_day,),
        )
        db.execute("CREATE TABLE intelligence_provider_state(provider TEXT,cooldown_until REAL)")
        db.execute(
            "INSERT INTO intelligence_provider_state VALUES('gemini',?)", (time.time() + 30,)
        )
    result = provider_budget_snapshot(tmp_path)
    assert result["remaining_requests"] == 14
    assert result["estimated_tokens_used"] == 165
    assert result["remaining_estimated_tokens"] == 19_835
    assert result["usage"]["successful"] == 1
    assert result["usage"]["failed"] == 1
    assert result["usage"]["pending"] == 0
    assert result["usage"]["reported_input_tokens"] == 80
    assert result["usage"]["reported_output_tokens"] == 25
    assert result["usage"]["failed_unconfirmed_estimated_tokens"] == 60
    assert result["cooldown_seconds_remaining"] > 0
    assert result["provider_validity"] == "not_checked"
    assert datetime.fromisoformat(result["quota_reset_at_utc"]).tzinfo == UTC


def test_provider_budget_snapshot_tracks_usage_without_local_daily_caps(tmp_path: Path) -> None:
    config = tmp_path / "config"
    config.mkdir()
    (config / "intelligence.yaml").write_text(
        "provider: gemini\ndaily_request_limit: null\ndaily_estimated_input_token_limit: null\n",
        encoding="utf-8",
    )
    UsageLedger(tmp_path / "data" / "intelligence.sqlite3")
    result = provider_budget_snapshot(tmp_path)
    assert result["status"] == "local_ledger_only"
    assert result["configured_request_limit"] is None
    assert result["configured_estimated_token_limit"] is None
    assert result["remaining_requests"] is None
    assert result["remaining_estimated_tokens"] is None


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-27T17:21:44+00:00", "2026-12-28T08:00:00+00:00"),
        ("2026-07-01T12:00:00+00:00", "2026-07-02T07:00:00+00:00"),
        ("2026-03-08T12:00:00+00:00", "2026-03-09T07:00:00+00:00"),
        ("2026-11-01T08:30:00+00:00", "2026-11-02T08:00:00+00:00"),
    ],
)
def test_quota_reset_utc_tracks_pacific_daylight_saving(now: str, expected: str) -> None:
    actual = _next_quota_reset_utc(datetime.fromisoformat(now))
    assert actual == datetime.fromisoformat(expected)


@pytest.mark.skipif(
    not os.environ.get("REELSTUDIO_FFMPEG_BIN"),
    reason="Native test setup must configure the installed FFmpeg directory",
)
def test_encoded_static_texture_is_not_rejected_as_motion_and_real_motion_is(
    tmp_path: Path,
) -> None:
    tools = resolve_media_tools()
    width, height, frame_rate, count = 128, 192, 24, 96
    rng = np.random.default_rng(407)
    texture = rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    static_path = tmp_path / "static-encoded.mp4"
    _encode_frames(tools.ffmpeg, static_path, [texture] * count, width, height, frame_rate)
    static_spec = _motion_spec(static_path, frame_rate, count, "static")
    result = validate_motion(static_path, static_spec, tools)
    assert result["visually_static_within_tolerance"] is True
    assert max(item["mean_absolute_difference"] for item in result["frame_differences"]) <= 1.5
    assert len(set(result["decoded_sample_times"])) == 3
    assert (
        max(item["mean_absolute_difference"] for item in result["cross_gop_structural_differences"])
        < 2.0
    )

    slow_path = tmp_path / "slow-cross-gop.mp4"
    slow_frames = [np.roll(texture, shift=index // 24, axis=1) for index in range(count)]
    _encode_frames(tools.ffmpeg, slow_path, slow_frames, width, height, frame_rate)
    with pytest.raises(VideoValidationError, match="cross-GOP structural change"):
        validate_motion(slow_path, _motion_spec(slow_path, frame_rate, count, "static"), tools)

    moving_path = tmp_path / "moving-encoded.mp4"
    frames = [np.roll(texture, shift=index // 8, axis=1) for index in range(count)]
    _encode_frames(tools.ffmpeg, moving_path, frames, width, height, frame_rate)
    moving_spec = _motion_spec(moving_path, frame_rate, count, "static")
    with pytest.raises(VideoValidationError, match="predictive-frame reconstructions"):
        validate_motion(moving_path, moving_spec, tools)


def _motion_spec(path: Path, frame_rate: int, frame_count: int, mode: str) -> ReelRenderSpec:
    return ReelRenderSpec(
        source=path,
        output=path.with_name("unused.mp4"),
        width=128,
        height=192,
        duration_seconds=frame_count / frame_rate,
        frame_rate=frame_rate,
        motion=MotionSpec(mode=mode),
    )


def _encode_frames(
    ffmpeg: Path, output: Path, frames: list[np.ndarray], width: int, height: int, fps: int
) -> None:
    command = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "pipe:0",
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-g",
        "24",
        "-pix_fmt",
        "yuv420p",
        str(output),
    ]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert process.stdin is not None
    for frame in frames:
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    error = process.stderr.read() if process.stderr else b""
    assert process.wait(timeout=60) == 0, error.decode(errors="replace")
