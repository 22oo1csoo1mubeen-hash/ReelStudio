"""Loopback-only HTTP API and static host for the Phase 20 local application."""

from __future__ import annotations

import json
import mimetypes
import re
import sqlite3
import threading
import time
import uuid
from dataclasses import replace
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlsplit

from reelstudio.feedback import FeedbackMemory
from reelstudio.feedback.memory import traits_from_package
from reelstudio.pipeline.engine import PipelineEngine
from reelstudio.pipeline.store import PipelineStore
from reelstudio.reliability.operations import provider_budget_snapshot
from reelstudio.scheduling.service import ScheduleService

_IDENTIFIER = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
_AUTOMATIC_503_RESUME_LIMIT = 3
_PREFERENCE_VALUES = {
    "category": {
        "humor",
        "friendship",
        "life",
        "nostalgia",
        "motivation",
        "heartbreak",
        "romance",
        "POV",
        "shayari",
    },
    "format": {
        "one_liner",
        "short_expression",
        "multiline",
        "POV",
        "shayari",
        "dialogue",
        "observation",
        "question",
    },
    "tone": {
        "warm",
        "playful",
        "reflective",
        "romantic",
        "melancholic",
        "nostalgic",
        "wistful",
        "hopeful",
        "bold",
        "witty",
        "tender",
        "bittersweet",
        "determined",
        "calm",
    },
}
_STAGES = (
    "preflight",
    "knowledge_research",
    "generation",
    "validation_originality",
    "brief_background_music",
    "shortlist",
    "render_assess",
    "rank_select",
    "package",
    "report",
)


class WebApplication:
    """Small API facade over the existing pipeline and its SQLite session store."""

    def __init__(self, root: Path, static_dir: Path | None = None) -> None:
        self.root = root.resolve()
        self.static_dir = static_dir.resolve() if static_dir and static_dir.exists() else None
        self.pipeline = PipelineEngine(self.root)
        self.store = PipelineStore(self.root)
        self.db_path = self.store.path
        self.schedule = ScheduleService(self.root)
        self.feedback = FeedbackMemory(self.db_path)
        self.lock = threading.RLock()
        self.active_session: str | None = None
        self._init_tables()
        self._recover_orphaned_sessions()

    def _recover_orphaned_sessions(self) -> None:
        """Mark stale 'running' sessions from a prior crashed/restarted server as interrupted."""
        try:
            from reelstudio.media.background_memory import BackgroundMemory

            stale = [s for s in self.store.recent_sessions(50) if s.get("status") == "running"]
            if not stale:
                return
            bg_mem = BackgroundMemory(self.root)
            for sess in stale:
                sid = str(sess["session_id"])
                state = dict(sess.get("state") or {})
                state.setdefault("last_error", "interrupted_by_restart")
                state.setdefault(
                    "last_error_message",
                    "Previous run was interrupted by a server restart. "
                    "Click Resume saved session or start a fresh run.",
                )
                self.store.finish(sid, "interrupted", state)
                try:
                    bg_mem.release_session_reservations(sid)
                except Exception:
                    pass
        except Exception:
            pass

    def _init_tables(self) -> None:
        with sqlite3.connect(self.db_path) as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS web_preferences (
                    preference_key TEXT PRIMARY KEY, preference_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS web_reviews (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT, candidate_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL, decision TEXT NOT NULL, reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_web_reviews_candidate
                    ON web_reviews(candidate_id, event_id);
                CREATE TABLE IF NOT EXISTS web_requests (
                    request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS web_revisions (
                    candidate_id TEXT NOT NULL, revision_id TEXT NOT NULL, folder TEXT NOT NULL,
                    parent_revision_id TEXT NOT NULL, created_at TEXT NOT NULL,
                    PRIMARY KEY(candidate_id, revision_id)
                );
                CREATE TABLE IF NOT EXISTS web_downloads (
                    candidate_id TEXT NOT NULL, revision_id TEXT NOT NULL,
                    downloaded_at TEXT NOT NULL,
                    PRIMARY KEY(candidate_id, revision_id)
                );
                """
            )

    def start_schedule_now(self, request_id: str) -> dict[str, Any]:
        if not request_id or len(request_id) > 80:
            raise ValueError("Run-now request identity is invalid.")
        threading.Thread(
            target=self.schedule.run_now,
            args=(request_id,),
            name="reelstudio-schedule-manual",
            daemon=True,
        ).start()
        return {"state": "starting", "request_id": request_id}

    def start_schedule_recovery(self, execution_id: str | None) -> dict[str, Any]:
        threading.Thread(
            target=self.schedule.recover,
            args=(execution_id,),
            name="reelstudio-schedule-recovery",
            daemon=True,
        ).start()
        return {"state": "recovery_starting", "execution_id": execution_id}

    def state(self, history_limit: int = 20) -> dict[str, Any]:
        sessions = self.store.recent_sessions(history_limit)
        session_views = [
            self.session_view(item["session_id"], include_lifecycle=False) for item in sessions
        ]
        for view in session_views:
            if (
                view
                and view["status"] == "running"
                and view["session_id"] != self.active_session
                and not _recently_active(view.get("updated_at"))
            ):
                view["status"] = "interrupted"
        active_session = self.active_session or next(
            (
                view["session_id"]
                for view in session_views
                if view and view["status"] == "running" and _recently_active(view.get("updated_at"))
            ),
            None,
        )
        packages: list[dict[str, Any]] = []
        execution_by_session = {
            str(item["session_id"]): item
            for item in self.schedule.store.recent(100)
            if item.get("session_id")
        }
        for view in session_views:
            if view is None:
                continue
            execution = execution_by_session.get(view["session_id"])
            trigger = str(execution["trigger_source"]) if execution else "manual"
            for item in view["packages"]:
                item["generation_trigger"] = trigger
                item["generation_date"] = execution.get("local_date") if execution else None
        seen_revisions: set[tuple[str, str]] = set()
        for view in session_views:
            if view is None:
                continue
            for item in view["packages"]:
                identity = (item["candidate_id"], item["revision_id"])
                if identity in seen_revisions:
                    continue
                seen_revisions.add(identity)
                packages.append(item)
        reviews = self._review_map([item["candidate_id"] for item in packages])
        for package in packages:
            package["review"] = reviews.get(package["candidate_id"])
        from reelstudio.media.background_settings import load_background_settings
        from reelstudio.media.storage_policy import pending_unreviewed_reels, pipeline_video_bytes

        latest_view = next((v for v in session_views if v), None)
        latest_pkgs = latest_view["packages"] if latest_view else []
        pending_reviews = pending_unreviewed_reels(latest_pkgs)
        try:
            approved_limit_mb = load_background_settings(self.root).approved_reels_max_mb
        except Exception:
            approved_limit_mb = 5000
        return {
            "ready": self.db_path.parent.is_dir(),
            "status": "Local pipeline connected",
            "live_provider": (
                "Fresh provider generation is the default for new runs; "
                "offline saved-candidate evaluation is explicit"
            ),
            "active_session_id": active_session,
            "pending_review_count": len(pending_reviews),
            "downloaded_revisions": self._downloaded_revisions(),
            "storage": {
                "reels_used_mb": round(pipeline_video_bytes(self.root) / (1024 * 1024), 1),
                "reels_limit_mb": approved_limit_mb,
            },
            "sessions": [view for view in session_views if view],
            "packages": packages,
            "preferences": self.preferences(),
            "personalization": self.feedback.summary(),
            "schedule": {"config": self.schedule.store.config().to_dict(), "phase": 21},
            "provider_budget": self._provider_budget(),
        }

    def _downloaded_revisions(self) -> list[str]:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                "SELECT candidate_id, revision_id FROM web_downloads "
                "ORDER BY downloaded_at ASC, rowid ASC"
            ).fetchall()
        return [f"{cid}:{rid}" for cid, rid in rows]

    def mark_downloaded(self, value: dict[str, Any]) -> dict[str, Any]:
        """Persist downloaded approved Reel revisions in SQLite so all browsers stay synced."""
        from datetime import UTC, datetime

        pairs: list[tuple[str, str]] = []
        cid = str(value.get("candidate_id") or "").strip()
        rid = str(value.get("revision_id") or "").strip()
        if cid and rid:
            pairs.append((cid, rid))
        keys = value.get("keys")
        if isinstance(keys, list):
            for raw in keys[:200]:
                if not isinstance(raw, str) or ":" not in raw:
                    continue
                k_cid, k_rid = raw.split(":", 1)
                if k_cid and k_rid:
                    pairs.append((k_cid.strip(), k_rid.strip()))
        valid_pairs: list[tuple[str, str]] = []
        for p_cid, p_rid in pairs:
            if _IDENTIFIER.fullmatch(p_cid) and re.fullmatch(r"[A-Za-z0-9:_-]{1,160}", p_rid):
                valid_pairs.append((p_cid, p_rid))
        if not valid_pairs:
            raise ValueError("No valid candidate revision was provided.")
        now = datetime.now(UTC).isoformat()
        with sqlite3.connect(self.db_path) as db:
            db.executemany(
                "INSERT OR IGNORE INTO web_downloads (candidate_id, revision_id, downloaded_at) "
                "VALUES (?, ?, ?)",
                [(p_cid, p_rid, now) for p_cid, p_rid in valid_pairs],
            )
        return {"downloaded_revisions": self._downloaded_revisions()}

    def _provider_budget(self) -> dict[str, Any]:
        """Expose the local ledger only; never query or imply Google's live quota."""
        try:
            return provider_budget_snapshot(self.root)
        except (OSError, sqlite3.Error, ValueError):
            return {
                "status": "unavailable",
                "provider": "gemini",
                "provider_validity": "not_checked",
            }

    def provider_budget(self) -> dict[str, Any]:
        return self._provider_budget()

    def session_view(
        self, session_id: str, *, include_lifecycle: bool = True
    ) -> dict[str, Any] | None:
        session = self.store.session(session_id)
        if session is None:
            return None
        stage_events = self.store.events(session_id)
        completed = {event["stage"] for event in stage_events if event["status"] == "complete"}
        current = (
            "complete"
            if session["status"] == "completed"
            else next((stage for stage in _STAGES if stage not in completed), "complete")
        )
        packages = self.pipeline.selected_packages(session_id)
        if packages:
            ids = {str(item.get("candidate_id")) for item in packages}
            marks = ",".join("?" for _ in ids)
            with sqlite3.connect(self.db_path) as db:
                revision_rows = db.execute(
                    "SELECT folder FROM web_revisions WHERE candidate_id IN "
                    f"({marks}) ORDER BY created_at ASC, rowid ASC",
                    tuple(ids),
                ).fetchall()
            for row in revision_rows:
                try:
                    child = json.loads((Path(row[0]) / "manifest.json").read_text(encoding="utf-8"))
                    if child.get("session_id") == session_id:
                        packages.append(child)
                except (OSError, json.JSONDecodeError):
                    continue
        raw_state = session.get("state", {})
        state = _safe_state(raw_state)
        generation_summary = next(
            (
                event["payload"]
                for event in stage_events
                if event["stage"] == "generation" and event["operation_key"] == "generation:summary"
            ),
            {},
        )
        preflight = next(
            (event["payload"] for event in stage_events if event["stage"] == "preflight"),
            {},
        )
        plan = preflight.get("plan", {}) if isinstance(preflight, dict) else {}
        live_generation = plan.get("live_generation") if isinstance(plan, dict) else None
        generation_mode = (
            "fresh_generation"
            if live_generation is True
            else "saved_candidate_evaluation"
            if live_generation is False
            else "unknown"
        )
        if session["status"] in {"failed", "interrupted"}:
            failed_events = [event for event in stage_events if event["status"] == "failed"]
            failure_message = (
                str(failed_events[-1]["payload"].get("message", "")) if failed_events else ""
            )
            stored_error = str(raw_state.get("last_error", ""))
            stored_message = str(raw_state.get("last_error_message", ""))
            failure_details = " ".join((stored_error, stored_message, failure_message))
            provider_code = re.search(r"\bprovider_http_(\d{3})\b", failure_details)
            local_token_failure = bool(
                re.search(r"local[_ ]token[_ ]budget", failure_details, re.IGNORECASE)
            )
            local_request_lower = failure_details.casefold()
            local_request_failure = "local_request_budget" in local_request_lower or (
                "local" in local_request_lower and "request budget" in local_request_lower
            )
            if provider_code:
                code = provider_code.group(1)
                state["failure_code"] = f"provider_http_{code}"
                if code == "429":
                    state["failure_summary"] = (
                        "Gemini returned HTTP 429 (rate limit). This is a provider response, "
                        "separate from ReelStudio's local allowance. The session remains "
                        "resumable; no saved-candidate substitution was made."
                    )
                elif code == "503":
                    state["failure_summary"] = (
                        "Gemini returned HTTP 503 (temporarily unavailable). This is a provider "
                        "response, not a local budget stop. The session remains resumable."
                    )
                else:
                    state["failure_summary"] = (
                        f"Gemini returned HTTP {code}. The session remains resumable; "
                        "no saved-candidate substitution was made."
                    )
            elif local_token_failure:
                state["failure_code"] = "local_token_budget"
                state["failure_summary"] = (
                    "Stopped before Gemini was called: the estimated generation batch does not "
                    "fit ReelStudio's remaining local token allowance. This is an app safety "
                    "limit, not Google's live quota. The allowance panel shows the current "
                    "remaining estimate and reset time in IST."
                )
            elif local_request_failure:
                state["failure_code"] = "local_request_budget"
                state["failure_summary"] = (
                    "Stopped before Gemini was called: the generation batch does not fit "
                    "ReelStudio's remaining local request allowance. This is an app safety "
                    "limit, not Google's live quota. See the allowance panel for remaining "
                    "requests and the reset time in IST."
                )
            elif "provider_cooldown" in failure_details:
                state["failure_code"] = "provider_cooldown"
                state["failure_summary"] = (
                    "Generation stopped because ReelStudio's provider cooldown is still active. "
                    "No new inference was sent; the saved session can be resumed after cooldown."
                )
            else:
                state["failure_code"] = stored_error or "generation_failed"
                state["failure_summary"] = (
                    f"The run stopped during {current.replace('_', ' ')}. "
                    "Saved session state is retained; no saved-candidate substitution was made."
                )
        for package in packages:
            package["generation_mode"] = generation_mode
        if "generated" not in state and generation_summary:
            state["generated"] = int(generation_summary.get("generated", 0))
            state["rejected"] = int(generation_summary.get("rejected", 0))
        if "rendered" not in state:
            state["rendered"] = sum(
                event["stage"] == "render_assess" and event["status"] == "complete"
                for event in stage_events
            )
        if "selected" not in state:
            state["selected"] = len(packages)
        if "provider_usage" not in state:
            completed_generations = [
                event
                for event in stage_events
                if event["stage"] == "generation"
                and event["operation_key"] != "generation:summary"
                and event["status"] == "complete"
            ]
            state["provider_usage"] = {
                "requests": len(completed_generations),
                "reported_input_tokens": sum(
                    int(event["payload"].get("reported_input_tokens") or 0)
                    for event in completed_generations
                ),
                "reported_output_tokens": sum(
                    int(event["payload"].get("reported_output_tokens") or 0)
                    for event in completed_generations
                ),
            }
        if session["status"] == "running":
            from datetime import UTC, datetime

            try:
                created = datetime.fromisoformat(str(session["created_at"]))
                state["elapsed_seconds"] = max(0.0, (datetime.now(UTC) - created).total_seconds())
            except (TypeError, ValueError):
                pass
        elif "elapsed_seconds" not in state or not float(state.get("elapsed_seconds") or 0):
            from datetime import datetime

            try:
                created = datetime.fromisoformat(str(session["created_at"]))
                updated = datetime.fromisoformat(str(session["updated_at"]))
                state["elapsed_seconds"] = max(0.0, (updated - created).total_seconds())
            except (TypeError, ValueError):
                pass
        return {
            "session_id": session_id,
            "status": session["status"],
            "mode": session["mode"],
            "generation_mode": generation_mode,
            "created_at": session["created_at"],
            "updated_at": session["updated_at"],
            "stage": current,
            "completed_stages": [stage for stage in _STAGES if stage in completed],
            "state": state,
            "lifecycle": [
                {
                    key: item.get(key)
                    for key in (
                        "candidate_id",
                        "language",
                        "category",
                        "content_status",
                        "render_status",
                        "rendered",
                        "evaluation_selected",
                        "production_eligible",
                        "rejection_reasons",
                        "failure",
                    )
                }
                for item in (
                    self.pipeline.session_status(session_id).get("candidate_lifecycle", [])
                    if include_lifecycle
                    else []
                )
            ],
            "packages": [
                {key: value for key, value in self._package(item).items() if key != "_folder"}
                | {
                    "created_at": session["created_at"],
                    "generation_mode": generation_mode,
                }
                for item in packages
            ],
            "history": [
                {key: event.get(key) for key in ("event_id", "stage", "status", "created_at")}
                for event in self.store.history(session_id)
            ],
        }

    def _package(self, manifest: dict[str, Any]) -> dict[str, Any]:
        folder = self._manifest_folder(manifest)
        if folder is None:
            raise ValueError("Package manifest is outside the permitted pipeline output area.")
        background = manifest.get("background", {})
        music = manifest.get("music_recommendation", {})
        options = music.get("options", []) if isinstance(music, dict) else []
        quality = dict(manifest.get("quality_assessment", {}))
        quality_checks = quality.get("checks", [])
        if isinstance(quality_checks, list):
            from reelstudio.pipeline.engine import _aggregate_check_status

            quality["originality_status"] = _aggregate_check_status(quality_checks, "originality")
        source = str(background.get("source_page") or "")
        license_url = str(background.get("license_url") or "")
        from reelstudio.creativity.captions import CaptionStore
        from reelstudio.media.attribution import resolve_background_credits

        lineage = manifest.get("transformation_lineage", {})
        credits_info = manifest.get("background_credits")
        if (
            not isinstance(credits_info, dict)
            or not credits_info.get("status")
            or credits_info.get("policy_version") != "2026-12-30-official-v2"
        ):
            credits_info = resolve_background_credits(
                background,
                transformation_lineage=lineage if isinstance(lineage, dict) else None,
            )
        captions_info = manifest.get("captions")
        if not isinstance(captions_info, dict) or captions_info.get("status") != "ready":
            saved_caps = CaptionStore(self.root).get(
                str(manifest.get("candidate_id", "")), str(manifest.get("revision_id", ""))
            )
            if isinstance(saved_caps, dict) and saved_caps.get("status") == "ready":
                captions_info = saved_caps
            else:
                from reelstudio.creativity.captions import validate_caption_set
                from reelstudio.creativity.local_captions import local_caption_payload

                captions_info = local_caption_payload(
                    video_text=str(manifest.get("text") or ""),
                    language=str(manifest.get("language") or "English"),
                    category=str(manifest.get("category") or "life"),
                    tone=str(manifest.get("tone") or ""),
                    seed_key=str(manifest.get("revision_id") or manifest.get("candidate_id") or ""),
                    validate_fn=validate_caption_set,
                )
        return {
            "candidate_id": str(manifest.get("candidate_id", "")),
            "revision_id": str(manifest.get("revision_id", "")),
            "session_id": str(manifest.get("session_id", "")),
            "mode": manifest.get("mode"),
            "selection_status": manifest.get("selection_status"),
            "production_eligible": manifest.get("production_eligible") is True,
            "text": str(manifest.get("text", "")),
            "language": manifest.get("language"),
            "category": manifest.get("category"),
            "background": {
                "asset_id": background.get("asset_id"),
                "provider": background.get("provider"),
                "source_url": source,
                "creator": background.get("creator"),
                "license": background.get("license_name"),
                "license_url": license_url,
                "authorization_status": background.get("authorization_status"),
                "evaluation_only": background.get("evaluation_only", True),
                "production_eligible": background.get("production_eligible") is True,
            },
            "visual_treatment": manifest.get("visual_treatment", {}),
            "transformation_lineage": lineage,
            "captions": captions_info,
            "background_credits": credits_info,
            "music": options[:4],
            "music_recommendation": {
                "provider_status": music.get("provider_status", "unknown"),
                "source_limitations": music.get("source_limitations", []),
                "manual_verification_required": music.get("manual_verification_required", True),
            },
            "originality": manifest.get("originality", {}),
            "quality": quality,
            "ranking": manifest.get("ranking", {}),
            "warnings": manifest.get("warnings", []),
            "video_url": f"/api/media/{manifest['candidate_id']}/{manifest['revision_id']}",
            "preview_url": (
                f"/api/media/{manifest['candidate_id']}/{manifest['revision_id']}?kind=preview"
            ),
            "export_url": (
                f"/api/export/production/{manifest['candidate_id']}/{manifest['revision_id']}"
            ),
            "evaluation_export_url": (
                f"/api/export/evaluation/{manifest['candidate_id']}/{manifest['revision_id']}"
            ),
            "_folder": str(folder),
        }

    def _manifest_folder(self, manifest: dict[str, Any]) -> Path | None:
        session_id = str(manifest.get("session_id", ""))
        if not _IDENTIFIER.fullmatch(session_id):
            return None
        event = self.store.event(session_id, "package")
        if event is None:
            return None
        for value in event.get("payload", {}).get("packages", []):
            folder = Path(str(value)).resolve()
            try:
                folder.relative_to(
                    (self.root / "references" / "reports" / "pipeline" / "phase19-review").resolve()
                )
            except ValueError:
                continue
            path = folder / "manifest.json"
            try:
                if json.loads(path.read_text(encoding="utf-8")).get("revision_id") == manifest.get(
                    "revision_id"
                ):
                    return folder
            except (OSError, json.JSONDecodeError):
                continue
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT folder FROM web_revisions WHERE candidate_id=? AND revision_id=?",
                (str(manifest.get("candidate_id", "")), str(manifest.get("revision_id", ""))),
            ).fetchone()
        if row:
            folder = Path(row[0]).resolve()
            try:
                folder.relative_to(
                    (self.root / "references" / "reports" / "pipeline" / "phase19-review").resolve()
                )
                if json.loads((folder / "manifest.json").read_text(encoding="utf-8")).get(
                    "revision_id"
                ) == manifest.get("revision_id"):
                    return folder
            except (ValueError, OSError, json.JSONDecodeError):
                pass
        return None

    def find_package(
        self, candidate_id: str, revision_id: str
    ) -> tuple[dict[str, Any], Path] | None:
        if not _IDENTIFIER.fullmatch(candidate_id) or not re.fullmatch(
            r"[A-Za-z0-9:_-]{1,160}", revision_id
        ):
            return None
        with sqlite3.connect(self.db_path) as db:
            row = db.execute(
                "SELECT folder FROM web_revisions WHERE candidate_id=? AND revision_id=?",
                (candidate_id, revision_id),
            ).fetchone()
        if row:
            try:
                manifest = json.loads((Path(row[0]) / "manifest.json").read_text(encoding="utf-8"))
                folder = self._manifest_folder(manifest)
                if folder is not None:
                    return manifest, folder
            except (OSError, json.JSONDecodeError):
                pass
        for session in self.store.recent_sessions(100):
            for manifest in self.pipeline.selected_packages(str(session["session_id"])):
                if (
                    manifest.get("candidate_id") == candidate_id
                    and manifest.get("revision_id") == revision_id
                ):
                    folder = self._manifest_folder(manifest)
                    if folder:
                        return manifest, folder
        return None

    def preferences(self) -> dict[str, Any]:
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                "SELECT preference_key,preference_json FROM web_preferences"
            ).fetchall()
        result = {key: json.loads(value) for key, value in rows}
        return result.get("defaults", {"quantity": 2, "mode": "automatic"})

    def save_preferences(self, value: dict[str, Any]) -> dict[str, Any]:
        allowed = {
            "quantity",
            "mode",
            "language",
            "category",
            "format",
            "tone",
            "background_mode",
            "personalization_enabled",
        }
        if set(value) - allowed:
            raise ValueError("Unsupported preference field.")
        quantity = value.get("quantity", 2)
        if isinstance(quantity, bool) or quantity not in (1, 2):
            raise ValueError("Reel quantity must be one or two.")
        if value.get("mode", "automatic") not in {"automatic", "custom"}:
            raise ValueError("Generation mode is unsupported.")
        from reelstudio.pipeline.engine import _validate_run_preferences

        run_preferences = _validate_run_preferences(
            {
                key: val
                for key, val in value.items()
                if key not in {"quantity", "mode", "personalization_enabled"}
            }
        )
        for key, choices in _PREFERENCE_VALUES.items():
            if key in run_preferences and run_preferences[key] not in choices:
                raise ValueError(f"Unsupported {key} preference.")
        personalization_enabled = value.get("personalization_enabled", self.feedback.enabled())
        if not isinstance(personalization_enabled, bool):
            raise ValueError("Personalization setting must be boolean.")
        saved = {"quantity": quantity, "mode": value.get("mode", "automatic"), **run_preferences}
        if "personalization_enabled" in value:
            saved["personalization_enabled"] = personalization_enabled
            self.feedback.set_enabled(personalization_enabled)
        with sqlite3.connect(self.db_path) as db:
            db.execute(
                "INSERT OR REPLACE INTO web_preferences VALUES('defaults',?)", (json.dumps(saved),)
            )
        return saved

    def review(
        self, candidate_id: str, revision_id: str, decision: str, reason: str = ""
    ) -> dict[str, Any]:
        if decision not in {"approved", "rejected"} or len(reason) > 500:
            raise ValueError("Review decision or reason is invalid.")
        found = self.find_package(candidate_id, revision_id)
        if found is None:
            raise ValueError("Candidate revision was not found in a saved package.")
        manifest, _ = found
        from datetime import UTC, datetime

        with sqlite3.connect(self.db_path) as db:
            existing_row = db.execute(
                "SELECT decision FROM web_reviews "
                "WHERE candidate_id=? AND revision_id=? ORDER BY rowid DESC LIMIT 1",
                (candidate_id, revision_id),
            ).fetchone()
            if existing_row is not None:
                prior_decision = str(existing_row[0])
                if prior_decision != decision:
                    raise RuntimeError(
                        f"This Reel is already {prior_decision} and cannot be changed to "
                        f"{decision}."
                    )
                return {
                    "candidate_id": candidate_id,
                    "revision_id": revision_id,
                    "decision": prior_decision,
                    "duplicate": True,
                }
            db.execute(
                "INSERT INTO web_reviews(candidate_id,revision_id,decision,reason,created_at) "
                "VALUES(?,?,?,?,?)",
                (
                    candidate_id,
                    revision_id,
                    decision,
                    reason.strip(),
                    datetime.now(UTC).isoformat(),
                ),
            )
        self.store.record(
            str(manifest["session_id"]),
            "owner_review",
            f"owner_review:{candidate_id}:{uuid.uuid4().hex[:12]}",
            decision,
            {"candidate_id": candidate_id, "revision_id": revision_id, "reason": reason.strip()},
        )
        self.feedback.record(
            candidate_id=candidate_id,
            revision_id=revision_id,
            session_id=str(manifest.get("session_id", "")),
            traits=traits_from_package(manifest),
            decision=decision,
            reason_codes=(reason,)
            if reason
            in {
                "generic_content",
                "unnatural_writing",
                "repeated_concept",
                "unsuitable_background",
                "poor_visual_treatment",
                "typography_problem",
                "unsuitable_song",
                "other",
            }
            else (),
            notes=""
            if reason
            in {
                "generic_content",
                "unnatural_writing",
                "repeated_concept",
                "unsuitable_background",
                "poor_visual_treatment",
                "typography_problem",
                "unsuitable_song",
                "other",
            }
            else reason,
        )
        from reelstudio.originality import CreativeMemory

        memory = CreativeMemory(self.root)
        if memory.get(candidate_id) is not None:
            memory.record_state(
                candidate_id,
                "selected" if decision == "approved" else "rejected",
                f"Owner review: {decision}.",
            )
        storage_result: dict[str, Any] = {}
        try:
            from reelstudio.media.background_settings import load_background_settings
            from reelstudio.media.storage_policy import (
                delete_reel_media,
                enforce_approved_storage_cap,
            )

            if decision == "rejected":
                storage_result = delete_reel_media(
                    self.root,
                    candidate_id=candidate_id,
                    revision_id=revision_id,
                    session_id=str(manifest.get("session_id") or "") or None,
                    reason="rejected_by_owner",
                )
            else:
                all_reviews: dict[str, dict[str, Any]] = {}
                with sqlite3.connect(self.db_path) as db:
                    db.row_factory = sqlite3.Row
                    for row in db.execute(
                        "SELECT candidate_id, revision_id, decision, created_at "
                        "FROM web_reviews ORDER BY rowid ASC"
                    ).fetchall():
                        all_reviews[str(row["candidate_id"])] = dict(row)
                cap_mb = load_background_settings(self.root).approved_reels_max_mb
                storage_result = enforce_approved_storage_cap(
                    self.root, max_mb=cap_mb, reviews_by_candidate=all_reviews
                )
            # Keep raw source background intact on approve so Regenerate -> Change transformation
            # can re-render cleanly from the untouched original source while the reel stays active.
            # Delete raw source immediately only when the owner rejects the reel.
            if (
                decision == "rejected"
                and load_background_settings(self.root).auto_cleanup_consumed_raw
            ):
                from reelstudio.media.storage_policy import cleanup_consumed_raw_background

                bg_info = manifest.get("background") or {}
                aid = str(bg_info.get("asset_id") or "")
                fpath = str(bg_info.get("source_path") or "") or None
                if aid and fpath:
                    cleanup_consumed_raw_background(self.root, asset_id=aid, file_path=fpath)
        except Exception:
            pass
        return {
            "candidate_id": candidate_id,
            "revision_id": revision_id,
            "decision": decision,
            "storage": storage_result,
        }

    def record_feedback(self, value: dict[str, Any]) -> dict[str, Any]:
        candidate_id = str(value.get("candidate_id", ""))
        revision_id = str(value.get("revision_id", ""))
        found = self.find_package(candidate_id, revision_id)
        if found is None:
            raise ValueError("Feedback must match an exact saved candidate revision.")
        manifest, _ = found
        recent = self.store.recent_sessions(1)
        if recent and str(manifest.get("session_id", "")) != str(recent[0]["session_id"]):
            raise RuntimeError(
                "Feedback is closed for previous reels. "
                "You can only submit feedback for the latest generated session."
            )
        result = self.feedback.record(
            candidate_id=candidate_id,
            revision_id=revision_id,
            session_id=str(manifest.get("session_id", "")),
            traits=traits_from_package(manifest),
            ratings=value.get("ratings", {}),
            decision=value.get("decision"),
            favorite=value.get("favorite", False),
            reason_codes=value.get("reason_codes", []),
            notes=value.get("notes", ""),
            created_at=value.get("created_at"),
        )
        return {**result, "personalization": self.feedback.summary()}

    def import_feedback(self, value: dict[str, Any]) -> dict[str, Any]:
        return self.feedback.import_gallery(value.get("ratings"), self.find_package)

    def reset_feedback_learning(self) -> dict[str, int]:
        return {"preserved_feedback_events": self.feedback.reset_learning()}

    def withdraw_feedback(self, value: dict[str, Any]) -> dict[str, int]:
        candidate_id = str(value.get("candidate_id", ""))
        revision_id = str(value.get("revision_id", ""))
        if self.find_package(candidate_id, revision_id) is None:
            raise ValueError("Feedback withdrawal must match an exact saved revision.")
        return {
            "withdrawn_from_learning": self.feedback.withdraw_revision(candidate_id, revision_id)
        }

    def request_component_regeneration(self, value: dict[str, Any]) -> dict[str, str]:
        candidate_id = str(value.get("candidate_id", ""))
        revision_id = str(value.get("revision_id", ""))
        if self.find_package(candidate_id, revision_id) is None:
            raise ValueError("Regeneration request must match an exact saved revision.")
        return self.feedback.record_component_request(
            candidate_id=candidate_id,
            revision_id=revision_id,
            component=str(value.get("component", "")),
            reason=str(value.get("reason", "")),
        )

    def review_background(
        self, candidate_id: str, revision_id: str, status: str, rights_confirmed: bool
    ) -> dict[str, Any]:
        if status not in {"accepted", "rejected"} or not isinstance(rights_confirmed, bool):
            raise ValueError("Background review request is invalid.")
        found = self.find_package(candidate_id, revision_id)
        if found is None:
            raise ValueError("Saved package was not found.")
        manifest, _ = found
        background = manifest.get("background", {})
        if not background.get("asset_id"):
            raise ValueError("This package has no registered background asset to review.")
        if status == "accepted":
            if not rights_confirmed:
                raise ValueError(
                    "Review license terms and third-party rights before accepting this background."
                )
            license_name = str(background.get("license_name") or "")
            if (
                not background.get("source_page")
                or not background.get("license_url")
                or not license_name
                or "verify current" in license_name.casefold()
            ):
                raise ValueError(
                    "Recorded source/license evidence is incomplete or requires "
                    "verification; acceptance is blocked."
                )
        from reelstudio.media.background_library import BackgroundLibrary

        candidate = BackgroundLibrary(self.root).mark_review(str(background["asset_id"]), status)
        result = {
            "asset_id": candidate.asset_id,
            "review_status": candidate.review_status,
            "production_eligible_in_library": candidate.production_eligible,
            "package_remains_evaluation_only": manifest.get("mode") != "production"
            or manifest.get("selection_status") != "production_selected",
        }
        self.store.record(
            str(manifest["session_id"]),
            "background_review",
            f"background_review:{candidate.asset_id}:{uuid.uuid4().hex[:12]}",
            "complete",
            {**result, "candidate_id": candidate_id, "revision_id": revision_id},
        )
        return result

    def _review_map(self, candidate_ids: list[str]) -> dict[str, Any]:
        if not candidate_ids:
            return {}
        query = ",".join("?" for _ in set(candidate_ids))
        with sqlite3.connect(self.db_path) as db:
            rows = db.execute(
                "SELECT candidate_id,revision_id,decision,reason,created_at "
                f"FROM web_reviews WHERE candidate_id IN ({query}) ORDER BY event_id",
                tuple(set(candidate_ids)),
            ).fetchall()
        return {
            row[0]: {
                "revision_id": row[1],
                "decision": row[2],
                "reason": row[3],
                "created_at": row[4],
            }
            for row in rows
        }

    def retry_captions(self, candidate_id: str, revision_id: str) -> dict[str, Any]:
        """Generate fresh, trend-informed local captions for one Reel with zero provider calls."""
        from reelstudio.creativity.captions import CaptionStore, generate_captions_batch

        found = self.find_package(candidate_id, revision_id)
        if not found:
            raise ValueError("Reel revision was not found.")
        manifest, folder = found
        cap_store = CaptionStore(self.root)
        # Idempotent: return existing valid captions without burning provider requests!
        existing = cap_store.get(candidate_id, revision_id)
        if existing and existing.get("status") == "ready":
            return {"captions": existing, "reused": True}
        manifest_caps = manifest.get("captions")
        if isinstance(manifest_caps, dict) and manifest_caps.get("status") == "ready":
            return {"captions": manifest_caps, "reused": True}
        generated, meta = generate_captions_batch(
            None,
            [
                {
                    "id": revision_id,
                    "language": str(manifest.get("language") or "English"),
                    "category": str(manifest.get("category") or "life"),
                    "tone": str(manifest.get("tone") or "reflective"),
                    "text": str(manifest.get("text") or ""),
                }
            ],
            offline=False,
            recent_captions=cap_store.recent_captions(limit=30),
            use_provider=False,
        )
        payload = generated[revision_id]
        cap_store.save(
            candidate_id,
            revision_id,
            str(manifest.get("text") or ""),
            str(manifest.get("language") or "English"),
            payload,
        )
        manifest["captions"] = payload
        (folder / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {"captions": payload, "reused": False, "meta": meta}

    def regenerate_music(self, candidate_id: str, revision_id: str) -> dict[str, Any]:
        import shutil
        from dataclasses import asdict

        from reelstudio.quality import AssessmentInput, QualityEngine
        from reelstudio.ranking.corrections import apply_revision, recommend_music_alternative
        from reelstudio.ranking.models import CandidateRecord, CorrectiveAction

        with self.lock:
            if self.active_session:
                raise RuntimeError("A pipeline operation is already active.")
            if any(
                session["status"] == "running" and _recently_active(session.get("updated_at"))
                for session in self.store.recent_sessions(20)
            ):
                raise RuntimeError(
                    "A recent pipeline session is still active. Refresh and resume it safely."
                )
            found = self.find_package(candidate_id, revision_id)
            if found is None:
                raise ValueError("Saved candidate revision was not found.")
            manifest, folder = found
            stored_candidate = self.pipeline.content.get_candidate(candidate_id) or {}
            action = CorrectiveAction(
                action_id=str(uuid.uuid4()),
                session_id=str(manifest["session_id"]),
                candidate_id=candidate_id,
                source_revision_id=revision_id,
                issue_id="owner_requested.music_recommendation",
                component="music",
                severity="review_required",
                evidence={"source": "owner action"},
                correction_type="replace_music_recommendation",
                changed_components=("music_recommendation",),
                preserved_components=("content", "background", "typography", "render"),
                music_recommendation_required=True,
                expected_improvement="Provide a fresh local catalog recommendation.",
            )
            candidate = CandidateRecord(
                candidate_id=candidate_id,
                revision_id=revision_id,
                text=str(manifest["text"]),
                language=str(manifest.get("language", "English")),
                script=str(manifest.get("script", "Latin")),
                category=str(
                    manifest.get("category") or stored_candidate.get("primary_category") or ""
                ),
                tone=str(
                    manifest.get("tone")
                    or manifest.get("emotional_tone")
                    or stored_candidate.get("emotional_tone")
                    or manifest.get("category", "reflective")
                ),
                writing_format=str(
                    manifest.get("writing_format")
                    or stored_candidate.get("format")
                    or manifest.get("typography", {}).get("writing_format", "one_liner")
                ),
                quality_assessment=manifest.get("quality_assessment", {}),
                originality=manifest.get("originality", {}),
                background=manifest.get("background", {}),
                typography=manifest.get("typography", {}),
                music_recommendation=manifest.get("music_recommendation", {}),
                render={"path": str(folder / "reel.mp4")},
                source_authorized=manifest.get("production_eligible") is True,
            )
            from reelstudio.pipeline.regenerate import regenerate_music_live

            try:
                recommendation = regenerate_music_live(self.root, manifest)
            except Exception:
                recommendation = recommend_music_alternative(self.root, candidate)
            revised = apply_revision(candidate, action, music_recommendation=recommendation)
            music_assessment = (
                QualityEngine()
                .assess_pre_render(
                    AssessmentInput(
                        candidate_id=candidate_id,
                        text=revised.text,
                        language=revised.language,
                        category=revised.category,
                        tone=revised.tone,
                        music_recommendation=recommendation,
                    )
                )
                .to_dict()
            )
            quality = dict(manifest.get("quality_assessment", {}))
            old_checks = [
                item for item in quality.get("checks", []) if item.get("dimension") != "music"
            ]
            quality.update(
                {
                    "checks": [*old_checks, *music_assessment.get("checks", [])],
                    "music_revision_id": revised.revision_id,
                }
            )
            revision_hash = revised.revision_id.rsplit("-", 1)[-1]
            destination = folder.parent / revision_hash
            destination.mkdir(parents=True, exist_ok=False)
            shutil.copy2(folder / "reel.mp4", destination / "reel.mp4")
            shutil.copy2(folder / "preview.jpg", destination / "preview.jpg")
            child = {
                **manifest,
                "revision_id": revised.revision_id,
                "parent_revision_id": revision_id,
                "music_recommendation": recommendation,
                "quality_assessment": quality,
                "artifacts": {
                    **manifest.get("artifacts", {}),
                    "sha256": manifest.get("artifacts", {}).get("sha256"),
                },
                "revision_action": asdict(action),
                "render_reused": True,
            }
            (destination / "manifest.json").write_text(
                json.dumps(child, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            from datetime import UTC, datetime

            with sqlite3.connect(self.db_path) as db:
                db.execute(
                    "INSERT INTO web_revisions VALUES(?,?,?,?,?)",
                    (
                        candidate_id,
                        revised.revision_id,
                        str(destination),
                        revision_id,
                        datetime.now(UTC).isoformat(),
                    ),
                )
            self.store.record(
                str(manifest["session_id"]),
                "owner_correction",
                f"correction:{revised.revision_id}",
                "complete",
                {
                    "candidate_id": candidate_id,
                    "parent_revision_id": revision_id,
                    "revision_id": revised.revision_id,
                    "component": "music_recommendation",
                    "render_reused": True,
                    "provider_requests": 0,
                },
            )
            return {
                "candidate_id": candidate_id,
                "revision_id": revised.revision_id,
                "parent_revision_id": revision_id,
                "render_reused": True,
                "music": recommendation,
            }

    def regenerate_component(
        self,
        component: str,
        candidate_id: str,
        revision_id: str,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Run a real component regeneration and persist the new revision cleanly."""
        from reelstudio.pipeline.regenerate import (
            regenerate_background,
            regenerate_content,
            regenerate_transformation,
            regenerate_typography,
        )

        if component not in {"background", "transformation", "typography", "content"}:
            raise ValueError(f"Unsupported regeneration component: {component}")
        with self.lock:
            if self.active_session:
                raise RuntimeError("A pipeline operation is already active.")
            found = self.find_package(candidate_id, revision_id)
            if found is None:
                raise ValueError("Saved candidate revision was not found.")
            manifest, folder = found
            if component == "background":
                child, destination, new_rev = regenerate_background(self.root, manifest, folder)
            elif component == "transformation":
                child, destination, new_rev = regenerate_transformation(self.root, manifest, folder)
            elif component == "typography":
                child, destination, new_rev = regenerate_typography(
                    self.root, manifest, folder, overrides=options
                )
            else:
                child, destination, new_rev = regenerate_content(self.root, manifest, folder)

            from datetime import UTC, datetime

            with sqlite3.connect(self.db_path) as db:
                db.execute(
                    "INSERT INTO web_revisions VALUES(?,?,?,?,?)",
                    (
                        candidate_id,
                        new_rev,
                        str(destination),
                        revision_id,
                        datetime.now(UTC).isoformat(),
                    ),
                )
            self.store.record(
                str(manifest["session_id"]),
                "owner_correction",
                f"correction:{new_rev}",
                "complete",
                {
                    "candidate_id": candidate_id,
                    "parent_revision_id": revision_id,
                    "revision_id": new_rev,
                    "component": component,
                    "render_reused": False,
                    "provider_requests": 1 if component == "content" else 0,
                },
            )
            return {
                "candidate_id": candidate_id,
                "revision_id": new_rev,
                "parent_revision_id": revision_id,
                "component": component,
                "render_reused": False,
                "manifest": child,
            }

    def start_run(self, request_id: str, value: dict[str, Any]) -> dict[str, Any]:
        if not _IDENTIFIER.fullmatch(request_id):
            raise ValueError("Request id is invalid.")
        with self.lock:
            with sqlite3.connect(self.db_path) as db:
                row = db.execute(
                    "SELECT session_id FROM web_requests WHERE request_id=?", (request_id,)
                ).fetchone()
            if row:
                return {"session_id": row[0], "duplicate": True}
            if self.active_session:
                raise RuntimeError("A pipeline operation is already active.")
            quantity = value.get("quantity", 2)
            if isinstance(quantity, bool) or quantity not in (1, 2):
                raise ValueError("Reel quantity must be one or two.")
            preferences = value.get("preferences", {})
            if not isinstance(preferences, dict) or len(preferences) > 5:
                raise ValueError("Run preferences are invalid.")
            from reelstudio.pipeline.engine import _validate_run_preferences

            preferences = _validate_run_preferences(preferences)
            for key, choices in _PREFERENCE_VALUES.items():
                if key in preferences and preferences[key] not in choices:
                    raise ValueError(f"Unsupported {key} run preference.")
            if "live" in value and "offline_evaluation" in value:
                raise ValueError("Choose either live generation or offline evaluation, not both.")
            offline_evaluation = value.get("offline_evaluation", False)
            if not isinstance(offline_evaluation, bool):
                raise ValueError("Offline evaluation must be a boolean.")
            live = value.get("live", not offline_evaluation)
            if not isinstance(live, bool):
                raise ValueError("Live generation must be a boolean.")
            self._require_provider_ready(live)
            if any(
                session["status"] == "running" and _recently_active(session.get("updated_at"))
                for session in self.store.recent_sessions(20)
            ):
                raise RuntimeError(
                    "A recent pipeline session is still active. Refresh before starting another."
                )
            # Strict approval gate: every Reel in the latest session must be explicitly
            # approved or rejected before generating a new batch.
            from reelstudio.media.storage_policy import pending_unreviewed_reels

            recent_list = self.store.recent_sessions(1)
            if recent_list:
                latest_view = self.session_view(
                    recent_list[0]["session_id"], include_lifecycle=False
                )
                if latest_view and latest_view.get("packages"):
                    lpkgs = latest_view["packages"]
                    rmap = self._review_map([str(p["candidate_id"]) for p in lpkgs])
                    for p in lpkgs:
                        p["review"] = rmap.get(str(p["candidate_id"]))
                    unreviewed = pending_unreviewed_reels(lpkgs)
                    if unreviewed:
                        n = len(unreviewed)
                        raise RuntimeError(
                            f"Please approve or reject all {n} pending "
                            f"Reel{'s' if n != 1 else ''} in Today's reels before generating again."
                        )
            base = self.pipeline.config
            config = replace(base, final_count=quantity)
            engine = PipelineEngine(self.root, config)
            session_id = str(uuid.uuid4())
            engine.store.create(session_id, "evaluation", config.to_dict())
            engine.store.record(
                session_id,
                "preflight",
                "preflight",
                "complete",
                {"plan": engine.plan(mode="evaluation", live=live).to_dict(), "web_request": True},
            )
            self.active_session = session_id
            from datetime import UTC, datetime

            with sqlite3.connect(self.db_path) as db:
                db.execute(
                    "INSERT INTO web_requests VALUES(?,?,?)",
                    (request_id, session_id, datetime.now(UTC).isoformat()),
                )
            threading.Thread(
                target=self._run_worker,
                args=(engine, session_id, preferences, live),
                name="reelstudio-pipeline",
                daemon=True,
            ).start()
            return {
                "session_id": session_id,
                "duplicate": False,
                "generation_mode": "fresh_generation" if live else "saved_candidate_evaluation",
            }

    def _run_worker(
        self, engine: PipelineEngine, session_id: str, preferences: dict[str, str], live: bool
    ) -> None:
        try:
            self._run_with_provider_recovery(
                engine,
                session_id,
                mode="evaluation",
                live=live,
                saved_only=not live,
                preferences=preferences,
            )
        finally:
            with self.lock:
                if self.active_session == session_id:
                    self.active_session = None

    def _run_with_provider_recovery(
        self,
        engine: PipelineEngine,
        session_id: str,
        *,
        mode: str,
        live: bool,
        saved_only: bool,
        preferences: dict[str, str] | None = None,
    ) -> None:
        retry_count = 0
        if live:
            cooldown = self._provider_budget().get("cooldown_seconds_remaining", 0)
            if isinstance(cooldown, (int, float)) and cooldown > 0:
                wait_seconds = max(1, int(float(cooldown) + 0.999))
                current = engine.store.session(session_id)
                state = current.get("state", {}) if current else {}
                engine.store.record(
                    session_id,
                    "generation",
                    "provider-auto-retry:initial-cooldown",
                    "waiting",
                    {"reason": "provider_cooldown", "wait_seconds": wait_seconds},
                )
                engine.store.finish(
                    session_id,
                    "running",
                    {
                        **state,
                        "provider_retry_pending": True,
                        "provider_retry_attempt": 0,
                        "provider_retry_limit": _AUTOMATIC_503_RESUME_LIMIT,
                    },
                )
                time.sleep(wait_seconds + 1)
                current = engine.store.session(session_id)
                if current:
                    engine.store.finish(
                        session_id,
                        "running",
                        {
                            **current.get("state", {}),
                            "provider_retry_pending": False,
                            "provider_retry_attempt": 0,
                            "provider_retry_limit": _AUTOMATIC_503_RESUME_LIMIT,
                        },
                    )
        while True:
            try:
                engine.run(
                    mode=mode,
                    live=live,
                    saved_only=saved_only,
                    resume_session_id=session_id,
                    preferences=preferences,
                )
                return
            except Exception as exc:
                current = engine.store.session(session_id)
                if current is None:
                    return
                state = current.get("state", {})
                provider_error = state.get("last_error")
                if provider_error != "provider_http_503":
                    for event in reversed(engine.store.events(session_id)):
                        payload = event.get("payload", {})
                        if event.get("status") == "failed" and isinstance(payload, dict):
                            provider_error = payload.get("error", provider_error)
                            break
                if (
                    not live
                    or provider_error != "provider_http_503"
                    or retry_count >= _AUTOMATIC_503_RESUME_LIMIT
                ):
                    if current["status"] == "running":
                        engine.store.finish(
                            session_id,
                            "failed",
                            {**state, "safe_error": type(exc).__name__},
                        )
                    return
                retry_count += 1
                cooldown = self._provider_budget().get("cooldown_seconds_remaining", 0)
                wait_seconds = max(1, int(float(cooldown or 0) + 0.999))
                retry_state = {
                    **state,
                    "provider_retry_pending": True,
                    "provider_retry_attempt": retry_count,
                    "provider_retry_limit": _AUTOMATIC_503_RESUME_LIMIT,
                }
                engine.store.record(
                    session_id,
                    "generation",
                    f"provider-auto-retry:{retry_count}",
                    "waiting",
                    {"reason": "provider_http_503", "wait_seconds": wait_seconds},
                )
                engine.store.finish(session_id, "running", retry_state)
                time.sleep(wait_seconds + 1)
                state = engine.store.session(session_id)
                if state:
                    engine.store.finish(
                        session_id,
                        "running",
                        {
                            **state.get("state", {}),
                            "provider_retry_pending": False,
                            "provider_retry_attempt": retry_count,
                            "provider_retry_limit": _AUTOMATIC_503_RESUME_LIMIT,
                        },
                    )

    def resume(self, session_id: str, live: bool) -> dict[str, Any]:
        with self.lock:
            session = self.store.session(session_id)
            if session is None or session["status"] == "completed":
                raise ValueError("Only a saved incomplete session can be resumed.")
            if self.active_session:
                raise RuntimeError("A pipeline operation is already active.")
            if session["status"] == "running":
                session = {**session, "status": "interrupted"}
            self.active_session = session_id
            engine = PipelineEngine(self.root)
            threading.Thread(
                target=self._resume_worker,
                args=(engine, session_id, live),
                daemon=True,
                name="reelstudio-resume",
            ).start()
            return {"session_id": session_id, "resuming": True}

    def _require_provider_ready(self, live: bool) -> None:
        if not live:
            return
        cooldown = self._provider_budget().get("cooldown_seconds_remaining", 0)
        if isinstance(cooldown, (int, float)) and not isinstance(cooldown, bool) and cooldown > 0:
            raise RuntimeError(
                "Gemini is temporarily unavailable. Wait about "
                f"{int(cooldown + 0.999)} seconds for the cooldown; no new inference was sent."
            )

    def _resume_worker(self, engine: PipelineEngine, session_id: str, live: bool) -> None:
        try:
            self._run_with_provider_recovery(
                engine,
                session_id,
                mode="evaluation",
                live=live,
                saved_only=not live,
            )
        finally:
            with self.lock:
                if self.active_session == session_id:
                    self.active_session = None


def _safe_state(state: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "generated",
        "rejected",
        "shortlisted",
        "rendered",
        "selected",
        "provider_requests",
        "provider_usage",
        "elapsed_seconds",
        "active_stage_seconds",
        "warnings",
        "safe_error",
        "failure_summary",
        "provider_retry_pending",
        "provider_retry_attempt",
        "provider_retry_limit",
    }
    return {key: state[key] for key in allowed if key in state}


def _recently_active(updated_at: Any) -> bool:
    from datetime import UTC, datetime, timedelta

    try:
        updated = datetime.fromisoformat(str(updated_at))
        return datetime.now(UTC) - updated < timedelta(minutes=10)
    except (TypeError, ValueError):
        return False


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def serve(root: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    if host != "127.0.0.1":
        raise ValueError("The local UI must bind to 127.0.0.1.")
    import webbrowser
    from functools import partial

    static = root / "web" / "dist"
    app = WebApplication(root, static)
    handler = partial(_Handler, app=app)
    server = _Server((host, port), handler)
    url = f"http://{host}:{port}/"
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    print(f"ReelStudio local UI: {url}", flush=True)
    server.serve_forever()


class _Handler(BaseHTTPRequestHandler):
    server_version = "ReelStudioLocal/1"
    sys_version = ""

    def __init__(self, *args: Any, app: WebApplication, **kwargs: Any) -> None:
        self.app = app
        super().__init__(*args, **kwargs)

    def log_message(self, fmt: str, *args: Any) -> None:
        # Do not log URLs or arbitrary request payloads.
        print(f"ReelStudio HTTP {args[1] if len(args) > 1 else ''}", flush=True)

    def _json(self, status: int, value: Any) -> None:
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; media-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 65536 or length < 0:
            raise ValueError("Request body exceeds the local API limit.")
        value = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(value, dict):
            raise ValueError("Request body must be a JSON object.")
        return value

    def _state_change_allowed(self) -> bool:
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        expected = f"http://127.0.0.1:{self.server.server_address[1]}"
        return origin == expected

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlsplit(self.path)
        path = unquote(parsed.path)
        try:
            if path == "/api/state":
                values = parse_qs(parsed.query)
                try:
                    limit = int(values.get("limit", ["20"])[0])
                    if not 1 <= limit <= 100:
                        raise ValueError
                except ValueError:
                    self._json(400, {"error": "Session limit must be between one and 100."})
                    return
                self._json(200, self.app.state(history_limit=limit))
                return
            if path == "/api/budget":
                self._json(200, self.app.provider_budget())
                return
            if path == "/api/schedule":
                self._json(200, self.app.schedule.status())
                return
            if path.startswith("/api/sessions/"):
                session_id = path.removeprefix("/api/sessions/")
                session = (
                    self.app.session_view(session_id) if _IDENTIFIER.fullmatch(session_id) else None
                )
                self._json(200 if session else 404, session or {"error": "Session not found."})
                return
            if path.startswith("/api/media/") or path.startswith("/api/export/"):
                self._serve_media(path, parse_qs(parsed.query))
                return
            self._serve_static(path)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        except (OSError, ValueError, json.JSONDecodeError):
            self._json(
                500 if path.startswith("/api/") else 404,
                {"error": "Local request could not be completed."},
            )

    def do_POST(self) -> None:  # noqa: N802
        if not self._state_change_allowed():
            self._json(403, {"error": "Request origin is not allowed."})
            return
        try:
            value = self._body()
            path = unquote(urlsplit(self.path).path)
            if path == "/api/runs":
                result = self.app.start_run(str(value.get("request_id", "")), value)
                self._json(202, result)
            elif path == "/api/preferences":
                self._json(200, {"preferences": self.app.save_preferences(value)})
            elif path == "/api/reviews":
                result = self.app.review(
                    str(value.get("candidate_id", "")),
                    str(value.get("revision_id", "")),
                    str(value.get("decision", "")),
                    str(value.get("reason", "")),
                )
                self._json(201, result)
            elif path == "/api/downloads":
                self._json(200, self.app.mark_downloaded(value))
            elif path == "/api/feedback":
                result = self.app.record_feedback(value)
                self._json(201, result)
            elif path == "/api/feedback/import":
                result = self.app.import_feedback(value)
                self._json(200, result)
            elif path == "/api/feedback/reset":
                result = self.app.reset_feedback_learning()
                self._json(200, result)
            elif path == "/api/feedback/withdraw":
                result = self.app.withdraw_feedback(value)
                self._json(200, result)
            elif path == "/api/feedback/regeneration-request":
                result = self.app.request_component_regeneration(value)
                self._json(201, result)
            elif path == "/api/background-review":
                result = self.app.review_background(
                    str(value.get("candidate_id", "")),
                    str(value.get("revision_id", "")),
                    str(value.get("status", "")),
                    value.get("rights_confirmed", False),
                )
                self._json(200, result)
            elif path == "/api/schedule":
                self._json(
                    200,
                    self.app.schedule.configure(
                        value, activation_confirmed=value.get("activation_confirmed") is True
                    ),
                )
            elif path == "/api/schedule/run-now":
                result = self.app.start_schedule_now(str(value.get("request_id", "")))
                self._json(202, result)
            elif path == "/api/schedule/recover":
                execution_id = value.get("execution_id")
                self._json(
                    202,
                    self.app.start_schedule_recovery(str(execution_id) if execution_id else None),
                )
            elif path.startswith("/api/sessions/") and path.endswith("/resume"):
                session_id = path.removeprefix("/api/sessions/").removesuffix("/resume").strip("/")
                live = value.get("live", True)
                if not isinstance(live, bool):
                    raise ValueError("The live setting must be a boolean.")
                result = self.app.resume(session_id, live)
                self._json(202, result)
            elif path.startswith("/api/captions/retry/"):
                parts = path.strip("/").split("/")
                if len(parts) != 5:
                    raise ValueError("Candidate revision is invalid.")
                self._json(200, self.app.retry_captions(parts[3], parts[4]))
            elif path.startswith("/api/regenerate/music/"):
                parts = path.strip("/").split("/")
                if len(parts) != 5:
                    raise ValueError("Candidate revision is invalid.")
                self._json(201, self.app.regenerate_music(parts[3], parts[4]))
            elif path.startswith("/api/regenerate/"):
                parts = path.strip("/").split("/")
                if len(parts) != 5 or parts[2] not in {
                    "background",
                    "transformation",
                    "typography",
                    "content",
                }:
                    raise ValueError("Unsupported regeneration route.")
                self._json(
                    201,
                    self.app.regenerate_component(parts[2], parts[3], parts[4], value),
                )
            elif path.startswith("/api/published/"):
                self._json(
                    409,
                    {"error": "Publication confirmation is not implemented in this pipeline."},
                )
            else:
                self._json(404, {"error": "Route not found."})
        except RuntimeError as exc:
            self._json(409, {"error": str(exc)})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc)[:200]})
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return
        except Exception:
            self._json(
                500, {"error": "Local operation failed; session data was retained where available."}
            )

    def _serve_media(self, path: str, query: dict[str, list[str]]) -> None:
        parts = path.strip("/").split("/")
        if parts[1] in {"media", "export"} and len(parts) >= 4:
            kind = parts[1]
            if kind == "media":
                candidate_id, revision_id = parts[2], parts[3]
                media_kind = query.get("kind", ["video"])[0]
                export_mode = "preview" if media_kind == "preview" else "video"
            else:
                export_mode, candidate_id, revision_id = (
                    parts[2],
                    parts[3],
                    parts[4] if len(parts) > 4 else "",
                )
            package = self.app.find_package(candidate_id, revision_id)
            if package is None:
                self._json(404, {"error": "Saved package was not found."})
                return
            manifest, folder = package
            if kind == "export" and export_mode == "production":
                if (
                    manifest.get("mode") != "production"
                    or manifest.get("production_eligible") is not True
                    or manifest.get("selection_status") != "production_selected"
                ):
                    self._json(
                        403,
                        {"error": "Production export is blocked by saved backend eligibility."},
                    )
                    return
            elif kind == "export" and (
                export_mode != "evaluation" or manifest.get("mode") != "evaluation"
            ):
                self._json(
                    403, {"error": "Evaluation export is only available for evaluation packages."}
                )
                return
            artifact = "preview.jpg" if export_mode == "preview" else "reel.mp4"
            target = (folder / artifact).resolve()
            try:
                target.relative_to(folder.resolve())
            except ValueError:
                self._json(403, {"error": "Artifact path is not permitted."})
                return
            if not target.is_file():
                self._json(404, {"error": "Artifact is unavailable."})
                return
            download_name: str | None = None
            if kind == "export" and export_mode in {"evaluation", "production"}:
                session_id = str(manifest.get("session_id", ""))
                session_row = (
                    self.app.store.session(session_id)
                    if _IDENTIFIER.fullmatch(session_id)
                    else None
                )
                created_at = str(
                    (session_row or {}).get("created_at") or manifest.get("created_at") or ""
                )
                download_name = _download_filename(manifest, created_at=created_at)
            self._file(
                target,
                evaluation=(kind == "export" and export_mode == "evaluation"),
                download_name=download_name,
            )
            return
        self._json(404, {"error": "Artifact not found."})

    def _file(self, path: Path, evaluation: bool = False, download_name: str | None = None) -> None:
        data_size = path.stat().st_size
        start, end = 0, data_size - 1
        range_header = self.headers.get("Range")
        status = 200
        if range_header and path.suffix.casefold() == ".mp4":
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match:
                self.send_error(416)
                return
            start = int(match.group(1) or 0)
            end = min(int(match.group(2)) if match.group(2) else data_size - 1, data_size - 1)
            if start > end or start >= data_size:
                self.send_error(416)
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header(
            "Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        )
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{data_size}")
        if download_name:
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{download_name}"',
            )
        elif evaluation:
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="evaluation-{path.parent.parent.name}.mp4"',
            )
        if evaluation:
            self.send_header("X-ReelStudio-Export", "evaluation-only")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; connect-src 'self'; media-src 'self'; img-src 'self' data:; "
            "style-src 'self' 'unsafe-inline'; script-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        with path.open("rb") as stream:
            stream.seek(start)
            remaining = length
            while remaining:
                block = stream.read(min(1024 * 1024, remaining))
                if not block:
                    break
                try:
                    self.wfile.write(block)
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    return
                remaining -= len(block)

    def _serve_static(self, path: str) -> None:
        if self.app.static_dir is None:
            self._json(503, {"error": "Frontend has not been built. Run npm run build in web/."})
            return
        relative = "index.html" if path == "/" else path.lstrip("/")
        target = (self.app.static_dir / relative).resolve()
        try:
            target.relative_to(self.app.static_dir)
        except ValueError:
            self.send_error(404)
            return
        if not target.is_file():
            target = self.app.static_dir / "index.html"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header(
            "Content-Type", mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return


def _download_filename(manifest: dict[str, Any], *, created_at: str = "") -> str:
    """Build a clean, ASCII-safe, unique MP4 filename for browser downloads."""
    date_part = ""
    raw_date = created_at or str(manifest.get("created_at") or "")
    if raw_date:
        try:
            dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
            date_part = (dt.astimezone() if dt.tzinfo else dt).strftime("%Y-%m-%d")
        except ValueError:
            match = re.match(r"(\d{4}-\d{2}-\d{2})", raw_date)
            if match:
                date_part = match.group(1)
    if not date_part:
        date_part = datetime.now().strftime("%Y-%m-%d")

    def _slug(value: object, max_len: int = 24) -> str:
        ascii_only = re.sub(r"[^a-z0-9]+", "-", str(value or "").casefold()).strip("-")
        return ascii_only[:max_len].strip("-")

    parts = ["ReelStudio", date_part]
    lang = _slug(manifest.get("language"), 16)
    cat = _slug(manifest.get("category"), 20)
    if lang:
        parts.append(lang)
    if cat:
        parts.append(cat)

    raw_words = re.findall(r"[A-Za-z0-9]+", str(manifest.get("text") or "").casefold())[:5]
    snippet = "-".join(raw_words)[:32].strip("-")
    if snippet:
        parts.append(snippet)
    elif not lang and not cat:
        parts.append("reel")

    rev_clean = re.sub(r"[^a-z0-9]", "", str(manifest.get("revision_id") or "").casefold())
    if rev_clean:
        parts.append(rev_clean[-4:])

    return f"{'-'.join(parts)}.mp4"
