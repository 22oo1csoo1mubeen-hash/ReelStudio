from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid
from functools import partial
from pathlib import Path

from reelstudio.pipeline.store import PipelineStore
from reelstudio.scheduling.store import ScheduleStore
from reelstudio.webapp import WebApplication, _Handler, _Server


def _app(tmp_path: Path) -> tuple[WebApplication, str, str]:
    config = tmp_path / "config"
    config.mkdir()
    (config / "pipeline.yaml").write_text(
        "schema_version: 1\ncandidates_per_language: 3\nshortlist_count: 3\n"
        "render_limit: 3\nfinal_count: 2\nmax_correction_attempts: 1\n"
        "max_rerenders_per_candidate: 1\nlanguages: [English, Hindi, Hinglish]\n",
        encoding="utf-8",
    )
    app = WebApplication(tmp_path)
    session_id = str(uuid.uuid4())
    candidate_id = "candidate_1"
    revision_id = f"{candidate_id}:r-one"
    store = PipelineStore(tmp_path)
    store.create(session_id, "evaluation", {})
    folder = (
        tmp_path
        / "references"
        / "reports"
        / "pipeline"
        / "phase19-review"
        / session_id
        / "packages"
        / candidate_id
        / "one"
    )
    folder.mkdir(parents=True)
    (folder / "reel.mp4").write_bytes(bytes(range(64)))
    (folder / "preview.jpg").write_bytes(b"preview")
    manifest = {
        "session_id": session_id,
        "candidate_id": candidate_id,
        "revision_id": revision_id,
        "mode": "evaluation",
        "selection_status": "evaluation_selected",
        "production_eligible": False,
        "text": "A synthetic test candidate.",
        "language": "English",
        "category": "life",
        "background": {"asset_id": "asset_1", "provider": "fixture", "evaluation_only": True},
        "music_recommendation": {"options": [{"track_title": "Sample", "artist_name": "Artist"}]},
        "quality_assessment": {"checks": []},
        "artifacts": {"video": "reel.mp4", "preview": "preview.jpg"},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    store.record(session_id, "package", "package", "complete", {"packages": [str(folder)]})
    store.finish(session_id, "completed", {"selected": 1})
    return app, candidate_id, revision_id


def _serve(app: WebApplication) -> tuple[_Server, str, threading.Thread]:
    handler = partial(_Handler, app=app)
    server = _Server(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{server.server_address[1]}", thread


def test_web_state_reviews_and_preferences_are_persisted(tmp_path: Path) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    state = app.state()
    assert state["ready"] is True
    assert state["packages"][0]["text"] == "A synthetic test candidate."
    assert state["packages"][0]["generation_trigger"] == "manual"
    assert "_folder" not in state["packages"][0]
    app.review(candidate_id, revision_id, "approved", "Creative pass")
    assert app.state()["packages"][0]["review"]["decision"] == "approved"
    assert app.store.history(state["sessions"][0]["session_id"])[-1]["stage"] == "owner_review"
    saved = app.save_preferences({"quantity": 1, "mode": "custom", "language": "Hindi"})
    assert saved == {"quantity": 1, "mode": "custom", "language": "Hindi"}
    assert app.preferences() == saved


def test_web_request_validation_and_idempotency(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _app(tmp_path)
    monkeypatch.setattr(app, "_run_worker", lambda *_args: None)
    request_id = "request_123"
    first = app.start_run(request_id, {"request_id": request_id, "quantity": 1, "live": False})
    second = app.start_run(request_id, {"request_id": request_id, "quantity": 1, "live": False})
    assert first["duplicate"] is False
    assert second == {"session_id": first["session_id"], "duplicate": True}
    try:
        app.save_preferences({"quantity": 7})
    except ValueError as exc:
        assert "one or two" in str(exc)
    else:
        raise AssertionError("Unsupported quantity must be rejected.")


def test_web_video_range_evaluation_download_and_production_block(tmp_path: Path) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    server, base, thread = _serve(app)
    try:
        request = urllib.request.Request(
            f"{base}/api/media/{candidate_id}/{revision_id}", headers={"Range": "bytes=3-7"}
        )
        with urllib.request.urlopen(request) as response:
            assert response.status == 206
            assert response.headers["Content-Range"] == "bytes 3-7/64"
            assert response.read() == bytes(range(3, 8))
        with urllib.request.urlopen(
            f"{base}/api/export/evaluation/{candidate_id}/{revision_id}"
        ) as response:
            assert response.status == 200
            assert response.headers["X-ReelStudio-Export"] == "evaluation-only"
        try:
            urllib.request.urlopen(f"{base}/api/export/production/{candidate_id}/{revision_id}")
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
        else:
            raise AssertionError("Evaluation package cannot be production-exported.")
        try:
            urllib.request.urlopen(f"{base}/api/media/%2e%2e/%2e%2e/data/intelligence.sqlite3")
        except urllib.error.HTTPError as exc:
            assert exc.code in {400, 404}
        else:
            raise AssertionError("Path traversal must not serve local database files.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_schedule_api_requires_activation_and_reports_actual_registration(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)

    class Tasks:
        def __init__(self) -> None:
            self.registered = False

        def status(self):
            return {
                "registered": self.registered,
                "enabled": self.registered,
                "state": "ready" if self.registered else "not_registered",
            }

        def register_daily(self, _config, _root):
            self.registered = True
            return {"registered": True, "enabled": True}

        def disable(self):
            self.registered = False
            return self.status()

    app.schedule.tasks = Tasks()
    server, base, thread = _serve(app)
    try:
        with urllib.request.urlopen(f"{base}/api/schedule") as response:
            initial = json.loads(response.read())
        assert initial["enabled"] is False
        assert initial["registered"] is False
        payload = {
            "enabled": True,
            "daily_time": "08:30",
            "timezone": "Asia/Kolkata",
            "quantity": 2,
            "mode": "evaluation",
            "saved_candidate_test": False,
            "preferences": {},
            "missed_policy": "recover_latest",
            "retry_limit": 2,
            "retry_cooldown_minutes": 15,
            "activation_confirmed": False,
        }
        request = urllib.request.Request(
            f"{base}/api/schedule",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(request)
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
            assert "Explicit confirmation" in json.loads(exc.read())["error"]
        else:
            raise AssertionError("A recurring schedule must require explicit activation.")
        assert app.schedule.store.config().enabled is False
        payload["activation_confirmed"] = True
        request = urllib.request.Request(
            f"{base}/api/schedule",
            data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request) as response:
            enabled = json.loads(response.read())
        assert enabled["enabled"] is True
        assert enabled["registered"] is True
        assert enabled["state"] == "waiting"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_packages_show_scheduled_origin_from_persistent_execution(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    session_id = app.state()["sessions"][0]["session_id"]
    store = ScheduleStore(tmp_path)
    execution, claimed = store.claim(
        execution_id="scheduled-execution",
        occurrence_key="daily:2026-12-26",
        local_date="2026-12-26",
        intended_at="2026-12-26T08:30:00+05:30",
        trigger_source="scheduled",
        quantity=2,
        config_json="{}",
        owner="test-owner",
        retry_limit=2,
    )
    assert claimed
    store.set_session(execution["execution_id"], session_id)
    package = app.state()["packages"][0]
    assert package["generation_trigger"] == "scheduled"
    assert package["generation_date"] == "2026-12-26"


def test_web_mutations_reject_foreign_origin(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    server, base, thread = _serve(app)
    try:
        body = json.dumps({"quantity": 1}).encode()
        request = urllib.request.Request(
            f"{base}/api/preferences",
            data=body,
            method="POST",
            headers={"Content-Type": "application/json", "Origin": "http://example.invalid"},
        )
        try:
            urllib.request.urlopen(request)
        except urllib.error.HTTPError as exc:
            assert exc.code == 403
        else:
            raise AssertionError("Foreign browser origins must be blocked.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_resume_rejects_non_boolean_live_setting(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    session_id = app.state()["sessions"][0]["session_id"]
    server, base, thread = _serve(app)
    try:
        request = urllib.request.Request(
            f"{base}/api/sessions/{session_id}/resume",
            data=json.dumps({"live": "false"}).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(request)
        except urllib.error.HTTPError as exc:
            assert exc.code == 400
            assert "boolean" in json.loads(exc.read())["error"]
        else:
            raise AssertionError("String values must not enable live inference on resume.")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_music_revision_preserves_original_video_and_records_lineage(
    tmp_path: Path, monkeypatch
) -> None:
    import reelstudio.ranking.corrections as corrections

    app, candidate_id, revision_id = _app(tmp_path)
    monkeypatch.setattr(
        corrections,
        "recommend_music_alternative",
        lambda _root, _candidate: {
            "options": [{"track_title": "New option", "artist_name": "Local catalog"}]
        },
    )
    original = app.find_package(candidate_id, revision_id)
    assert original is not None
    original_bytes = (original[1] / "reel.mp4").read_bytes()
    result = app.regenerate_music(candidate_id, revision_id)
    assert result["parent_revision_id"] == revision_id
    assert result["render_reused"] is True
    revised = app.find_package(candidate_id, result["revision_id"])
    assert revised is not None
    assert (revised[1] / "reel.mp4").read_bytes() == original_bytes
    assert (
        json.loads((revised[1] / "manifest.json").read_text())["parent_revision_id"] == revision_id
    )
    history = app.store.history(original[0]["session_id"])
    assert any(event["stage"] == "owner_correction" for event in history)
