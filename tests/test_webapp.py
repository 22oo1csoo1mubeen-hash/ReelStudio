from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid
from functools import partial
from pathlib import Path

import pytest

from reelstudio.intelligence.usage import UsageLedger
from reelstudio.originality.fingerprinting import fingerprint_from_record
from reelstudio.originality.store import CreativeMemory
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
    store.record(
        session_id,
        "preflight",
        "preflight",
        "complete",
        {"plan": {"live_generation": True}},
    )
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
        "quality_assessment": {
            "checks": [
                {"check_id": "technical.full_decode", "status": "pass"},
                {"check_id": "visual.background_fit", "status": "fail"},
                {"check_id": "creative.originality", "status": "not_assessed"},
            ],
            "technical_validity_status": "pass",
            "creative_quality_status": "review_required",
            "originality_status": "not_assessed",
            "missing_evidence": ["owner preference"],
        },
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
    memory = CreativeMemory(tmp_path)
    memory.save_fingerprint(
        fingerprint_from_record(
            {"candidate_id": candidate_id, "display_text": "A synthetic test candidate."}
        ),
        state="evaluated",
    )
    state = app.state()
    assert state["ready"] is True
    assert state["packages"][0]["text"] == "A synthetic test candidate."
    assert state["packages"][0]["generation_mode"] == "fresh_generation"
    assert state["packages"][0]["generation_trigger"] == "manual"
    quality = state["packages"][0]["quality"]
    assert [check["status"] for check in quality["checks"]] == [
        "pass",
        "fail",
        "not_assessed",
    ]
    assert quality["originality_status"] == "not_assessed"
    assert "_folder" not in state["packages"][0]
    app.review(candidate_id, revision_id, "approved", "Creative pass")
    assert app.state()["packages"][0]["review"]["decision"] == "approved"
    assert memory.get(candidate_id) is not None
    assert memory.counts()["selected"] == 1
    assert app.store.history(state["sessions"][0]["session_id"])[-1]["stage"] == "owner_review"
    saved = app.save_preferences({"quantity": 1, "mode": "custom", "language": "Hindi"})
    assert saved == {"quantity": 1, "mode": "custom", "language": "Hindi"}
    assert app.preferences() == saved


def test_web_request_validation_and_idempotency(tmp_path: Path, monkeypatch) -> None:
    app, cid, rid = _app(tmp_path)
    app.review(cid, rid, "approved")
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


def test_feedback_api_storage_is_revision_bound_and_does_not_change_eligibility(
    tmp_path: Path,
) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    result = app.record_feedback(
        {
            "candidate_id": candidate_id,
            "revision_id": revision_id,
            "ratings": {"content": 5, "music": 2},
            "favorite": True,
            "notes": "Synthetic test note",
        }
    )
    assert result["duplicate"] is False
    package = app.state()["packages"][0]
    assert package["production_eligible"] is False
    assert result["personalization"]["owner_feedback_count"] == 1
    with pytest.raises(ValueError, match="exact saved candidate revision"):
        app.record_feedback({"candidate_id": candidate_id, "revision_id": "another-revision"})


def test_feedback_gallery_import_and_personalization_preference_toggle(tmp_path: Path) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    rating_file = {
        "key": {
            "candidate_id": candidate_id,
            "revision_id": revision_id,
            "saved_at": "2026-12-26T10:00:00Z",
            "background": "4",
            "music": "2",
        }
    }
    assert app.import_feedback({"ratings": rating_file}) == {"imported": 1, "duplicates": 0}
    assert app.import_feedback({"ratings": rating_file}) == {"imported": 0, "duplicates": 1}
    saved = app.save_preferences(
        {"quantity": 2, "mode": "automatic", "personalization_enabled": False}
    )
    assert saved["personalization_enabled"] is False
    assert app.feedback.enabled() is False
    assert app.withdraw_feedback({"candidate_id": candidate_id, "revision_id": revision_id}) == {
        "withdrawn_from_learning": 1
    }
    assert app.state()["personalization"]["status"] == "paused"


def test_web_new_run_defaults_to_fresh_generation(tmp_path: Path, monkeypatch) -> None:
    app, cid, rid = _app(tmp_path)
    app.review(cid, rid, "approved")
    observed: dict[str, object] = {}
    finished = threading.Event()

    def capture_worker(engine, session_id, preferences, live) -> None:
        observed.update(session_id=session_id, preferences=preferences, live=live)
        finished.set()

    monkeypatch.setattr(app, "_run_worker", capture_worker)
    result = app.start_run("fresh-default-1", {"request_id": "fresh-default-1"})

    assert result["duplicate"] is False
    assert finished.wait(timeout=2)
    assert observed["live"] is True
    session_id = str(observed["session_id"])
    assert len(session_id) == 36
    session = app.session_view(session_id)
    assert session is not None
    assert session["generation_mode"] == "fresh_generation"
    assert session["packages"] == []


def test_web_saved_candidate_use_requires_explicit_offline_evaluation(
    tmp_path: Path, monkeypatch
) -> None:
    app, cid, rid = _app(tmp_path)
    app.review(cid, rid, "approved")
    observed: dict[str, object] = {}
    finished = threading.Event()

    def capture_worker(engine, session_id, preferences, live) -> None:
        observed.update(session_id=session_id, live=live)
        finished.set()

    monkeypatch.setattr(app, "_run_worker", capture_worker)
    result = app.start_run(
        "offline-explicit-1",
        {"request_id": "offline-explicit-1", "offline_evaluation": True},
    )

    assert finished.wait(timeout=2)
    assert observed["live"] is False
    session = app.session_view(str(observed["session_id"]))
    assert session is not None
    assert session["generation_mode"] == "saved_candidate_evaluation"
    assert result["duplicate"] is False


def test_web_run_rejects_conflicting_generation_mode_fields(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    try:
        app.start_run(
            "conflicting-mode-1",
            {"request_id": "conflicting-mode-1", "live": True, "offline_evaluation": True},
        )
    except ValueError as exc:
        assert "Choose either" in str(exc)
    else:
        raise AssertionError("Conflicting fresh/offline mode fields must be rejected.")


def test_failed_provider_session_shows_only_sanitized_http_summary(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    session_id = "provider-failure-fixture"
    app.store.create(session_id, "evaluation", {})
    app.store.record(
        session_id, "preflight", "preflight", "complete", {"plan": {"live_generation": True}}
    )
    app.store.record(
        session_id,
        "generation",
        "generation:Hindi",
        "failed",
        {"message": "Generation stopped (provider_http_503); GEMINI_API_KEY=fixture-secret"},
    )
    app.store.finish(
        session_id,
        "failed",
        {"last_error_message": "provider_http_503 GEMINI_API_KEY=fixture-secret"},
    )

    session = app.session_view(session_id)
    assert session is not None
    assert session["generation_mode"] == "fresh_generation"
    assert session["state"]["failure_summary"] == (
        "Gemini returned HTTP 503 (temporarily unavailable). This is a provider response, "
        "not a local budget stop. The session remains resumable."
    )
    assert "fixture-secret" not in json.dumps(session)


def test_failed_local_token_budget_explains_safety_limit_and_remaining_allowance(
    tmp_path: Path,
) -> None:
    app, _, _ = _app(tmp_path)
    session_id = "local-budget-failure"
    app.store.create(session_id, "evaluation", {})
    app.store.finish(
        session_id,
        "failed",
        {
            "last_error": "PipelineError",
            "last_error_message": (
                "Local token budget cannot safely fit the generation batch "
                "(estimated batch 3600; 1605 remain)."
            ),
        },
    )

    session = app.session_view(session_id)

    assert session is not None
    assert session["state"]["failure_code"] == "local_token_budget"
    assert "before Gemini was called" in session["state"]["failure_summary"]
    assert "not Google's live quota" in session["state"]["failure_summary"]
    assert "Local token budget cannot safely fit" not in json.dumps(session)


def test_failed_http_429_is_classified_as_provider_rate_limit(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    session_id = "provider-rate-limit"
    app.store.create(session_id, "evaluation", {})
    app.store.finish(
        session_id,
        "failed",
        {"last_error": "provider_http_429", "last_error_message": "provider_http_429"},
    )

    session = app.session_view(session_id)

    assert session is not None
    assert session["state"]["failure_code"] == "provider_http_429"
    assert "Gemini returned HTTP 429 (rate limit)" in session["state"]["failure_summary"]
    assert "local allowance" in session["state"]["failure_summary"]


def test_failed_local_request_budget_is_not_misreported_as_provider_failure(
    tmp_path: Path,
) -> None:
    app, _, _ = _app(tmp_path)
    session_id = "local-request-budget"
    app.store.create(session_id, "evaluation", {})
    app.store.finish(
        session_id,
        "failed",
        {
            "last_error": "PipelineError",
            "last_error_message": (
                "Local daily Gemini request budget cannot fit the generation batch "
                "(needs 3; 2 remain)."
            ),
        },
    )

    session = app.session_view(session_id)

    assert session is not None
    assert session["state"]["failure_code"] == "local_request_budget"
    assert "Stopped before Gemini was called" in session["state"]["failure_summary"]


def test_state_and_budget_endpoint_show_only_local_provider_allowance(tmp_path: Path) -> None:
    app, _, _ = _app(tmp_path)
    (tmp_path / "config" / "intelligence.yaml").write_text(
        "provider: gemini\ndaily_request_limit: 16\ndaily_estimated_input_token_limit: 20000\n",
        encoding="utf-8",
    )
    UsageLedger(tmp_path / "data" / "intelligence.sqlite3").reserve(
        "gemini", "test-model", "creative_line", 250, 200, 16
    )
    budget = app.state()["provider_budget"]
    assert budget["status"] == "local_ledger_only"
    assert budget["remaining_requests"] == 15
    assert budget["remaining_estimated_tokens"] == 19_550
    assert budget["provider_validity"] == "not_checked"

    server, base, thread = _serve(app)
    try:
        with urllib.request.urlopen(f"{base}/api/budget") as response:
            payload = json.loads(response.read())
        assert payload["remaining_requests"] == 15
        assert payload["remaining_estimated_tokens"] == 19_550
        assert "GEMINI_API_KEY" not in json.dumps(payload)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_live_run_is_blocked_before_session_creation_during_provider_cooldown(
    tmp_path: Path,
) -> None:
    app, _, _ = _app(tmp_path)
    (tmp_path / "config" / "intelligence.yaml").write_text(
        "provider: gemini\ndaily_request_limit: 16\ndaily_estimated_input_token_limit: 20000\n",
        encoding="utf-8",
    )
    ledger = UsageLedger(tmp_path / "data" / "intelligence.sqlite3")
    ledger.set_cooldown("gemini", 60)
    session_ids_before = {item["session_id"] for item in app.store.recent_sessions(20)}

    with pytest.raises(RuntimeError, match="no new inference was sent"):
        app.start_run("cooldownrequest1", {"quantity": 1})

    assert app.active_session is None
    assert {item["session_id"] for item in app.store.recent_sessions(20)} == session_ids_before


def test_live_pipeline_retries_saved_work_after_temporary_503(tmp_path: Path, monkeypatch) -> None:
    app, _, _ = _app(tmp_path)
    monkeypatch.setattr("reelstudio.webapp.time.sleep", lambda _seconds: None)
    app._provider_budget = lambda: {"cooldown_seconds_remaining": 0}  # type: ignore[method-assign]

    class Store:
        value = {
            "status": "failed",
            "state": {"last_error": "provider_http_503", "provider_usage": {"requests": 1}},
        }
        recorded_events = []

        def session(self, _session_id):
            return self.value

        def finish(self, _session_id, status, state):
            self.value = {"status": status, "state": state}

        def record(self, _session_id, stage, operation_key, status, payload):
            self.recorded_events.append((stage, operation_key, status, payload))

        def events(self, _session_id):
            return [
                {"status": status, "payload": payload}
                for _stage, _key, status, payload in self.recorded_events
            ]

    class Engine:
        def __init__(self):
            self.store = Store()
            self.calls = 0

        def run(self, **_kwargs):
            self.calls += 1
            if self.calls == 1:
                self.store.record(
                    "session",
                    "generation",
                    "generation:Hindi",
                    "failed",
                    {"error": "provider_http_503"},
                )
                raise RuntimeError("temporary provider outage")
            self.store.finish("session", "completed", {"generated": 3})

    engine = Engine()
    app._run_with_provider_recovery(
        engine,
        "session",
        mode="evaluation",
        live=True,
        saved_only=False,
    )

    assert engine.calls == 2
    assert engine.store.value["status"] == "completed"
    assert engine.store.recorded_events[0][2] == "failed"
    assert engine.store.recorded_events[1][2] == "waiting"


def test_saved_session_resume_waits_through_active_cooldown_automatically(
    tmp_path: Path, monkeypatch
) -> None:
    app, _, _ = _app(tmp_path)
    monkeypatch.setattr("reelstudio.webapp.time.sleep", lambda _seconds: None)
    app._provider_budget = lambda: {"cooldown_seconds_remaining": 12}  # type: ignore[method-assign]

    class Store:
        value = {"status": "failed", "state": {"provider_usage": {"requests": 1}}}
        records = []

        def session(self, _session_id):
            return self.value

        def finish(self, _session_id, status, state):
            self.value = {"status": status, "state": state}

        def record(self, _session_id, stage, operation_key, status, payload):
            self.records.append((operation_key, status, payload))

    class Engine:
        def __init__(self):
            self.store = Store()
            self.calls = 0

        def run(self, **_kwargs):
            self.calls += 1
            self.store.finish("session", "completed", {})

    engine = Engine()
    app._run_with_provider_recovery(
        engine,
        "session",
        mode="evaluation",
        live=True,
        saved_only=False,
    )

    assert engine.calls == 1
    assert engine.store.records[0][1] == "waiting"
    assert engine.store.value["status"] == "completed"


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
            disposition = response.headers["Content-Disposition"]
            assert disposition.startswith('attachment; filename="ReelStudio-')
            assert disposition.endswith('.mp4"')
            assert "evaluation-" not in disposition
            assert candidate_id not in disposition
        from reelstudio.webapp import _download_filename

        assert (
            _download_filename(
                {
                    "language": "Hindi",
                    "category": "Heartbreak",
                    "text": 'Tumne toh "bade aaram" se alvida keh diya 🥀',
                    "revision_id": "abc:r-9a4c12ef",
                },
                created_at="2027-01-01T10:00:00+00:00",
            )
            == "ReelStudio-2027-01-01-hindi-heartbreak-tumne-toh-bade-aaram-se-12ef.mp4"
        )
        assert _download_filename({}, created_at="2027-01-01") == "ReelStudio-2027-01-01-reel.mp4"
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
    import reelstudio.pipeline.regenerate as regen
    import reelstudio.ranking.corrections as corrections

    app, candidate_id, revision_id = _app(tmp_path)

    def _offline_live(_root, _manifest):
        raise RuntimeError("offline test fixture")

    monkeypatch.setattr(regen, "regenerate_music_live", _offline_live)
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


def test_package_exposes_honest_unavailable_music_reason(tmp_path: Path) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, _ = found
    manifest["music_recommendation"] = {
        "provider_status": "offline fallback; no sufficiently matched curated verified track",
        "source_limitations": ["No sufficiently matched verified track is available."],
        "manual_verification_required": True,
        "options": [
            {
                "title": "Scene-first",
                "track_title": None,
                "artist_name": None,
                "rationale": "Search for subtle instrumental music.",
                "search_terms": ["soft understated reel music"],
            }
        ],
    }
    manifest["quality_assessment"] = {
        "originality_status": "not_assessed",
        "checks": [
            {
                "check_id": "originality.history",
                "dimension": "originality",
                "status": "pass",
                "applicability": "required",
                "critical": False,
            }
        ],
    }
    manifest["originality"] = {"decision": "pass"}
    manifest["transformation_lineage"] = {
        "source_sha256": "source-hash",
        "derived_render_sha256": "render-hash",
        "treatment": {"selection_basis": "controlled fixture"},
    }
    package = app._package(manifest)
    assert package["music"][0]["track_title"] is None
    assert package["music_recommendation"]["provider_status"].startswith("offline fallback")
    assert package["music_recommendation"]["source_limitations"] == [
        "No sufficiently matched verified track is available."
    ]
    assert package["quality"]["originality_status"] == "pass"
    assert package["originality"]["decision"] == "pass"
    assert package["transformation_lineage"]["source_sha256"] == "source-hash"
    assert package["transformation_lineage"]["derived_render_sha256"] == "render-hash"


def test_music_regeneration_preserves_saved_tone_and_writing_format(
    tmp_path: Path, monkeypatch
) -> None:
    import reelstudio.pipeline.regenerate as regen
    from reelstudio.ranking import corrections

    app, candidate_id, revision_id = _app(tmp_path)
    monkeypatch.setattr(
        app.pipeline.content,
        "get_candidate",
        lambda _: {
            "primary_category": "POV",
            "emotional_tone": "affectionate",
            "format": "short POV expression",
        },
    )
    observed = {}

    def _offline_live(_root, _manifest):
        raise RuntimeError("offline test fixture")

    def recommendation(_root, candidate):
        observed["tone"] = candidate.tone
        observed["writing_format"] = candidate.writing_format
        return {"provider_status": "fixture", "options": []}

    monkeypatch.setattr(regen, "regenerate_music_live", _offline_live)
    monkeypatch.setattr(corrections, "recommend_music_alternative", recommendation)
    result = app.regenerate_music(candidate_id, revision_id)
    assert observed == {"tone": "affectionate", "writing_format": "short POV expression"}
    assert result["revision_id"] != revision_id
    assert result["parent_revision_id"] == revision_id


def _seed_brief_for_regen(tmp_path: Path, manifest: dict, folder: Path) -> Path:
    from reelstudio.direction.models import (
        BackgroundDirection,
        ContentDirection,
        CreativeBrief,
        PlaybackDirection,
        ReferenceGuidance,
        TypographyDirection,
    )

    bg_file = tmp_path / "assets" / "backgrounds" / "src.jpg"
    bg_file.parent.mkdir(parents=True, exist_ok=True)
    bg_file.write_bytes(b"fake-jpg")
    brief = CreativeBrief(
        brief_id="brief-regen-1",
        schema_version=1,
        created_at="2026-12-29T00:00:00+00:00",
        content=ContentDirection(
            candidate_id=manifest["candidate_id"],
            display_text=manifest["text"],
            language=manifest.get("language", "English"),
            script="Latin",
            category=manifest.get("category", "life"),
            emotional_tone=manifest.get("tone", "reflective"),
            writing_format="one-liner",
            creative_intent="quiet reflection",
            audience_context="general",
            reading_time_seconds=3,
            word_count=len(str(manifest["text"]).split()),
        ),
        creative_intent="quiet reflection",
        emotional_visual_direction="calm scene",
        reference_guidance=ReferenceGuidance(
            status="insufficient_evidence",
            note="fixture",
        ),
        background=BackgroundDirection(
            mode="static_photo",
            desired_subject="window",
            atmosphere="quiet",
            search_concepts=("window",),
            asset_id="asset-old-1",
            provider="pixabay",
            source_path=str(bg_file),
            source_page="https://example.com/old",
            creator="creator-a",
            license_name="Pixabay Content License",
            license_url="https://example.com/license",
            dimensions=(1080, 1920),
            source_duration_seconds=None,
            relevance_score=0.8,
            selection_reason="fixture",
            evaluation_only=True,
            production_eligible=False,
            asset_sha256="oldsha256",
        ),
        typography=TypographyDirection(
            style="serif",
            font_family="Cormorant Garamond",
            target_size_px=64,
            minimum_size_px=52,
            maximum_size_px=86,
            alignment="center",
            font_weight=500,
            italic=False,
            line_height=1.2,
            preferred_anchor="auto",
            line_breaking="natural",
            text_color_preference="auto",
            contrast_treatment="soft shadow",
            composition_aesthetic="minimal",
        ),
        playback=PlaybackDirection(
            duration_seconds=9.5,
            trim_start_seconds=0.0,
            trim_end_seconds=None,
            playback_speed=1.0,
            photo_motion="static",
            motion_start_scale=1.0,
            motion_end_scale=1.0,
        ),
        visual_treatment={"recipe_id": "golden_memory"},
        validation={},
        warnings=(),
        overrides={},
        decision_method="rule",
        model_used=None,
        evaluation_mode=True,
    )
    brief_path = folder / "brief.json"
    brief_path.write_text(brief.to_json(), encoding="utf-8")
    manifest["artifacts"]["brief"] = str(brief_path)
    manifest["visual_treatment"] = {"recipe_id": "golden_memory"}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return brief_path


def _fake_save_render(monkeypatch, captured: list[dict]) -> None:
    import reelstudio.pipeline.regenerate as regen

    def _save(
        *,
        root,
        manifest,
        folder,
        brief,
        component,
        seed,
        extra_manifest=None,
        music_override=None,
        text_override=None,
    ):
        captured.append(
            {
                "component": component,
                "brief": brief,
                "text_override": text_override,
                "seed": seed,
            }
        )
        new_rev = f"{manifest['candidate_id']}:r-fake{len(captured)}"
        dest = folder.parent / f"fake{len(captured)}"
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "reel.mp4").write_bytes(b"mp4-bytes")
        (dest / "preview.jpg").write_bytes(b"jpg-bytes")
        child = {
            **manifest,
            "revision_id": new_rev,
            "parent_revision_id": manifest["revision_id"],
            "text": text_override if text_override is not None else manifest["text"],
            "visual_treatment": dict(brief.visual_treatment),
            "regenerated_component": component,
        }
        (dest / "manifest.json").write_text(json.dumps(child), encoding="utf-8")
        return child, dest, new_rev

    monkeypatch.setattr(regen, "_save_rendered_revision", _save)


def test_regenerate_typography_bounds_anchor_and_validation(tmp_path: Path, monkeypatch) -> None:
    from reelstudio.direction.models import composition_request

    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    res_low = app.regenerate_component(
        "typography",
        candidate_id,
        revision_id,
        {
            "font_family": "Inter",
            "target_size_px": 48,
            "alignment": "left",
            "preferred_anchor": "top",
        },
    )
    assert res_low["component"] == "typography"
    b_low = captured[-1]["brief"]
    assert b_low.typography.font_family == "Inter"
    assert b_low.typography.minimum_size_px == 48
    assert b_low.typography.target_size_px == 48
    spec_low = composition_request(b_low, tmp_path / "out.mp4")
    assert spec_low.anchor == "top-center"
    assert spec_low.alignment == "left"
    assert spec_low.position == (0.5, 0.14)

    app.regenerate_component(
        "typography",
        candidate_id,
        revision_id,
        {
            "font_family": "Caveat",
            "target_size_px": 100,
            "alignment": "center",
            "preferred_anchor": "bottom",
        },
    )
    b_high = captured[-1]["brief"]
    assert b_high.typography.maximum_size_px == 100
    assert composition_request(b_high, tmp_path / "out2.mp4").anchor == "bottom-center"

    import pytest

    with pytest.raises(ValueError, match="Unsupported font family"):
        app.regenerate_component(
            "typography", candidate_id, revision_id, {"font_family": "Comic Sans"}
        )
    with pytest.raises(ValueError, match="between 48 and 100"):
        app.regenerate_component("typography", candidate_id, revision_id, {"target_size_px": 140})


def test_regenerate_transformation_picks_distinct_recipe(tmp_path: Path, monkeypatch) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    res = app.regenerate_component("transformation", candidate_id, revision_id)
    assert res["component"] == "transformation"
    new_recipe = captured[-1]["brief"].visual_treatment["recipe_id"]
    assert new_recipe and new_recipe != "golden_memory"
    assert captured[-1]["brief"].visual_treatment["retransform_source"] == "original"


def test_regenerate_transformation_falls_back_to_transformed_when_raw_missing(
    tmp_path: Path, monkeypatch
) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    # Simulate an already-approved reel whose original raw file was previously cleaned up.
    brief_path = Path(str((manifest.get("artifacts") or {})["brief"]))
    brief_data = json.loads(brief_path.read_text(encoding="utf-8"))
    raw_path = Path(brief_data["background"]["source_path"])
    tx_path = tmp_path / "data" / "transformed_fallback.png"
    tx_path.parent.mkdir(parents=True, exist_ok=True)
    tx_path.write_bytes(raw_path.read_bytes())
    raw_path.unlink()
    manifest.setdefault("visual_treatment", {})["transformed_background_path"] = str(tx_path)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    res = app.regenerate_component("transformation", candidate_id, revision_id)
    assert res["component"] == "transformation"
    assert captured[-1]["brief"].background.source_path == str(tx_path)
    assert captured[-1]["brief"].visual_treatment["retransform_source"] == "transformed_fallback"


def test_session_view_orders_revisions_oldest_to_newest_for_frontend_fold(
    tmp_path: Path, monkeypatch
) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    first = app.regenerate_component(
        "typography", candidate_id, revision_id, {"font_family": "Inter"}
    )
    second = app.regenerate_component(
        "typography", candidate_id, first["revision_id"], {"font_family": "Caveat"}
    )
    view = app.session_view(str(manifest["session_id"]))
    assert view is not None
    rev_ids = [
        pkg["revision_id"] for pkg in view["packages"] if pkg["candidate_id"] == candidate_id
    ]
    assert rev_ids[-2:] == [first["revision_id"], second["revision_id"]]


def test_approve_preserves_raw_background_while_reject_cleans_it(tmp_path: Path) -> None:
    import shutil
    import sqlite3

    app, candidate_id, revision_id = _app(tmp_path)
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        Path(__file__).resolve().parents[1] / "config" / "backgrounds.yaml",
        tmp_path / "config" / "backgrounds.yaml",
    )
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    raw = tmp_path / "assets" / "backgrounds" / "pixabay" / "videos" / "keep_me.mp4"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(b"x" * 2048)
    manifest.setdefault("background", {})["asset_id"] = "keep_me"
    manifest["background"]["source_path"] = str(raw)
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    app.review(candidate_id, revision_id, "approved")
    assert raw.exists()

    # On reject of a different revision, raw cleanup still runs.
    raw2 = tmp_path / "assets" / "backgrounds" / "pixabay" / "videos" / "drop_me.mp4"
    raw2.write_bytes(b"y" * 2048)
    rev2 = f"{candidate_id}:r-rej"
    folder2 = folder.parent / "rej"
    folder2.mkdir(parents=True, exist_ok=True)
    m2 = {
        **manifest,
        "revision_id": rev2,
        "background": {**manifest["background"], "asset_id": "drop_me", "source_path": str(raw2)},
    }
    (folder2 / "manifest.json").write_text(json.dumps(m2), encoding="utf-8")
    with sqlite3.connect(app.db_path) as db:
        db.execute(
            "INSERT INTO web_revisions VALUES(?,?,?,?,?)",
            (candidate_id, rev2, str(folder2), revision_id, "2026-12-29T12:00:00+00:00"),
        )
    app.review(candidate_id, rev2, "rejected", "unsuitable_background")
    assert not raw2.exists()


def test_regenerate_background_excludes_old_asset_and_sha(tmp_path: Path, monkeypatch) -> None:
    import shutil

    import reelstudio.pipeline.regenerate as regen

    app, candidate_id, revision_id = _app(tmp_path)
    shutil.copy2(
        Path(__file__).resolve().parents[1] / "config" / "backgrounds.yaml",
        tmp_path / "config" / "backgrounds.yaml",
    )
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    monkeypatch.setattr(
        regen.BackgroundDiscovery,
        "replenish_for_queries",
        lambda self, **kw: {"downloaded": ["asset-new-2"]},
    )
    observed: dict = {}

    def _fake_create_brief(self, cid, **kw):
        observed["exclude_asset_ids"] = kw.get("exclude_asset_ids")
        observed["exclude_asset_hashes"] = kw.get("exclude_asset_hashes")
        observed["prefer_asset_ids"] = kw.get("prefer_asset_ids")
        from reelstudio.direction.models import CreativeBrief

        old = CreativeBrief.from_json((folder / "brief.json").read_text(encoding="utf-8"))
        from dataclasses import replace

        return replace(
            old,
            background=replace(old.background, asset_id="asset-new-2", asset_sha256="newsha256"),
        )

    monkeypatch.setattr(regen.CreativeDirectionEngine, "create_brief", _fake_create_brief)
    res = app.regenerate_component("background", candidate_id, revision_id)
    assert res["component"] == "background"
    assert "asset-old-1" in observed["exclude_asset_ids"]
    assert "oldsha256" in observed["exclude_asset_hashes"]
    assert observed["prefer_asset_ids"] == {"asset-new-2"}
    assert captured[-1]["brief"].background.asset_id == "asset-new-2"


def test_regenerate_content_uses_fresh_line_and_preserves_background(
    tmp_path: Path, monkeypatch
) -> None:
    import reelstudio.creativity.engine as ce
    import reelstudio.intelligence.config as ic

    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, folder = found
    _seed_brief_for_regen(tmp_path, manifest, folder)
    captured: list[dict] = []
    _fake_save_render(monkeypatch, captured)

    monkeypatch.setattr(ic, "load_intelligence_client", lambda _root: object())
    monkeypatch.setattr(
        ce.ContentGenerationEngine,
        "_generate",
        lambda self, req, **kw: {
            "candidates": [
                {"display_text": manifest["text"], "record_status": "usable"},
                {"display_text": "Fresh quiet evening line.", "record_status": "usable"},
            ]
        },
    )
    res = app.regenerate_component("content", candidate_id, revision_id)
    assert res["component"] == "content"
    assert captured[-1]["text_override"] == "Fresh quiet evening line."
    assert captured[-1]["brief"].background.asset_id == "asset-old-1"


def test_regenerate_music_live_excludes_all_three_displayed_tracks(
    tmp_path: Path, monkeypatch
) -> None:
    import reelstudio.pipeline.regenerate as regen
    from reelstudio.music.discovery import DiscoveryBatch
    from reelstudio.music.models import MusicTrack

    app, candidate_id, revision_id = _app(tmp_path)
    found = app.find_package(candidate_id, revision_id)
    assert found is not None
    manifest, _folder = found
    manifest["music_recommendation"] = {
        "options": [
            {"option_id": "opt-1-track-t1", "track_title": "Song One", "artist_name": "Artist A"},
            {"option_id": "opt-2-track-t2", "track_title": "Song Two", "artist_name": "Artist B"},
            {"option_id": "opt-3-track-t3", "track_title": "Song Three", "artist_name": "Artist C"},
        ]
    }
    observed: dict = {}

    def _fake_discover(
        self,
        ctx,
        *,
        exclude_track_ids=frozenset(),
        exclude_identity_keys=frozenset(),
        max_search_queries=2,
    ):
        from reelstudio.music.models import utc_now

        observed["excluded"] = set(exclude_track_ids)
        observed["excluded_idents"] = set(exclude_identity_keys)
        return DiscoveryBatch(
            tracks=(
                MusicTrack(
                    track_id="apple-in-4004",
                    title="Fresh Song Four",
                    artist="Artist D",
                    version="",
                    source_provider="Apple iTunes Search API",
                    source_record_id="4004",
                    source_url="https://music.apple.com/in/album/fresh/4004",
                    metadata_retrieved_at=utc_now(),
                    store_country="IN",
                    category_tags=("life",),
                    mood_tags=("reflective",),
                    energy="low",
                    tempo="unhurried",
                    vocal_preference="soft_vocals",
                    editorial_source="live_ai_verified",
                    editorial_note="Matches the reflective tone of this Reel.",
                    editorial_confidence=0.92,
                ),
            ),
            trending_track_ids=frozenset({"apple-in-4004"}),
            queries_used=("Fresh Song Four Artist D",),
            sources_used=("gemini_semantic_curator", "apple_itunes_live_search"),
            yt_trending_titles=(),
            errors=(),
            ai_verified=True,
        )

    monkeypatch.setattr(regen.FreshMusicDiscovery, "discover_for_context", _fake_discover)
    monkeypatch.setattr(regen.MusicStore, "tracks", lambda self, curated_only=False: ())
    out = regen.regenerate_music_live(tmp_path, manifest)
    assert observed["excluded"] == {"t1", "t2", "t3"}
    titles = {o.get("track_title") for o in out.get("options", [])}
    assert "Song One" not in titles
    assert "Song Two" not in titles
    assert "Song Three" not in titles


def test_feedback_rejected_for_previous_session_reels(tmp_path: Path) -> None:
    app, candidate_id, revision_id = _app(tmp_path)
    # Create a newer session so the original reel moves to Previous reels.
    newer_sid = str(uuid.uuid4())
    app.store.create(newer_sid, "evaluation", {})
    with pytest.raises(RuntimeError, match="closed for previous reels"):
        app.record_feedback(
            {
                "candidate_id": candidate_id,
                "revision_id": revision_id,
                "ratings": {"content": 4},
            }
        )
