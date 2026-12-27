from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
import uuid
from functools import partial
from pathlib import Path

import pytest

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
    app, _, _ = _app(tmp_path)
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
    app, _, _ = _app(tmp_path)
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
        "The configured provider returned HTTP 503. "
        "The session remains resumable; no saved-candidate substitution was made."
    )
    assert "fixture-secret" not in json.dumps(session)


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

    def recommendation(_root, candidate):
        observed["tone"] = candidate.tone
        observed["writing_format"] = candidate.writing_format
        return {"provider_status": "fixture", "options": []}

    monkeypatch.setattr(corrections, "recommend_music_alternative", recommendation)
    result = app.regenerate_music(candidate_id, revision_id)
    assert observed == {"tone": "affectionate", "writing_format": "short POV expression"}
    assert result["revision_id"] != revision_id
    assert result["parent_revision_id"] == revision_id
