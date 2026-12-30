"""Bounded orchestration over existing ReelStudio engines."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image

from reelstudio.creativity.engine import ContentGenerationEngine
from reelstudio.creativity.models import ContentRequest
from reelstudio.creativity.store import ContentStore
from reelstudio.direction import CreativeDirectionEngine
from reelstudio.direction.models import CreativeBrief, DirectionError, composition_request
from reelstudio.feedback import FeedbackMemory
from reelstudio.intelligence.config import load_intelligence_client
from reelstudio.knowledge.base import knowledge_status, query_knowledge
from reelstudio.media.background_library import BackgroundLibrary
from reelstudio.music import MusicRecommendationEngine, MusicStore
from reelstudio.music.models import MusicContext
from reelstudio.originality import CreativeMemory, OriginalityEngine
from reelstudio.originality.fingerprinting import fingerprint_from_record
from reelstudio.pipeline.models import PipelineConfig, PipelinePlan, PipelineResult
from reelstudio.pipeline.store import PipelineStore
from reelstudio.quality import AssessmentInput, QualityEngine
from reelstudio.quality.evidence import build_evidence
from reelstudio.ranking.corrections import (
    adjust_brief_typography,
    apply_revision,
    plan_corrections,
    recommend_music_alternative,
)
from reelstudio.ranking.engine import RankingEngine
from reelstudio.ranking.models import CandidateRecord, RankingPolicy
from reelstudio.ranking.store import RankingStore
from reelstudio.references.database import connect_database
from reelstudio.reliability import InsufficientStorageSpace, require_free_space
from reelstudio.rendering.tools import resolve_media_tools
from reelstudio.rendering.unified import ReelRenderer
from reelstudio.rendering.validation import decode_frame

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
_SLOTS = {
    "English": (
        ("humor", "relatable short one-liner"),
        ("friendship", "honest one-line expression"),
        ("life", "concise observation"),
    ),
    "Hindi": (
        ("nostalgia", "relatable short one-liner"),
        ("motivation", "honest one-line expression"),
        ("heartbreak", "concise emotional expression"),
    ),
    "Hinglish": (
        ("romance", "honest one-line expression"),
        ("friendship", "relatable short one-liner"),
        ("humor", "concise observation"),
    ),
}
_DIVERSITY_POOLS = {
    language: tuple(
        {"category": category, "format": writing_format} for category, writing_format in pairs
    )
    for language, pairs in {
        "English": (
            ("humor", "relatable one-liner"),
            ("friendship", "honest short expression"),
            ("life", "concise observation"),
            ("nostalgia", "specific memory"),
            ("romance", "direct emotional line"),
            ("heartbreak", "short emotional realization"),
            ("motivation", "grounded personal resolve"),
            ("POV", "short POV expression"),
            ("shayari", "concise poetic expression"),
        ),
        "Hindi": (
            ("nostalgia", "specific memory"),
            ("motivation", "grounded personal resolve"),
            ("heartbreak", "short emotional realization"),
            ("romance", "natural Roman Hindi expression"),
            ("friendship", "spoken short expression"),
            ("humor", "relatable conversational line"),
            ("life", "concise observation"),
            ("POV", "short POV expression"),
            ("shayari", "natural contemporary shayari"),
        ),
        "Hinglish": (
            ("romance", "honest short expression"),
            ("friendship", "relatable one-liner"),
            ("humor", "conversational observation"),
            ("nostalgia", "specific memory"),
            ("heartbreak", "short emotional realization"),
            ("life", "concise observation"),
            ("POV", "spoken POV expression"),
            ("motivation", "grounded personal resolve"),
            ("shayari", "natural mixed-language poetic line"),
        ),
    }.items()
}


class PipelineError(RuntimeError):
    """A safe pipeline failure with the session retained for resume."""


class PipelineEngine:
    def __init__(self, root: Path, config: PipelineConfig | None = None) -> None:
        self.root = root.resolve()
        self.config = config or _load_config(self.root / "config" / "pipeline.yaml")
        self.store = PipelineStore(self.root)
        self.content = ContentStore(self.root)
        self.started = 0.0
        self.provider_usage: dict[str, int] = {
            "requests": 0,
            "reported_input_tokens": 0,
            "reported_output_tokens": 0,
        }

    def plan(self, *, mode: str = "evaluation", live: bool = False) -> PipelinePlan:
        if mode not in {"evaluation", "production"}:
            raise ValueError("Mode must be evaluation or production.")
        blockers = self._production_blockers() if mode == "production" else ()
        return PipelinePlan(
            mode=mode,  # type: ignore[arg-type]
            live_generation=live,
            candidate_target=self.config.generation_target,
            shortlist_target=self.config.shortlist_count,
            render_limit=self.config.render_limit,
            final_limit=self.config.final_count,
            provider_request_ceiling=len(self.config.languages) if live else 0,
            stage_order=_STAGES,
            blockers=blockers,
        )

    def session_status(self, session_id: str) -> dict[str, Any] | None:
        """Return versioned run state and per-candidate lifecycle for future local UI use."""
        session = self.store.session(session_id)
        if session is None:
            return None
        events = self.store.events(session_id)
        lifecycle = _candidate_lifecycle(events, self.content.candidates())
        return {
            "session_id": session_id,
            "schema_version": session["schema_version"],
            "mode": session["mode"],
            "status": session["status"],
            "created_at": session["created_at"],
            "updated_at": session["updated_at"],
            "configuration": session["config"],
            "state": session["state"],
            "candidate_lifecycle": lifecycle,
            "events": events,
        }

    def selected_packages(self, session_id: str) -> list[dict[str, Any]]:
        """Read manifests for completed local packages without marking them published."""
        event = self.store.event(session_id, "package")
        if not event:
            return []
        output = []
        for folder in event.get("payload", {}).get("packages", []):
            path = Path(str(folder)) / "manifest.json"
            if path.is_file():
                output.append(json.loads(path.read_text(encoding="utf-8")))
        return output

    def validate_background_modes(self, candidate_id: str) -> dict[str, Any]:
        """Render one saved candidate with an explicitly requested brief for each mode."""
        record = self.content.get_candidate(candidate_id)
        if (
            record is None
            or record.get("record_status") != "usable"
            or record.get("validation_status") != "usable"
        ):
            raise PipelineError("Mode validation requires an already usable saved candidate.")
        session_id = str(uuid.uuid4())
        self.store.create(session_id, "evaluation", self.config.to_dict())
        output = self._session_dir(session_id) / "background-modes"
        output.mkdir(parents=True, exist_ok=True)
        self.store.record(
            session_id,
            "preflight",
            "preflight",
            "complete",
            {"explicit_mode_validation": True, "provider_requests": 0},
        )
        knowledge = self._knowledge_research()
        prepared, rejected = self._prepare_candidates(
            session_id, [record], mode="evaluation", output=output, research=knowledge
        )
        if not prepared:
            raise PipelineError("Saved candidate could not create a local evaluation brief.")
        base = prepared[0]
        director = CreativeDirectionEngine(self.root)
        tools = resolve_media_tools()
        results = []
        with ReelRenderer(self.root, tools) as renderer:
            for mode in ("static_photo", "animated_photo", "moving_footage"):
                brief = director.create_brief(candidate_id, mode=mode, evaluation_mode=True)
                mode_dir = output / mode
                mode_dir.mkdir(parents=True, exist_ok=True)
                brief_path = mode_dir / "brief.json"
                _atomic_json(brief_path, brief.to_dict())
                revision = f"{candidate_id}:mode-{mode}"
                candidate = replace(
                    base,
                    revision_id=revision,
                    parent_revision_id=base.revision_id,
                    quality_assessment={
                        **base.quality_assessment,
                        "revision_id": revision,
                    },
                    background=_ranking_background(brief.background),
                    typography=asdict(brief.typography),
                    render={"brief_path": str(brief_path)},
                    source_authorized=brief.background.production_eligible,
                )
                payload = self._render_once(
                    renderer,
                    QualityEngine(),
                    candidate,
                    brief,
                    brief_path,
                    mode_dir,
                    tools,
                )
                assessed = self._candidate_from_render(candidate, payload)
                ranked = RankingEngine(
                    RankingPolicy.from_yaml(self.root / "config" / "ranking.yaml")
                ).rank(
                    [assessed],
                    mode="evaluation",
                    target_count=1,
                    session_id=f"{session_id}:{mode}",
                )
                entry = {
                    "candidate_id": candidate_id,
                    "mode": mode,
                    "explicit_mode_request": True,
                    "asset_id": brief.background.asset_id,
                    "asset_sha256": brief.background.asset_sha256,
                    "provider": brief.background.provider,
                    "source_page": brief.background.source_page,
                    "creator": brief.background.creator,
                    "license_name": brief.background.license_name,
                    "license_url": brief.background.license_url,
                    "review_status": brief.background.review_status,
                    "authorization_status": brief.background.authorization_status,
                    "production_eligible": ranked.ranked_candidates[0].gate.production_eligible,
                    "brief_path": str(brief_path),
                    "render": payload,
                    "quality": payload["quality_assessment"],
                    "originality": assessed.originality,
                    "ranking": asdict(ranked.ranked_candidates[0]),
                    "rejected_before_render": rejected,
                    "provider_requests": 0,
                }
                frame = decode_frame(Path(payload["path"]), 3.0, tools)
                frame_path = mode_dir / "preview.jpg"
                frame.save(frame_path, quality=90)
                entry["preview_path"] = str(frame_path)
                manifest_path = mode_dir / "manifest.json"
                _atomic_json(manifest_path, entry)
                persisted = json.loads(manifest_path.read_text(encoding="utf-8"))
                render_path = Path(str(persisted.get("render", {}).get("path", "")))
                entry["manifest_path"] = str(manifest_path)
                entry["manifest_sha256"] = _sha256(manifest_path)
                entry["manifest_integrity_verified"] = bool(
                    persisted.get("candidate_id") == candidate_id
                    and render_path.is_file()
                    and persisted.get("render", {}).get("sha256") == _sha256(render_path)
                )
                self.store.record(
                    session_id,
                    "mode_validation",
                    f"mode:{mode}",
                    "complete",
                    entry,
                )
                results.append(entry)
        state = {
            "output_directory": str(output),
            "generated": 1,
            "rejected": rejected,
            "shortlisted": len(prepared),
            "rendered": len(results),
            "selected": 0,
            "provider_requests": 0,
            "provider_usage": {
                "requests": 0,
                "reported_input_tokens": 0,
                "reported_output_tokens": 0,
            },
            "warnings": ["Each background mode was explicitly requested for validation."],
            "background_mode_validation": True,
        }
        self.store.finish(session_id, "completed", state)
        from reelstudio.pipeline.gallery import write_pipeline_gallery

        report = write_pipeline_gallery(self.root, session_id)
        return {
            "session_id": session_id,
            "mode": "evaluation",
            "report": str(report),
            "results": [
                {
                    "mode": item["mode"],
                    "candidate_id": item["candidate_id"],
                    "path": item["render"].get("path"),
                    "preview_path": item.get("preview_path"),
                    "quality_decision": item.get("quality", {}).get("decision"),
                    "ranking_gate": item.get("ranking", {}).get("gate", {}).get("status"),
                    "production_eligible": item.get("production_eligible", False),
                    "asset_id": item.get("asset_id"),
                    "authorization_status": item.get("authorization_status"),
                }
                for item in results
            ],
        }

    def validate_nonrender_corrections(self, candidate_id: str) -> dict[str, Any]:
        """Exercise local music repair and fail-closed background repair without rendering."""
        raw = self.content.get_candidate(candidate_id)
        if not raw or raw.get("record_status") != "usable":
            raise PipelineError("Correction validation needs an existing usable candidate.")
        session_id = str(uuid.uuid4())
        self.store.create(session_id, "evaluation", self.config.to_dict())
        base = CandidateRecord(
            candidate_id=candidate_id,
            revision_id=f"{candidate_id}:music-mismatch-fixture",
            text="We planned a trip with no money and no permission.",
            language="English",
            category="humor",
            tone="playful",
            writing_format=str(raw.get("format", "one_liner")),
            background={"mode": "moving_footage"},
        )
        existing_path = None
        for session in self.store.recent_sessions():
            packages = self.store.event(str(session["session_id"]), "package")
            if not packages:
                continue
            for folder in packages["payload"].get("packages", []):
                manifest_path = Path(str(folder)) / "manifest.json"
                try:
                    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                if manifest.get("candidate_id") == candidate_id:
                    existing_path = str(Path(str(folder)) / "reel.mp4")
                    break
            if existing_path:
                break
        base = replace(base, render={"path": existing_path, "reused_without_render": True})
        mismatch = {
            "options": [
                {
                    "track_title": "Controlled mismatch fixture",
                    "artist_name": "Synthetic evaluation metadata",
                    "mood": "heartbreak",
                    "energy": "low",
                    "metadata_source": "synthetic_fixture",
                }
            ]
        }
        before = (
            QualityEngine()
            .assess_pre_render(
                AssessmentInput(
                    candidate_id=candidate_id,
                    text=base.text,
                    language=base.language,
                    category=base.category,
                    tone=base.tone,
                    music_recommendation=mismatch,
                )
            )
            .to_dict()
        )
        diagnosed = replace(base, music_recommendation=mismatch, quality_assessment=before)
        action = next(
            (
                item
                for item in plan_corrections(diagnosed, session_id=session_id)
                if item.component == "music"
            ),
            None,
        )
        if action is None:
            raise PipelineError("Music mismatch fixture did not produce a music correction action.")
        recommendation = recommend_music_alternative(self.root, diagnosed)
        revised = apply_revision(diagnosed, action, music_recommendation=recommendation)
        after = (
            QualityEngine()
            .assess_pre_render(
                AssessmentInput(
                    candidate_id=candidate_id,
                    text=revised.text,
                    language=revised.language,
                    category=revised.category,
                    tone=revised.tone,
                    music_recommendation=revised.music_recommendation,
                )
            )
            .to_dict()
        )
        music_rows = [
            row for row in after["checks"] if str(row.get("check_id", "")).startswith("music.")
        ]
        music_verified = bool(music_rows) and all(row["status"] == "pass" for row in music_rows)
        self.store.record(
            session_id,
            "correction_validation",
            "correction_case:music",
            "verified" if music_verified else "failed",
            {
                "case": "B",
                "fixture": "controlled synthetic music-mood mismatch",
                "before_recommendation": mismatch,
                "before_music_checks": [
                    row for row in before["checks"] if row.get("dimension") == "music"
                ],
                "after_music_checks": music_rows,
                "replacement": recommendation,
                "revision_id": revised.revision_id,
                "parent_revision_id": revised.parent_revision_id,
                "render_path_reused": existing_path,
                "rerendered": False,
                "provider_requests": 0,
            },
        )
        blockers = self._production_blockers()
        background_check = {
            "check_id": "production.background_eligibility",
            "dimension": "production",
            "status": "fail",
            "critical": True,
            "message": "Controlled correction requires a production-authorized background.",
        }
        blocked_candidate = replace(
            base,
            quality_assessment={"checks": [background_check]},
        )
        background_action = next(
            (
                item
                for item in plan_corrections(blocked_candidate, session_id=session_id)
                if item.component == "background"
            ),
            None,
        )
        available = [
            item.asset_id
            for item in BackgroundLibrary(self.root).list()
            if item.production_eligible
            and item.review_status == "accepted"
            and item.file_path
            and Path(item.file_path).is_file()
        ]
        blocked = bool(background_action and blockers and not available)
        self.store.record(
            session_id,
            "correction_validation",
            "correction_case:background",
            "blocked" if blocked else "failed",
            {
                "case": "C",
                "fixture": "production authorization required",
                "action": asdict(background_action) if background_action else None,
                "production_blockers": list(blockers),
                "eligible_alternatives": available,
                "rendered_or_exported": False,
                "provider_requests": 0,
            },
        )
        state = {
            "generated": 0,
            "rejected": 0,
            "shortlisted": 0,
            "rendered": 0,
            "selected": 0,
            "provider_requests": 0,
            "correction_validation": True,
        }
        self.store.finish(session_id, "completed", state)
        return {
            "session_id": session_id,
            "music_correction": "verified" if music_verified else "failed",
            "music_after_checks": music_rows,
            "music_revision_id": revised.revision_id,
            "render_reused": existing_path,
            "background_correction": "blocked" if blocked else "failed",
            "eligible_alternatives": available,
            "provider_requests": 0,
        }

    def run(
        self,
        *,
        mode: str = "evaluation",
        live: bool = False,
        saved_only: bool = False,
        resume_session_id: str | None = None,
        preferences: dict[str, str] | None = None,
    ) -> PipelineResult:
        from reelstudio.scheduling.store import PipelineOperationLock, ScheduleConflict

        try:
            require_free_space(self.root)
        except InsufficientStorageSpace as exc:
            raise PipelineError(f"Storage preflight blocked: {exc}") from exc
        try:
            with PipelineOperationLock(self.root).hold():
                return self._run_locked(
                    mode=mode,
                    live=live,
                    saved_only=saved_only,
                    resume_session_id=resume_session_id,
                    preferences=preferences,
                )
        except ScheduleConflict as exc:
            raise PipelineError(str(exc)) from exc

    def _run_locked(
        self,
        *,
        mode: str = "evaluation",
        live: bool = False,
        saved_only: bool = False,
        resume_session_id: str | None = None,
        preferences: dict[str, str] | None = None,
    ) -> PipelineResult:
        self.started = time.perf_counter()
        if mode not in {"evaluation", "production"}:
            raise ValueError("Mode must be evaluation or production.")
        preferences = _validate_run_preferences(preferences or {})
        if mode == "production":
            blockers = self._production_blockers()
            if blockers:
                raise PipelineError("Production preflight blocked: " + "; ".join(blockers))
        session = self._open_session(mode, resume_session_id, live=live)
        session_id = str(session["session_id"])
        output = self._session_dir(session_id)
        output.mkdir(parents=True, exist_ok=True)
        warnings: list[str] = []
        try:
            knowledge = self._knowledge_research()
            self.store.record(
                session_id,
                "knowledge_research",
                "knowledge_research",
                "complete",
                knowledge,
            )
            candidates, provider_requests = self._candidates(
                session_id,
                live=live,
                saved_only=saved_only,
                research=knowledge,
                preferences=preferences,
            )
            generated = len(candidates)
            accepted = [item for item in candidates if item.get("record_status") == "usable"]
            rejected = generated - len(accepted)
            self.store.record(
                session_id,
                "generation",
                "generation:summary",
                "complete" if accepted else "partial",
                {
                    "candidate_ids": [str(item.get("candidate_id")) for item in candidates],
                    "generated": generated,
                    "usable": len(accepted),
                    "rejected": rejected,
                    "provider_requests": provider_requests,
                    "live": live,
                    "saved_only": saved_only,
                },
            )
            if not accepted:
                warnings.append("No usable candidates; generation and validation stopped early.")
                return self._finish(
                    session_id,
                    mode,
                    "insufficient_candidates",
                    generated,
                    rejected,
                    0,
                    0,
                    0,
                    provider_requests,
                    output,
                    warnings,
                )

            prepared, rejected_pre = self._prepare_candidates(
                session_id,
                accepted,
                mode=mode,
                output=output,
                research=knowledge,
                preferences=preferences,
            )
            rejected += rejected_pre
            if not prepared:
                warnings.append(
                    "insufficient_background_inventory: No candidate passed pre-render "
                    "validation and strict cooldown-eligible background lookup."
                )
                return self._finish(
                    session_id,
                    mode,
                    "insufficient_candidates",
                    generated,
                    rejected,
                    0,
                    0,
                    0,
                    provider_requests,
                    output,
                    warnings,
                )

            shortlist = self._shortlist(session_id, prepared)
            render_items = shortlist[: self.config.render_limit]
            rendered = self._render_candidates(session_id, render_items, output, mode)
            final_session = RankingEngine(
                RankingPolicy.from_yaml(self.root / "config" / "ranking.yaml")
            ).rank(
                rendered,
                mode="evaluation" if mode == "evaluation" else "production",
                target_count=self.config.final_count,
                session_id=session_id,
                provider_usage={**self.provider_usage, "requests": provider_requests},
            )
            RankingStore(self.root).save_session(final_session)
            selected = [
                next(item for item in rendered if item.revision_id == revision_id)
                for revision_id in final_session.selected_revision_ids
            ]
            package_started = time.perf_counter()
            packages = self._packages(session_id, selected, final_session, output)
            package_elapsed = round(time.perf_counter() - package_started, 4)
            status = "completed" if packages else "insufficient_eligible_finalists"
            if len(packages) < self.config.final_count:
                warnings.append(
                    f"Selected {len(packages)} of {self.config.final_count} requested outputs; "
                    "hard gates or available candidates prevented a full pair."
                )
            self.store.record(
                session_id,
                "rank_select",
                "rank_select",
                "complete",
                {
                    "ranking_session_id": final_session.session_id,
                    "selected_revision_ids": list(final_session.selected_revision_ids),
                    "shortage_reason": final_session.shortage_reason,
                    "mode": mode,
                },
            )
            self.store.record(
                session_id,
                "package",
                "package",
                "complete" if packages else "blocked",
                {"packages": packages, "elapsed_seconds": package_elapsed},
            )
            result = self._finish(
                session_id,
                mode,
                status,
                generated,
                rejected,
                len(shortlist),
                len(rendered),
                len(packages),
                provider_requests,
                output,
                warnings,
            )
            gallery = result.gallery_path
            self.store.record(
                session_id,
                "report",
                "report",
                "complete",
                {"gallery_path": str(gallery)},
            )
            return replace(result, gallery_path=gallery)
        except Exception as exc:
            try:
                from reelstudio.media.background_memory import BackgroundMemory
                from reelstudio.media.background_settings import load_background_settings

                bg_settings = load_background_settings(self.root)
                BackgroundMemory(
                    self.root,
                    cooldown_reels=bg_settings.cooldown_reels,
                    allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
                ).release_session_reservations(session_id)
            except Exception:
                pass
            current = self.store.session(session_id) or {}
            self.store.finish(
                session_id,
                "failed",
                {
                    **current.get("state", {}),
                    "last_error": getattr(exc, "code", type(exc).__name__),
                    "last_error_message": str(exc)[:500],
                },
            )
            if isinstance(exc, PipelineError):
                raise
            raise PipelineError(
                f"Pipeline stopped at a persisted stage; session {session_id} can be resumed."
            ) from exc

    def _open_session(self, mode: str, resume_id: str | None, *, live: bool) -> dict[str, Any]:
        if resume_id:
            session = self.store.session(resume_id)
            if session is None:
                raise PipelineError("Pipeline session was not found.")
            if session["mode"] != mode:
                raise PipelineError("Resume mode must match the persisted session mode.")
            if session["status"] == "completed":
                return session
            if session["status"] != "running":
                clean_state = {
                    k: v
                    for k, v in (session.get("state") or {}).items()
                    if k not in {"last_error", "last_error_message", "safe_error"}
                }
                self.store.finish(resume_id, "running", clean_state)
                session = self.store.session(resume_id) or {**session, "status": "running"}
            return session
        session_id = str(uuid.uuid4())
        self.store.create(session_id, mode, self.config.to_dict())
        self.store.record(
            session_id,
            "preflight",
            "preflight",
            "complete",
            {"plan": self.plan(mode=mode, live=live).to_dict()},
        )
        return self.store.session(session_id) or {"session_id": session_id, "mode": mode}

    def _candidates(
        self,
        session_id: str,
        *,
        live: bool,
        saved_only: bool,
        research: dict[str, Any],
        preferences: dict[str, str] | None = None,
    ) -> tuple[list[dict[str, Any]], int]:
        existing = self.store.event(session_id, "generation:summary")
        if existing and existing["status"] == "complete":
            ids = set(existing["payload"].get("candidate_ids", []))
            requests = sum(
                event["status"] == "complete"
                and event["stage"] == "generation"
                and event["operation_key"] != "generation:summary"
                and event["operation_key"].startswith("generation:")
                for event in self.store.events(session_id)
            )
            saved = [item for item in self.content.candidates() if item["candidate_id"] in ids]
            self.provider_usage = _usage_from_events(self.store.events(session_id))
            return saved, int(requests)
        if saved_only:
            records = [
                item for item in self.content.candidates() if item.get("record_status") == "usable"
            ][-self.config.generation_target :]
            return records, 0
        if not live:
            raise PipelineError(
                "Offline mode requires --saved-only; deterministic mock content is not substituted."
            )
        client = load_intelligence_client(self.root)
        status = {item.name: item for item in client.provider_status(include_mock=False)}.get(
            "gemini"
        )
        if status is None or not status.configured or not status.eligible:
            raise PipelineError("Verified free-tier Gemini is not configured or eligible.")
        usage = client.ledger.summary(provider="gemini")
        target_languages = (
            (preferences["language"],)
            if preferences and preferences.get("language")
            else self.config.languages
        )
        expected_requests = len(self._languages_needing_generation(session_id, target_languages))
        remaining_requests = (
            max(0, client.daily_request_limit - usage["reservations"])
            if client.daily_request_limit is not None
            else None
        )
        if remaining_requests is not None and expected_requests > remaining_requests:
            raise PipelineError(
                "Local daily Gemini request budget cannot fit the generation batch "
                f"(needs {expected_requests}; {remaining_requests} remain)."
            )
        if client.daily_estimated_token_limit is not None:
            estimated_batch_tokens = expected_requests * 1200
            remaining_tokens = max(
                0,
                client.daily_estimated_token_limit
                - usage["estimated_input_tokens"]
                - usage["reserved_output_tokens"],
            )
            if estimated_batch_tokens > remaining_tokens:
                raise PipelineError(
                    "Local token budget cannot safely fit the generation batch "
                    f"(estimated batch {estimated_batch_tokens}; {remaining_tokens} remain)."
                )
        generator = ContentGenerationEngine(self.root, client)
        results: list[dict[str, Any]] = []
        requests = 0
        for language in target_languages:
            key = f"phase19:{session_id}:{language.casefold()}"
            event = self.store.event(session_id, f"generation:{language}")
            if event and event["status"] == "complete":
                ids = set(event["payload"].get("candidate_ids", []))
                results.extend(
                    item for item in self.content.candidates() if item["candidate_id"] in ids
                )
                self.provider_usage["requests"] += 1
                self.provider_usage["reported_input_tokens"] += int(
                    event["payload"].get("reported_input_tokens") or 0
                )
                self.provider_usage["reported_output_tokens"] += int(
                    event["payload"].get("reported_output_tokens") or 0
                )
                requests += 1
                continue
            prior_run = self.content.run_for_task(key)
            prior_records = self.content.candidates_for_task(key)
            if (
                prior_run
                and prior_run.get("status") == "complete"
                and len(prior_records) == self.config.candidates_per_language
            ):
                results.extend(prior_records)
                requests += 1
                self.provider_usage["requests"] += 1
                self.provider_usage["reported_input_tokens"] += int(
                    prior_run.get("reported_input_tokens") or 0
                )
                self.provider_usage["reported_output_tokens"] += int(
                    prior_run.get("reported_output_tokens") or 0
                )
                self.store.record(
                    session_id,
                    "generation",
                    f"generation:{language}",
                    "complete",
                    {
                        "candidate_ids": [item["candidate_id"] for item in prior_records],
                        "status": "recovered_completed_content_task",
                        "usable": sum(
                            item.get("record_status") == "usable" for item in prior_records
                        ),
                        "rejected": sum(
                            item.get("record_status") != "usable" for item in prior_records
                        ),
                        "provider": prior_run.get("provider"),
                        "model": prior_run.get("model"),
                        "latency_seconds": prior_run.get("latency_seconds"),
                        "reported_input_tokens": prior_run.get("reported_input_tokens"),
                        "reported_output_tokens": prior_run.get("reported_output_tokens"),
                    },
                )
                continue
            slots = _diverse_generation_slots(
                language, self.content.candidates(), session_id, preferences=preferences
            )
            slot_pairs = tuple((slot["category"], slot["format"]) for slot in slots)
            matching = _matching_research(research, language, slot_pairs)
            trend_notes = tuple(
                f"{signal['category']} public research signal; not Instagram popularity."
                for signal in matching[:3]
            )
            custom_category = preferences.get("category") if preferences else None
            custom_tone = preferences.get("tone") if preferences else None
            custom_format = (
                _format_instruction(preferences["format"])
                if preferences and preferences.get("format")
                else None
            )
            try:
                result = generator._generate(
                    ContentRequest(
                        language=language,
                        category=custom_category,
                        count=self.config.candidates_per_language,
                        emotional_tone=custom_tone,
                        format=custom_format,
                        creative_guidance=FeedbackMemory(
                            self.root / "data" / "intelligence.sqlite3"
                        ).guidance(language, preferences),
                        research_topics=tuple(
                            dict.fromkeys(str(signal["category"]) for signal in matching[:3])
                        ),
                        research_trend_notes=trend_notes,
                    ),
                    offline=False,
                    slots=slots,
                    task_key=key,
                    resume_run=True,
                )
            except Exception as exc:
                self.store.record(
                    session_id,
                    "generation",
                    f"generation:{language}",
                    "failed",
                    {"error": getattr(exc, "code", type(exc).__name__), "message": str(exc)},
                )
                raise PipelineError(f"{language} generation failed; session is resumable.") from exc
            requests += 1
            self.provider_usage["requests"] += 1
            self.provider_usage["reported_input_tokens"] += int(
                result.get("reported_input_tokens") or 0
            )
            self.provider_usage["reported_output_tokens"] += int(
                result.get("reported_output_tokens") or 0
            )
            records = result["candidates"]
            results.extend(records)
            self.store.record(
                session_id,
                "generation",
                f"generation:{language}",
                "complete",
                {
                    "candidate_ids": [item["candidate_id"] for item in records],
                    "status": result["status"],
                    "usable": result["usable"],
                    "rejected": result["rejected"],
                    "provider": result["provider"],
                    "model": result["model"],
                    "latency_seconds": result["latency_seconds"],
                    "reported_input_tokens": result["reported_input_tokens"],
                    "reported_output_tokens": result["reported_output_tokens"],
                },
            )
        return results, requests

    def _languages_needing_generation(
        self, session_id: str, languages: tuple[str, ...] | None = None
    ) -> tuple[str, ...]:
        pending = []
        for language in languages or self.config.languages:
            event = self.store.event(session_id, f"generation:{language}")
            if event and event["status"] == "complete":
                continue
            task_key = f"phase19:{session_id}:{language.casefold()}"
            run = self.content.run_for_task(task_key)
            records = self.content.candidates_for_task(task_key)
            if (
                run
                and run.get("status") == "complete"
                and len(records) == self.config.candidates_per_language
            ):
                continue
            pending.append(language)
        return tuple(pending)

    def _prepare_candidates(
        self,
        session_id: str,
        records: list[dict[str, Any]],
        *,
        mode: str,
        output: Path,
        research: dict[str, Any],
        preferences: dict[str, str] | None = None,
    ) -> tuple[list[CandidateRecord], int]:
        director = CreativeDirectionEngine(self.root)
        music_store = MusicStore(self.root)
        music_engine = MusicRecommendationEngine()
        feedback = FeedbackMemory(self.root / "data" / "intelligence.sqlite3")
        feedback_summary = feedback.summary() if feedback.enabled() else {"learned_preferences": []}
        learned_music = _learned_music_weights(feedback_summary)
        learned_backgrounds = feedback.background_preferences()
        learned_fonts = feedback.typography_family_preferences()
        quality_engine = QualityEngine()
        creative_memory = CreativeMemory(self.root)

        # Strict persistent background cooldown & family memory (independent of visible history).
        from reelstudio.media.background_memory import BackgroundMemory
        from reelstudio.media.background_service import BackgroundDiscovery
        from reelstudio.media.background_settings import load_background_settings
        from reelstudio.media.visual_brief import build_visual_brief

        bg_settings = load_background_settings(self.root)
        bg_memory = BackgroundMemory(
            self.root,
            cooldown_reels=bg_settings.cooldown_reels,
            allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
        )
        try:
            bg_memory.backfill_from_pipeline_history(
                quarantine_legacy_gallery=bg_settings.quarantine_legacy_gallery
            )
        except Exception:
            pass
        recent_env_fps = bg_memory.recent_environments(limit=10)
        recent_creators = bg_memory.recent_creators(limit=12)
        recent_recipes = bg_memory.recent_recipes(limit=8)

        # Fresh external discovery is PRIMARY during normal online generation.
        # Unused local assets act only as a supplementary reserve if discovery fails/yields none.
        preflight = self.store.event(session_id, "preflight")
        is_live_run = bool(
            preflight
            and preflight.get("payload", {}).get("plan", {}).get("live_generation") is True
        )
        discovery_budget_remaining = (
            bg_settings.max_search_requests_per_run
            if (is_live_run and bg_settings.auto_discover_enabled)
            else 0
        )
        download_budget_remaining = (
            bg_settings.max_downloads_per_run
            if (is_live_run and bg_settings.auto_discover_enabled)
            else 0
        )
        fresh_downloaded_ids: set[str] = set()
        if discovery_budget_remaining > 0 and download_budget_remaining > 0:
            bg_lib = BackgroundLibrary(self.root)
            dl_assets = [a for a in bg_lib.list() if a.file_path and Path(a.file_path).is_file()]
            try:
                # Safely expire old disposable unused downloads before adding fresh ones.
                bg_memory.prune_disposable_downloads(
                    downloaded_assets=dl_assets,
                    max_library_bytes=int(bg_settings.library_max_mb * 1024 * 1024 * 0.9),
                    max_age_days=bg_settings.prune_unused_cache_days,
                )
            except Exception:
                pass
            inv = bg_memory.inventory_summary(downloaded_assets=dl_assets)
            need_photos = (
                bg_settings.fresh_discovery_primary
                or inv["unused_eligible_images"] < bg_settings.min_unused_photos
            )
            need_videos = (
                bg_settings.fresh_discovery_primary
                or inv["unused_eligible_videos"] < bg_settings.min_unused_videos
            )
            if (need_photos or need_videos) and records:
                sample_queries: list[str] = []
                for rec in records[:4]:
                    vb = build_visual_brief(
                        str(rec.get("display_text", "")),
                        category=str(rec.get("primary_category", "")),
                        emotional_tone=str(rec.get("emotional_tone", "")),
                        seed=f"{session_id}:{rec.get('candidate_id', '')}",
                    )
                    sample_queries.extend(vb.search_queries[:2])
                target_kinds: list[str] = []
                if need_photos:
                    target_kinds.append("photo")
                if need_videos:
                    target_kinds.append("video")
                if sample_queries and target_kinds:
                    try:
                        repl = BackgroundDiscovery(self.root).replenish_for_queries(
                            queries=tuple(dict.fromkeys(sample_queries))[:6],
                            media_kinds=tuple(target_kinds),
                            max_requests=discovery_budget_remaining,
                            max_downloads=download_budget_remaining,
                            category=str(records[0].get("primary_category", "")),
                            emotional_tone=str(records[0].get("emotional_tone", "")),
                        )
                        fresh_downloaded_ids.update(str(x) for x in repl.get("downloaded", ()))
                        discovery_budget_remaining = max(
                            0, discovery_budget_remaining - int(repl.get("requests_made", 0))
                        )
                        download_budget_remaining = max(
                            0, download_budget_remaining - len(repl.get("downloaded", ()))
                        )
                        self.store.record(
                            session_id,
                            "brief_background_music",
                            "background_replenishment:proactive",
                            "complete",
                            {
                                "strategy": (
                                    "fresh_discovery_primary"
                                    if bg_settings.fresh_discovery_primary
                                    else "low_inventory_replenishment"
                                ),
                                "inventory_before": inv,
                                "providers_tried": repl.get("providers_tried", []),
                                "requests_made": repl.get("requests_made", 0),
                                "downloaded": repl.get("downloaded", []),
                                "downloaded_by_provider": repl.get("downloaded_by_provider", {}),
                                "rejected_duplicates": repl.get("rejected_duplicates", 0),
                                "quality_rejected": repl.get("quality_rejected", 0),
                                "failures": repl.get("failures", [])[:6],
                            },
                        )
                    except Exception as exc:
                        self.store.record(
                            session_id,
                            "brief_background_music",
                            "background_replenishment:proactive",
                            "partial",
                            {"error": str(exc)[:240]},
                        )

        for saved_record in self.content.candidates():
            candidate_id = str(saved_record.get("candidate_id", ""))
            if candidate_id and creative_memory.get(candidate_id) is None:
                initial_state = (
                    "evaluated" if saved_record.get("record_status") == "usable" else "rejected"
                )
                try:
                    creative_memory.save_fingerprint(
                        fingerprint_from_record(saved_record, provenance="local-content-store"),
                        state=initial_state,
                    )
                except ValueError:
                    continue
        current_ids = {str(item.get("candidate_id", "")) for item in records}
        history = [
            item
            for item in creative_memory.history(
                limit=None,
                states=("generated", "evaluated", "selected", "exported", "published"),
                include_rejected=True,
            )
            if item.fingerprint_id not in current_ids
        ]
        prior_batch = []
        prepared = []
        used_background_ids: set[str] = set()
        used_background_hashes: set[str] = set()
        # Permanent music cooldown memory (backfilled once from existing manifests).
        from reelstudio.music.discovery import FreshMusicDiscovery

        music_store.backfill_music_usage_from_manifests(self.root)
        recent_music_ids = list(music_store.recent_used_track_ids(limit=10))
        recent_music_idents = list(music_store.recent_used_identity_keys(limit=10))
        recent_music_artists = list(music_store.recent_used_artists(limit=5))
        batch_music_ids: set[str] = set()
        batch_music_idents: set[str] = set()
        music_discovery = FreshMusicDiscovery(self.root)
        rejected = 0
        preferences = preferences or {}
        filtered_records = [item for item in records if _matches_preferences(item, preferences)]
        rejected += len(records) - len(filtered_records)
        brief_dir = output / "briefs"
        brief_dir.mkdir(exist_ok=True)
        staged_briefs: list[dict[str, Any]] = []
        for item in filtered_records:
            candidate_started = time.perf_counter()
            if item.get("record_status") != "usable":
                rejected += 1
                continue
            from reelstudio.creativity.categories import assess_category_consistency

            cat_check = assess_category_consistency(
                str(item.get("display_text") or ""),
                str(item.get("primary_category") or ""),
                is_custom=bool(preferences.get("category")),
            )
            if cat_check.mismatch_detected:
                if preferences.get("category") and cat_check.confidence == "high":
                    rejected += 1
                    continue
                if cat_check.auto_corrected:
                    item = {**item, "primary_category": cat_check.resolved_category}
            cid = str(item["candidate_id"])
            brief_path = brief_dir / f"{cid}.json"
            existing_brief = self.store.event(session_id, f"brief:{cid}")
            prior_music = (
                existing_brief.get("payload", {}).get("music_recommendation")
                if (
                    existing_brief
                    and existing_brief["status"] == "complete"
                    and brief_path.is_file()
                )
                else None
            )
            try:
                if existing_brief and brief_path.is_file():
                    brief = CreativeBrief.from_json(brief_path.read_text(encoding="utf-8"))
                else:
                    # Exclude only in-batch assets + cooldown-blocked assets via BackgroundMemory.
                    # NEVER silently drop cooldown or fall back to recently used assets!
                    try:
                        brief = director.create_brief(
                            cid,
                            mode=preferences.get("background_mode"),
                            evaluation_mode=mode == "evaluation",
                            exclude_asset_ids=used_background_ids,
                            exclude_asset_hashes=used_background_hashes,
                            learned_background_preferences=learned_backgrounds,
                            learned_font_families=learned_fonts,
                            include_legacy_gallery=not bg_settings.quarantine_legacy_gallery,
                            cooldown_memory=bg_memory,
                            session_id=session_id,
                            recent_environment_fps=recent_env_fps,
                            recent_creators=recent_creators,
                            recent_recipes=recent_recipes,
                            prefer_asset_ids=fresh_downloaded_ids,
                        )
                    except DirectionError as dir_err:
                        # Attempt on-demand contextual discovery before reporting shortage.
                        if discovery_budget_remaining > 0 and download_budget_remaining > 0:
                            vb = build_visual_brief(
                                str(item.get("display_text", "")),
                                category=str(item.get("primary_category", "")),
                                emotional_tone=str(item.get("emotional_tone", "")),
                                seed=f"{session_id}:{cid}",
                            )
                            wanted_mode = preferences.get("background_mode")
                            kinds = (
                                ("video",)
                                if wanted_mode == "moving_footage"
                                else ("photo",)
                                if wanted_mode in {"static_photo", "animated_photo"}
                                else ("photo", "video")
                            )
                            repl = BackgroundDiscovery(self.root).replenish_for_queries(
                                queries=vb.search_queries,
                                media_kinds=kinds,
                                max_requests=min(4, discovery_budget_remaining),
                                max_downloads=min(3, download_budget_remaining),
                                category=str(item.get("primary_category", "")),
                                emotional_tone=str(item.get("emotional_tone", "")),
                            )
                            discovery_budget_remaining = max(
                                0, discovery_budget_remaining - int(repl.get("requests_made", 0))
                            )
                            download_budget_remaining = max(
                                0, download_budget_remaining - len(repl.get("downloaded", ()))
                            )
                            if repl.get("downloaded"):
                                fresh_downloaded_ids.update(
                                    str(x) for x in repl.get("downloaded", ())
                                )
                                brief = director.create_brief(
                                    cid,
                                    mode=wanted_mode,
                                    evaluation_mode=mode == "evaluation",
                                    exclude_asset_ids=used_background_ids,
                                    exclude_asset_hashes=used_background_hashes,
                                    learned_background_preferences=learned_backgrounds,
                                    learned_font_families=learned_fonts,
                                    include_legacy_gallery=(
                                        not bg_settings.quarantine_legacy_gallery
                                    ),
                                    cooldown_memory=bg_memory,
                                    session_id=session_id,
                                    recent_environment_fps=recent_env_fps,
                                    recent_creators=recent_creators,
                                    recent_recipes=recent_recipes,
                                    prefer_asset_ids=fresh_downloaded_ids,
                                )
                            else:
                                raise DirectionError(
                                    "insufficient_background_inventory: No cooldown-eligible "
                                    "unused background matched and discovery yielded no new asset."
                                ) from dir_err
                        else:
                            raise DirectionError(
                                "insufficient_background_inventory: No cooldown-eligible "
                                "unused background is available; cooldown was strictly enforced."
                            ) from dir_err
                    # Atomically reserve this source family so same-batch Reels cannot reuse it.
                    reserved = bg_memory.reserve(
                        session_id=session_id,
                        candidate_id=cid,
                        asset_id=brief.background.asset_id,
                        provider=brief.background.provider,
                        provider_asset_id=brief.background.asset_id,
                        source_url=brief.background.source_page,
                        creator=brief.background.creator,
                        media_kind="video"
                        if brief.background.mode == "moving_footage"
                        else "photo",
                        sha256=brief.background.asset_sha256,
                        fingerprint=bg_memory.get_fingerprint(brief.background.asset_id),
                    )
                    if reserved is None:
                        raise DirectionError(
                            f"Background {brief.background.asset_id} is reserved or under cooldown."
                        )
            except Exception as exc:
                self.store.record(
                    session_id,
                    "brief_background_music",
                    f"brief:{cid}",
                    "blocked",
                    {
                        "reason": str(exc)[:300],
                        "elapsed_seconds": round(time.perf_counter() - candidate_started, 4),
                    },
                )
                rejected += 1
                continue
            if not brief_path.is_file():
                _atomic_json(brief_path, brief.to_dict())
            if brief.background and brief.background.asset_id:
                used_background_ids.add(brief.background.asset_id)
                if brief.background.asset_sha256:
                    used_background_hashes.add(brief.background.asset_sha256.casefold())
                planned_recipe_id = str(brief.visual_treatment.get("recipe_id") or "")
                if planned_recipe_id:
                    recent_recipes.insert(0, planned_recipe_id)
                chosen_fp = bg_memory.get_fingerprint(brief.background.asset_id)
                if chosen_fp is not None:
                    recent_env_fps.insert(0, chosen_fp)
            staged_briefs.append(
                {
                    "cid": cid,
                    "item": item,
                    "brief": brief,
                    "brief_path": brief_path,
                    "prior_music": prior_music,
                    "music_ctx": MusicContext.from_brief(brief),
                    "candidate_started": candidate_started,
                }
            )

        # Speed optimization (zero behavior change): prefetch live music discovery concurrently
        # across all briefs instead of waiting sequentially for each Gemini + iTunes round-trip.
        prefetched_music: dict[str, Any] = {}
        if is_live_run:
            live_entries = [e for e in staged_briefs if e["prior_music"] is None]
            if len(live_entries) > 1:
                init_exc_ids = set(recent_music_ids)
                init_exc_idents = set(recent_music_idents)

                def _prefetch_music(entry: dict[str, Any]) -> tuple[str, Any]:
                    try:
                        disc = FreshMusicDiscovery(self.root)
                        return entry["cid"], disc.discover_for_context(
                            entry["music_ctx"],
                            exclude_track_ids=set(init_exc_ids),
                            exclude_identity_keys=set(init_exc_idents),
                            max_search_queries=2,
                        )
                    except Exception:
                        return entry["cid"], None

                with ThreadPoolExecutor(max_workers=min(4, len(live_entries))) as pool:
                    for p_cid, p_batch in pool.map(_prefetch_music, live_entries):
                        if p_batch is not None:
                            prefetched_music[p_cid] = p_batch

        for entry in staged_briefs:
            cid = entry["cid"]
            item = entry["item"]
            brief = entry["brief"]
            brief_path = entry["brief_path"]
            prior_music = entry["prior_music"]
            music_ctx = entry["music_ctx"]
            candidate_started = entry["candidate_started"]
            if prior_music is not None:
                music = prior_music
            else:
                candidate_tracks: list[Any] = []
                trending_ids: frozenset[str] = frozenset()
                used_fresh_only = False
                if is_live_run:
                    try:
                        batch = prefetched_music.get(cid)
                        if batch is None:
                            batch = music_discovery.discover_for_context(
                                music_ctx,
                                exclude_track_ids=set(recent_music_ids) | batch_music_ids,
                                exclude_identity_keys=set(recent_music_idents) | batch_music_idents,
                                max_search_queries=2,
                            )
                        trending_ids = batch.trending_track_ids
                        if batch.tracks:
                            candidate_tracks = list(batch.tracks)
                            # Do not let hundreds of cached old tracks drown out fresh picks!
                            if batch.ai_verified or len(candidate_tracks) >= 3:
                                used_fresh_only = True
                    except Exception:
                        pass
                if not used_fresh_only:
                    by_id = {t.track_id: t for t in music_store.tracks(curated_only=False)}
                    for fresh_t in candidate_tracks:
                        by_id[fresh_t.track_id] = fresh_t
                    candidate_tracks = list(by_id.values())
                rec_obj = music_engine.recommend(
                    music_ctx,
                    preferences=music_store.preferences(),
                    recent_styles=music_store.recent_primary_styles(limit=6),
                    tracks=tuple(candidate_tracks),
                    recent_track_ids=tuple(
                        dict.fromkeys(
                            (*recent_music_ids, *music_store.recently_selected_track_ids(limit=10))
                        )
                    ),
                    recent_artist_names=tuple(
                        dict.fromkeys(
                            (*recent_music_artists, *music_store.recent_primary_artists(limit=5))
                        )
                    ),
                    feedback_preferences=learned_music,
                    allow_live_discovered=True,
                    trending_track_ids=trending_ids,
                    recent_identity_keys=tuple(recent_music_idents),
                    exclude_track_ids=frozenset(batch_music_ids),
                    exclude_identity_keys=frozenset(batch_music_idents),
                )
                try:
                    music_store.save_recommendation(rec_obj)
                    for idx_opt, opt in enumerate(rec_obj.options[:3]):
                        if opt.track_title and opt.artist_name:
                            opt_tid = (
                                opt.option_id.rsplit("-track-", 1)[-1]
                                if "-track-" in opt.option_id
                                else opt.option_id
                            )
                            music_store.record_music_usage(
                                track_id=opt_tid,
                                title=opt.track_title,
                                artist=opt.artist_name,
                                reel_id=f"{cid}:{rec_obj.recommendation_id}:{idx_opt}",
                                source_type="live_ai_verified"
                                if used_fresh_only
                                else "live_discovery",
                            )
                except Exception:
                    pass
                music = rec_obj.to_dict()
                # Reserve ALL shown options (primary + alternatives) within this batch so two
                # Reels never display identical song alternatives.
                for shown_opt in music.get("options") or []:
                    if not shown_opt.get("track_title"):
                        continue
                    s_opt_id = str(shown_opt.get("option_id") or "")
                    if "-track-" in s_opt_id:
                        batch_music_ids.add(s_opt_id.rsplit("-track-", 1)[-1])
                    batch_music_idents.add(
                        f"{str(shown_opt.get('track_title', '')).strip().casefold()}|"
                        f"{str(shown_opt.get('artist_name', '')).strip().casefold()}"
                    )
                primary_opts = music.get("options") or []
                if primary_opts and primary_opts[0].get("track_title"):
                    p_opt = primary_opts[0]
                    opt_id = str(p_opt.get("option_id") or "")
                    if "-track-" in opt_id:
                        recent_music_ids.insert(0, opt_id.rsplit("-track-", 1)[-1])
                    recent_music_idents.insert(
                        0,
                        f"{str(p_opt.get('track_title', '')).strip().casefold()}|"
                        f"{str(p_opt.get('artist_name', '')).strip().casefold()}",
                    )
                    if p_opt.get("artist_name"):
                        recent_music_artists.insert(0, str(p_opt["artist_name"]).strip().casefold())
            fingerprint = fingerprint_from_record(
                item, background=asdict(brief.background), music=music
            )
            comparison = OriginalityEngine().evaluate(fingerprint, (*history, *prior_batch))
            original = {
                "decision": comparison.decision,
                "comparison_count": len(comparison.matches),
                "signal_count": sum(len(match.signals) for match in comparison.matches),
                "history_scope": (
                    "local_generated_evaluated_selected_exported_published_rejected_and_in_run"
                ),
            }
            prior_batch.append(fingerprint)
            assessment = quality_engine.assess_pre_render(
                AssessmentInput(
                    candidate_id=cid,
                    text=str(item["display_text"]),
                    language=str(item["language"]),
                    category=str(item.get("primary_category", "")),
                    tone=str(item.get("emotional_tone", "")),
                    reading_seconds=float(item.get("reading_time_seconds", 5)),
                    duration_seconds=brief.playback.duration_seconds,
                    background_description=brief.background.desired_subject,
                    background_eligible=brief.background.production_eligible,
                    background_provenance=_background_provenance_text(brief),
                    music_recommendation=music,
                    originality=original,
                    source_authorization_known=(brief.background.authorization_status != "unknown"),
                ),
                fingerprint=fingerprint,
                originality=OriginalityEngine(),
                history=(*history, *prior_batch[:-1]),
            )
            revision = hashlib.sha256(
                (cid + brief.brief_id + str(item["display_text"])).encode("utf-8")
            ).hexdigest()[:12]
            research_matches = _matching_research(
                research,
                str(item["language"]),
                ((str(item.get("primary_category", "")), str(item.get("format", ""))),),
            )
            candidate = CandidateRecord(
                candidate_id=cid,
                revision_id=f"{cid}:r-{revision}",
                text=str(item["display_text"]),
                language=str(item["language"]),
                script=str(item.get("script", "Latin")).title(),
                category=str(item.get("primary_category", "")),
                tone=str(item.get("emotional_tone", "")),
                writing_format=str(item.get("format", "")),
                lifecycle="evaluated",
                quality_assessment={**assessment.to_dict(), "revision_id": f"{cid}:r-{revision}"},
                originality=original,
                background=_ranking_background(brief.background),
                typography=asdict(brief.typography),
                music_recommendation=music,
                owner_preference=feedback.ranking_preference(
                    {
                        "language": str(item.get("language", "")),
                        "category": str(item.get("primary_category", "")),
                        "format": str(item.get("format", "")),
                        "tone": str(item.get("emotional_tone", "")),
                    },
                    preferences,
                ),
                research_support={
                    "corroborated_signal_count": len(research_matches),
                    "signals": research_matches,
                    "verified_sources": 0,
                    "limitation": (
                        "Research signals are public inspiration only and do not establish "
                        "current Instagram trends."
                    ),
                },
                render={"brief_path": str(brief_path)},
                source_authorized=brief.background.production_eligible,
            )
            prepared.append(candidate)
            creative_memory.save_fingerprint(fingerprint, state="evaluated")
            acq_source = (
                "fresh_discovery"
                if brief.background.asset_id in fresh_downloaded_ids
                else "unused_local_reserve"
            )
            self.store.record(
                session_id,
                "brief_background_music",
                f"brief:{cid}",
                "complete",
                {
                    "brief_path": str(brief_path),
                    "asset_id": brief.background.asset_id,
                    "provider": brief.background.provider,
                    "acquisition_source": acq_source,
                    "duplicate_check_status": "passed_family_cooldown_and_visual_dedup",
                    "mode": brief.background.mode,
                    "music_recommendation": music,
                    "elapsed_seconds": round(time.perf_counter() - candidate_started, 4),
                },
            )
            self.store.record(
                session_id,
                "validation_originality",
                f"assessment:{cid}",
                "complete",
                {"assessment": assessment.to_dict(), "originality": original},
            )
        return prepared, rejected

    def _shortlist(
        self, session_id: str, candidates: list[CandidateRecord]
    ) -> list[CandidateRecord]:
        started = time.perf_counter()
        policy = RankingPolicy.from_yaml(self.root / "config" / "ranking.yaml")
        ranking = RankingEngine(policy).rank(
            candidates,
            mode="evaluation",
            target_count=min(self.config.shortlist_count, len(candidates)),
            session_id=f"{session_id}:shortlist",
        )
        RankingStore(self.root).save_session(ranking)
        selected = set(ranking.selected_revision_ids)
        result = [item for item in candidates if item.revision_id in selected]
        self.store.record(
            session_id,
            "shortlist",
            "shortlist",
            "complete" if result else "blocked",
            {
                "ranking_session_id": ranking.session_id,
                "candidate_ids": [item.candidate_id for item in result],
                "scores": [asdict(row) for row in ranking.ranked_candidates],
                "elapsed_seconds": round(time.perf_counter() - started, 4),
            },
        )
        return result

    def _render_candidates(
        self, session_id: str, candidates: list[CandidateRecord], output: Path, mode: str
    ) -> list[CandidateRecord]:
        tools = resolve_media_tools()
        render_dir = output / "renders"
        render_dir.mkdir(exist_ok=True)
        cached_results: dict[str, CandidateRecord] = {}
        to_render: list[CandidateRecord] = []
        for candidate in candidates:
            prior = self.store.event(session_id, f"render:{candidate.candidate_id}")
            if prior and prior["status"] == "complete":
                path = Path(str(prior["payload"].get("path", "")))
                checks = prior["payload"].get("quality_assessment", {}).get("checks", [])
                decode_passed = any(
                    check.get("check_id") == "render.full_decode" and check.get("status") == "pass"
                    for check in checks
                )
                if (
                    path.is_file()
                    and path.stat().st_size
                    and _sha256(path) == prior["payload"].get("sha256")
                    and decode_passed
                ):
                    cached_results[candidate.candidate_id] = self._candidate_from_render(
                        candidate, prior["payload"]
                    )
                    continue
            to_render.append(candidate)

        def _render_worker(
            candidate: CandidateRecord,
        ) -> tuple[str, CandidateRecord | None, str, dict[str, Any]]:
            quality_engine = QualityEngine()
            brief_path = Path(str(candidate.render["brief_path"]))
            brief = CreativeBrief.from_json(brief_path.read_text(encoding="utf-8"))
            correction = None
            with ReelRenderer(self.root, tools) as renderer:
                try:
                    payload = self._render_once(
                        renderer, quality_engine, candidate, brief, brief_path, render_dir, tools
                    )
                except Exception as exc:
                    if self.config.max_rerenders_per_candidate and _is_layout_planning_failure(exc):
                        try:
                            before_checks = [
                                *candidate.quality_assessment.get("checks", []),
                                {
                                    "check_id": "visual.text_bounds",
                                    "dimension": "visual",
                                    "status": "fail",
                                    "critical": True,
                                    "message": str(exc)[:300],
                                },
                            ]
                            diagnosed = replace(
                                candidate,
                                quality_assessment={"checks": before_checks},
                            )
                            action = next(
                                (
                                    item
                                    for item in plan_corrections(
                                        diagnosed,
                                        session_id=session_id,
                                        attempt=1,
                                        max_attempts=self.config.max_correction_attempts,
                                    )
                                    if item.issue_id == "visual.text_bounds"
                                    and item.rerender_required
                                ),
                                None,
                            )
                            if action is None or not action.rerender_required:
                                raise PipelineError("No safe layout correction was available.")
                            adjusted = adjust_brief_typography(brief, action)
                            adjusted_path = brief_path.with_name(
                                f"{candidate.candidate_id}-revision-1.json"
                            )
                            _atomic_json(adjusted_path, adjusted.to_dict())
                            payload = self._render_once(
                                renderer,
                                quality_engine,
                                candidate,
                                adjusted,
                                adjusted_path,
                                render_dir,
                                tools,
                            )
                            observed = next(
                                (
                                    row
                                    for row in payload["quality_assessment"].get("checks", [])
                                    if row.get("check_id") == action.issue_id
                                ),
                                None,
                            )
                            verified = bool(
                                observed
                                and observed.get("status") == "pass"
                                and not _new_critical_failures(
                                    before_checks,
                                    payload["quality_assessment"].get("checks", []),
                                )
                            )
                            correction = {
                                "issue_id": action.issue_id,
                                "attempt": 1,
                                "status": "verified" if verified else "failed",
                                "before": before_checks,
                                "after": payload["quality_assessment"].get("checks", []),
                                "before_path": None,
                                "after_path": payload.get("path"),
                                "initial_error": str(exc)[:300],
                                "render_count": 2,
                                "provider_requests": 0,
                            }
                            payload["correction"] = correction
                            if verified:
                                revision_seed = candidate.revision_id + str(
                                    adjusted.typography.target_size_px
                                )
                                revision_hash = hashlib.sha256(revision_seed.encode()).hexdigest()[
                                    :12
                                ]
                                payload["revision_id"] = (
                                    f"{candidate.candidate_id}:r-{revision_hash}"
                                )
                                payload["parent_revision_id"] = candidate.revision_id
                                payload["brief_path"] = str(adjusted_path)
                        except Exception as correction_exc:
                            return (
                                candidate.candidate_id,
                                None,
                                "failed",
                                {
                                    "reason": str(correction_exc)[:400],
                                    "initial_layout_error": str(exc)[:300],
                                    "correction_status": "failed",
                                    "render_count": 1,
                                    "provider_requests": 0,
                                },
                            )
                    else:
                        return (
                            candidate.candidate_id,
                            None,
                            "failed",
                            {"reason": str(exc)[:400], "render_count": 0},
                        )
                if correction is None:
                    correction = payload.get("correction")
                assessment = payload["quality_assessment"]
                failed_layout = any(
                    item.get("status") == "fail"
                    and item.get("check_id")
                    in {"visual.text_bounds", "visual.safe_area", "visual.contrast"}
                    for item in assessment.get("checks", [])
                )
                if failed_layout and self.config.max_rerenders_per_candidate and correction is None:
                    diagnosed = replace(
                        candidate,
                        quality_assessment={
                            **assessment,
                            "revision_id": candidate.revision_id,
                        },
                    )
                    actions = plan_corrections(
                        diagnosed,
                        session_id=session_id,
                        attempt=1,
                        max_attempts=self.config.max_correction_attempts,
                    )
                    action = next(
                        (
                            item
                            for item in actions
                            if item.issue_id
                            in {"visual.text_bounds", "visual.safe_area", "visual.contrast"}
                            and item.rerender_required
                        ),
                        None,
                    )
                    if action:
                        try:
                            adjusted = adjust_brief_typography(brief, action)
                            adjusted_path = brief_path.with_name(
                                f"{candidate.candidate_id}-revision-1.json"
                            )
                            _atomic_json(adjusted_path, adjusted.to_dict())
                            revised_payload = self._render_once(
                                renderer,
                                quality_engine,
                                candidate,
                                adjusted,
                                adjusted_path,
                                render_dir,
                                tools,
                            )
                            observed = next(
                                (
                                    row
                                    for row in revised_payload["quality_assessment"].get(
                                        "checks", []
                                    )
                                    if row.get("check_id") == action.issue_id
                                ),
                                None,
                            )
                            new_critical_failures = _new_critical_failures(
                                assessment.get("checks", []),
                                revised_payload["quality_assessment"].get("checks", []),
                            )
                            verified = (
                                bool(observed and observed.get("status") == "pass")
                                and not new_critical_failures
                            )
                            correction = {
                                "issue_id": action.issue_id,
                                "attempt": 1,
                                "status": "verified" if verified else "failed",
                                "before": assessment.get("checks", []),
                                "after": revised_payload["quality_assessment"].get("checks", []),
                                "before_path": payload.get("path"),
                                "after_path": revised_payload.get("path"),
                                "render_count": 2,
                                "provider_requests": 0,
                            }
                            if verified:
                                revision_seed = candidate.revision_id + str(
                                    adjusted.typography.target_size_px
                                )
                                revision_hash = hashlib.sha256(revision_seed.encode()).hexdigest()[
                                    :12
                                ]
                                revision_id = f"{candidate.candidate_id}:r-{revision_hash}"
                                payload = {
                                    **revised_payload,
                                    "revision_id": revision_id,
                                    "parent_revision_id": candidate.revision_id,
                                    "brief_path": str(adjusted_path),
                                    "correction": correction,
                                }
                            else:
                                payload["correction"] = correction
                        except Exception as exc:
                            correction = {
                                "issue_id": action.issue_id,
                                "attempt": 1,
                                "status": "failed",
                                "reason": str(exc)[:300],
                                "render_count": 1,
                                "provider_requests": 0,
                            }
                actual = self._candidate_from_render(candidate, payload)
                return (
                    candidate.candidate_id,
                    actual,
                    "complete",
                    {**payload, "correction": correction},
                )

        # Speed optimization (zero behavior change): render shortlisted candidates concurrently
        # with up to 2 thread-local browser/FFmpeg workers while persisting events in order.
        fresh_results: dict[str, tuple[CandidateRecord | None, str, dict[str, Any]]] = {}
        if len(to_render) > 1:
            with ThreadPoolExecutor(max_workers=min(2, len(to_render))) as pool:
                for cid, actual, status, ev_payload in pool.map(_render_worker, to_render):
                    fresh_results[cid] = (actual, status, ev_payload)
        else:
            for cand in to_render:
                cid, actual, status, ev_payload = _render_worker(cand)
                fresh_results[cid] = (actual, status, ev_payload)

        rendered: list[CandidateRecord] = []
        for candidate in candidates:
            if candidate.candidate_id in cached_results:
                rendered.append(cached_results[candidate.candidate_id])
                continue
            actual, status, ev_payload = fresh_results[candidate.candidate_id]
            self.store.record(
                session_id,
                "render_assess",
                f"render:{candidate.candidate_id}",
                status,
                ev_payload,
            )
            if status == "complete" and actual is not None:
                rendered.append(actual)
        return rendered

    @staticmethod
    def _render_once(
        renderer: ReelRenderer,
        quality_engine: QualityEngine,
        candidate: CandidateRecord,
        brief: CreativeBrief,
        brief_path: Path,
        render_dir: Path,
        tools: Any,
    ) -> dict[str, Any]:
        from reelstudio.media.background_memory import BackgroundMemory
        from reelstudio.media.background_settings import load_background_settings
        from reelstudio.media.background_transform import transform_photo, transform_video
        from reelstudio.paths import find_project_root

        final_path = render_dir / f"{candidate.candidate_id}-{uuid.uuid4().hex[:8]}.mp4"
        transform_info: dict[str, Any] | None = None
        effective_brief = brief
        try:
            project_root = find_project_root(brief_path)
            bg_settings = load_background_settings(project_root)
            transform_enabled = bg_settings.creative_transform_enabled
            recent_recipes = BackgroundMemory(
                project_root,
                cooldown_reels=bg_settings.cooldown_reels,
                allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
            ).recent_recipes(limit=8)
        except Exception:
            transform_enabled = True
            recent_recipes = []

        if transform_enabled and Path(brief.background.source_path).is_file():
            preferred_recipe = str(brief.visual_treatment.get("recipe_id") or "") or None
            transform_dir = render_dir / "transformed"
            transform_dir.mkdir(exist_ok=True)
            seed = f"{candidate.candidate_id}:{brief.background.asset_id}"
            if brief.background.mode == "moving_footage":
                t_out = transform_dir / f"{candidate.candidate_id}-{uuid.uuid4().hex[:6]}.mp4"
                t_result = transform_video(
                    Path(brief.background.source_path),
                    t_out,
                    duration_seconds=brief.playback.duration_seconds,
                    category=brief.content.category,
                    emotional_tone=brief.content.emotional_tone,
                    preferred_recipe=preferred_recipe,
                    recent_recipes=recent_recipes,
                    seed=seed,
                    tools=tools,
                )
                effective_brief = replace(
                    brief,
                    background=replace(
                        brief.background,
                        source_path=str(t_result.output_path),
                    ),
                    playback=replace(
                        brief.playback,
                        trim_start_seconds=0.0,
                        trim_end_seconds=brief.playback.duration_seconds,
                        playback_speed=1.0,
                    ),
                    visual_treatment={
                        **brief.visual_treatment,
                        "recipe_id": t_result.recipe_id,
                        "recipe_label": t_result.recipe_label,
                        "origin_label": t_result.origin_label,
                        "techniques_applied": list(t_result.techniques_applied),
                        "transformed_background_path": str(t_result.output_path),
                        "transformed_background_sha256": t_result.transformed_sha256,
                        "pixel_mean_diff": t_result.pixel_mean_diff,
                        "transform_seconds": t_result.transform_seconds,
                        "trim_start_seconds": t_result.trim_start_seconds,
                        "playback_speed": t_result.playback_speed,
                        "grade": {},
                        "effects": {},
                    },
                )
            else:
                t_out = transform_dir / f"{candidate.candidate_id}-{uuid.uuid4().hex[:6]}.png"
                t_result = transform_photo(
                    Path(brief.background.source_path),
                    t_out,
                    category=brief.content.category,
                    emotional_tone=brief.content.emotional_tone,
                    background_mode=brief.background.mode,
                    preferred_recipe=preferred_recipe,
                    recent_recipes=recent_recipes,
                    seed=seed,
                )
                effective_brief = replace(
                    brief,
                    background=replace(
                        brief.background,
                        source_path=str(t_result.output_path),
                        dimensions=(1080, 1920),
                    ),
                    playback=replace(
                        brief.playback,
                        photo_motion=t_result.motion_plan.mode,
                        motion_start_scale=t_result.motion_plan.start_scale,
                        motion_end_scale=t_result.motion_plan.end_scale,
                        motion_start_focal=t_result.motion_plan.start_focal,
                        motion_end_focal=t_result.motion_plan.end_focal,
                    ),
                    visual_treatment={
                        **brief.visual_treatment,
                        "recipe_id": t_result.recipe_id,
                        "recipe_label": t_result.recipe_label,
                        "origin_label": t_result.origin_label,
                        "techniques_applied": list(t_result.techniques_applied),
                        "transformed_background_path": str(t_result.output_path),
                        "transformed_background_sha256": t_result.transformed_sha256,
                        "pixel_mean_diff": t_result.pixel_mean_diff,
                        "transform_seconds": t_result.transform_seconds,
                        "crop_anchor": list(t_result.crop_anchor),
                        "crop_zoom": t_result.crop_zoom,
                        "motion_plan": asdict(t_result.motion_plan),
                        "grade": {},
                        "effects": {},
                    },
                )
            transform_info = t_result.to_dict()
            # Keep source SHA256 intact in lineage while feeding transformed media to renderer.
            assert t_result.output_path.is_file()
            assert _sha256(t_result.output_path) == t_result.transformed_sha256

        request = composition_request(
            effective_brief,
            final_path,
            diagnostics_dir=render_dir / "diagnostics" / candidate.candidate_id,
        )
        render_started = time.perf_counter()
        render_result = renderer.render(request)
        measured_render_seconds = time.perf_counter() - render_started
        composition_path = final_path.with_suffix(".composition.json")
        composition = (
            json.loads(composition_path.read_text(encoding="utf-8"))
            if composition_path.is_file()
            else render_result.get("composition", {})
        )
        renderer_manifest = Path(str(render_result.get("metadata", "")))
        provenance = asdict(brief.background)
        _enrich_json_object(composition_path, "background_provenance", provenance)
        _enrich_json_object(renderer_manifest, "background_provenance", provenance)
        evidence_path = final_path.with_suffix(".quality-evidence.json")
        evidence = build_evidence(
            brief_path,
            composition_path,
            renderer_manifest,
            final_path,
            output_manifest=evidence_path,
            transformed_source_path=(
                Path(str(transform_info["output_path"])) if transform_info else None
            ),
        )
        assessment = quality_engine.assess_post_render(
            final_path,
            tools,
            candidate_id=candidate.candidate_id,
            expected_size=(1080, 1920),
            expected_duration=brief.playback.duration_seconds,
            background_mode=brief.background.mode,
            reading_seconds=brief.content.reading_time_seconds,
            text_visible_seconds=brief.playback.duration_seconds,
            evidence=evidence.to_dict(),
        )
        license_name = brief.background.license_name
        modification_status = (
            "license permits adaptations; check applicable attribution and third-party rights"
            if license_name.casefold().startswith(("cc0", "cc by "))
            or "pixabay content license" in license_name.casefold()
            or "pexels license" in license_name.casefold()
            else "modification permission not established"
        )
        return {
            "path": str(final_path),
            "composition_path": str(composition_path),
            "composition": composition,
            "quality_assessment": assessment.to_dict(),
            "render_seconds": render_result.get("elapsed_seconds", measured_render_seconds),
            "mode": brief.background.mode,
            "brief_path": str(brief_path),
            "render_count": 1,
            "sha256": _sha256(final_path),
            "visual_treatment": effective_brief.visual_treatment,
            "transformation_lineage": {
                "source_asset_id": brief.background.asset_id,
                "source_sha256": brief.background.asset_sha256,
                "source_provider": brief.background.provider,
                "source_url": brief.background.source_page,
                "creator": brief.background.creator,
                "license": license_name,
                "license_url": brief.background.license_url,
                "modification_permission_status": modification_status,
                "origin_label": (
                    transform_info.get("origin_label")
                    if transform_info
                    else "unmodified_external_source"
                ),
                "recipe_id": transform_info.get("recipe_id") if transform_info else None,
                "transformed_background_sha256": (
                    transform_info.get("transformed_sha256") if transform_info else None
                ),
                "transformed_background_consumed": bool(transform_info),
                "techniques_applied": (
                    transform_info.get("techniques_applied") if transform_info else []
                ),
                "treatment": effective_brief.visual_treatment,
                "derived_render_sha256": _sha256(final_path),
                "production_eligible": brief.background.production_eligible,
            },
            "quality_evidence_path": str(evidence_path),
        }

    @staticmethod
    def _candidate_from_render(
        candidate: CandidateRecord, payload: dict[str, Any]
    ) -> CandidateRecord:
        assessment = payload.get("quality_assessment", {})
        pre_checks = candidate.quality_assessment.get("checks", [])
        post_checks = assessment.get("checks", [])
        revision_id = payload.get("revision_id", candidate.revision_id)
        combined_checks = _unique_checks([*pre_checks, *post_checks])
        combined = {
            **assessment,
            "revision_id": revision_id,
            "checks": combined_checks,
            "originality_status": _aggregate_check_status(combined_checks, "originality"),
            "pre_render_decision": candidate.quality_assessment.get("decision"),
            "post_render_decision": assessment.get("decision"),
            "stage": "post_render",
        }
        composition = payload.get("composition", {})
        return CandidateRecord(
            **{
                **candidate.to_dict(),
                "quality_assessment": combined,
                "revision_id": revision_id,
                "parent_revision_id": payload.get(
                    "parent_revision_id", candidate.parent_revision_id
                ),
                "render": {
                    **candidate.render,
                    "brief_path": payload.get("brief_path", candidate.render.get("brief_path")),
                    "path": str(payload.get("path", "")),
                    "composition_path": str(payload.get("composition_path", "")),
                    "composition": composition,
                    "render_seconds": payload.get("render_seconds", 0),
                    "mode": payload.get("mode", "unknown"),
                    "quality_evidence_path": payload.get("quality_evidence_path"),
                    "sha256": payload.get("sha256"),
                    "visual_treatment": payload.get("visual_treatment"),
                    "transformation_lineage": payload.get("transformation_lineage"),
                },
                "typography": composition.get("selected", candidate.typography),
                "lifecycle": "evaluated",
            }
        )

    def _packages(
        self, session_id: str, selected: list[CandidateRecord], ranking: Any, output: Path
    ) -> list[str]:
        packages = []
        rows = {item.revision_id: item for item in ranking.ranked_candidates}
        preflight = self.store.event(session_id, "preflight")
        plan = preflight.get("payload", {}).get("plan", {}) if preflight else {}
        generation_mode = (
            "fresh_generation"
            if plan.get("live_generation") is True
            else "saved_candidate_evaluation"
            if plan.get("live_generation") is False
            else "unknown"
        )
        creative_memory = CreativeMemory(self.root)
        # Resolve captions for finalized selected Reels in ONE single batched request (never for
        # rejected candidates, never failing video generation if caption generation fails!).
        from reelstudio.creativity.captions import CaptionStore, generate_captions_batch
        from reelstudio.media.attribution import resolve_background_credits

        caption_store = CaptionStore(self.root)
        is_live_caps = plan.get("live_generation") is True
        captions_by_rev: dict[str, dict[str, Any]] = {}
        need_caps: list[dict[str, str]] = []
        for candidate in selected:
            cached = caption_store.get(candidate.candidate_id, candidate.revision_id)
            if cached and cached.get("status") == "ready":
                captions_by_rev[candidate.revision_id] = cached
                continue
            by_text = caption_store.find_by_text(candidate.candidate_id, candidate.text)
            if by_text and by_text.get("status") == "ready":
                captions_by_rev[candidate.revision_id] = by_text
                caption_store.save(
                    candidate.candidate_id,
                    candidate.revision_id,
                    candidate.text,
                    candidate.language,
                    by_text,
                )
                continue
            need_caps.append(
                {
                    "id": candidate.revision_id,
                    "language": candidate.language,
                    "category": candidate.category,
                    "tone": candidate.tone,
                    "text": candidate.text,
                }
            )
        if need_caps:
            try:
                cap_client = load_intelligence_client(self.root) if is_live_caps else None
                generated_caps, _cap_meta = generate_captions_batch(
                    cap_client,
                    need_caps,
                    offline=not is_live_caps,
                    recent_captions=caption_store.recent_captions(limit=24),
                )
                for candidate in selected:
                    if candidate.revision_id in generated_caps:
                        payload_cap = generated_caps[candidate.revision_id]
                        captions_by_rev[candidate.revision_id] = payload_cap
                        caption_store.save(
                            candidate.candidate_id,
                            candidate.revision_id,
                            candidate.text,
                            candidate.language,
                            payload_cap,
                        )
            except Exception:
                pass
        for candidate in selected:
            source = Path(str(candidate.render.get("path", "")))
            if not source.is_file():
                continue
            revision_key = hashlib.sha256(candidate.revision_id.encode()).hexdigest()[:12]
            folder = output / "packages" / candidate.candidate_id / revision_key
            folder.mkdir(parents=True, exist_ok=True)
            video = folder / "reel.mp4"
            if not video.is_file() or _sha256(video) != _sha256(source):
                temp = folder / "reel.partial.mp4"
                shutil.copyfile(source, temp)
                temp.replace(video)
            frame = decode_frame(video, 3.0, resolve_media_tools())
            frame_path = folder / "preview.jpg"
            frame_temp = frame_path.with_name("preview.partial.jpg")
            frame.resize((360, 640), Image.Resampling.LANCZOS).save(frame_temp, quality=91)
            frame_temp.replace(frame_path)
            ranking_row = rows[candidate.revision_id]
            manifest = {
                "schema_version": 1,
                "session_id": session_id,
                "candidate_id": candidate.candidate_id,
                "revision_id": candidate.revision_id,
                "generation_mode": generation_mode,
                "mode": ranking.mode,
                "production_eligible": ranking_row.gate.production_eligible,
                "selection_status": "evaluation_selected"
                if ranking.mode == "evaluation"
                else "production_selected",
                "text": candidate.text,
                "language": candidate.language,
                "script": candidate.script,
                "category": candidate.category,
                "tone": candidate.tone,
                "writing_format": candidate.writing_format,
                "background": candidate.background,
                "background_evidence": {
                    "provider": (candidate.background or {}).get("provider"),
                    "asset_id": (candidate.background or {}).get("asset_id"),
                    "acquisition_source": (
                        (self.store.event(session_id, f"brief:{candidate.candidate_id}") or {})
                        .get("payload", {})
                        .get("acquisition_source", "unknown")
                    ),
                    "duplicate_check_status": "passed_family_cooldown_and_visual_dedup",
                    "previously_consumed": False,
                },
                "typography": candidate.typography,
                "music_recommendation": candidate.music_recommendation,
                "visual_treatment": candidate.render.get("visual_treatment"),
                "transformation_lineage": candidate.render.get("transformation_lineage"),
                "background_credits": resolve_background_credits(
                    candidate.background,
                    transformation_lineage=candidate.render.get("transformation_lineage"),
                ),
                "captions": captions_by_rev.get(candidate.revision_id)
                or {
                    "status": "unavailable",
                    "options": [],
                    "message": (
                        "Captions temporarily unavailable; retry safely without re-rendering."
                    ),
                },
                "quality_assessment": candidate.quality_assessment,
                "originality": candidate.originality,
                "ranking": asdict(ranking_row),
                "warnings": [*ranking_row.gate.reasons, *ranking_row.gate.uncertain],
                "artifacts": {
                    "video": "reel.mp4",
                    "preview": "preview.jpg",
                    "brief": str(candidate.render.get("brief_path", "")),
                    "quality_evidence": str(candidate.render.get("quality_evidence_path", "")),
                    "sha256": _sha256(video),
                },
                "audio_policy": "silent MP4; owner locates and adds eligible music manually",
            }
            _atomic_json(folder / "manifest.json", manifest)
            if creative_memory.get(candidate.candidate_id) is not None:
                creative_memory.record_state(
                    candidate.candidate_id, "selected", "Selected in pipeline package."
                )
            # Commit permanent cooldown usage memory for every finalized selected Reel.
            try:
                from reelstudio.media.background_memory import BackgroundMemory
                from reelstudio.media.background_settings import load_background_settings

                bg_settings = load_background_settings(self.root)
                bg_memory = BackgroundMemory(
                    self.root,
                    cooldown_reels=bg_settings.cooldown_reels,
                    allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
                )
                bg_info = candidate.background or {}
                lineage = candidate.render.get("transformation_lineage") or {}
                if bg_info.get("asset_id"):
                    bg_memory.commit_usage(
                        asset_id=str(bg_info["asset_id"]),
                        provider=str(bg_info.get("provider") or "unknown"),
                        provider_asset_id=str(bg_info["asset_id"]),
                        source_url=str(
                            bg_info.get("source_page") or bg_info.get("provenance") or ""
                        ),
                        creator=str(bg_info.get("creator") or ""),
                        media_kind="video"
                        if str(bg_info.get("mode", "")).startswith("moving")
                        else "photo",
                        sha256=str(bg_info.get("asset_sha256") or "") or None,
                        fingerprint=bg_memory.get_fingerprint(str(bg_info["asset_id"])),
                        reel_id=f"{candidate.candidate_id}:{candidate.revision_id}",
                        session_id=session_id,
                        candidate_id=candidate.candidate_id,
                        usage_type="completed_reel",
                        source_mode=str(bg_info.get("mode") or ""),
                        transformation_recipe=str(lineage.get("recipe_id") or ""),
                        transformed_sha256=str(lineage.get("transformed_background_sha256") or ""),
                    )
            except Exception:
                pass
            # Commit permanent music cooldown memory for every finalized selected Reel.
            try:
                from reelstudio.music.store import MusicStore

                m_rec = candidate.music_recommendation or {}
                m_opts = m_rec.get("options") or []
                if m_opts and m_opts[0].get("track_title"):
                    m_opt = m_opts[0]
                    m_opt_id = str(m_opt.get("option_id") or "")
                    m_track_id = (
                        m_opt_id.rsplit("-track-", 1)[-1]
                        if "-track-" in m_opt_id
                        else f"apple-in-{m_opt.get('metadata_source_id') or ''}"
                    )
                    MusicStore(self.root).record_music_usage(
                        track_id=m_track_id,
                        title=str(m_opt["track_title"]),
                        artist=str(m_opt.get("artist_name") or ""),
                        reel_id=f"{candidate.candidate_id}:{candidate.revision_id}",
                        source_type=str(m_opt.get("metadata_source") or "live_discovery"),
                    )
            except Exception:
                pass
            packages.append(str(folder))
        # Release any leftover uncommitted reservations (e.g. shortlisted/unselected candidates).
        try:
            from reelstudio.media.background_memory import BackgroundMemory
            from reelstudio.media.background_settings import load_background_settings

            bg_settings = load_background_settings(self.root)
            BackgroundMemory(
                self.root,
                cooldown_reels=bg_settings.cooldown_reels,
                allow_reuse_after_cooldown=bg_settings.allow_reuse_after_cooldown,
            ).release_session_reservations(session_id)
        except Exception:
            pass
        # Clean up dead unselected working renders. Raw backgrounds stay until Approve/Reject
        # so Transformation & Typography regeneration work on the untouched original source.
        try:
            from reelstudio.media.storage_policy import cleanup_unselected_renders

            selected_cids = {str(c.candidate_id) for c in selected}
            cleanup_unselected_renders(
                self.root, session_id=session_id, selected_candidate_ids=selected_cids
            )
        except Exception:
            pass
        return packages

    def _knowledge_research(self) -> dict[str, Any]:
        try:
            kb = query_knowledge(self.root, {}, limit=20)
            kb_status = str(kb.get("status", "unknown"))
            connection = connect_database(self.root)
            try:
                snapshot = knowledge_status(connection)
                kb_profiles = int(snapshot.get("profile_count", 0))
                kb_status = "ready" if snapshot.get("built") else str(kb.get("status", "not_built"))
            finally:
                connection.close()
        except Exception:
            kb_status = "unavailable"
            kb_profiles = 0
        research_items = []
        try:
            from reelstudio.research.store import ResearchStore
            from reelstudio.research.trends import TrendMemory, classify_trend_signals

            research_store = ResearchStore(self.root)
            memory = TrendMemory(research_store).list()
            memory_keys = {
                (str(item["provider"]), str(item["category"]), str(item["language"])): item
                for item in memory
            }
            live_evidence = research_store.evidence_all()
            signals = classify_trend_signals(live_evidence)
            for signal in signals:
                key = (signal.provider, signal.category, signal.language)
                stored = memory_keys.get(key)
                if (
                    stored
                    and signal.provider != "meta"
                    and signal.state in {"emerging_candidate", "search_interest_signal"}
                    and signal.unique_sources >= 2
                    and int(stored.get("source_count", 0)) >= 2
                ):
                    research_items.append(
                        {
                            "provider": signal.provider,
                            "category": signal.category,
                            "language": signal.language,
                            "state": signal.state,
                            "source_count": signal.unique_sources,
                            "last_observed_at": signal.last_observed_at,
                            "explanation": signal.explanation,
                            "limitation": signal.limitation,
                        }
                    )
        except (OSError, ValueError, TypeError):
            research_items = []
        return {
            "knowledge_base_status": kb_status,
            "knowledge_profiles": kb_profiles,
            "corroborated_cached_research_signals": research_items,
            "research_fallback": "evergreen Creative Knowledge Base and local creative rules",
            "meta_analytics_used": False,
        }

    def _production_blockers(self) -> tuple[str, ...]:
        assets = BackgroundLibrary(self.root).list()
        authorized = [
            item
            for item in assets
            if item.production_eligible
            and item.review_status == "accepted"
            and item.file_path
            and Path(item.file_path).is_file()
        ]
        if not authorized:
            return (
                "no owner-accepted, production-authorized local background is available",
                "music availability and usage authorization require manual verification",
            )
        return ()

    def _session_dir(self, session_id: str) -> Path:
        return self.root / "references" / "reports" / "pipeline" / "phase19-review" / session_id

    def _finish(
        self,
        session_id: str,
        mode: str,
        status: str,
        generated: int,
        rejected: int,
        shortlisted: int,
        rendered: int,
        selected: int,
        provider_requests: int,
        output: Path,
        warnings: list[str],
    ) -> PipelineResult:
        session = self.store.session(session_id) or {}
        elapsed, session_age = _elapsed_metrics(
            session.get("created_at"), self.started, datetime.now(UTC), time.perf_counter()
        )
        state = {
            "output_directory": str(output),
            "generated": generated,
            "rejected": rejected,
            "shortlisted": shortlisted,
            "rendered": rendered,
            "selected": selected,
            "provider_requests": provider_requests,
            "provider_usage": self.provider_usage,
            "elapsed_seconds": elapsed,
            "session_age_seconds": session_age,
            "active_stage_seconds": _active_stage_seconds(self.store.events(session_id)),
            "warnings": warnings,
        }
        self.store.finish(session_id, status, state)
        gallery = (
            self.root / "references" / "reports" / "pipeline" / "phase19-review" / "index.html"
        )
        from reelstudio.pipeline.gallery import write_pipeline_gallery

        write_pipeline_gallery(self.root, session_id)
        return PipelineResult(
            session_id,
            mode,  # type: ignore[arg-type]
            status,
            generated,
            rejected,
            shortlisted,
            rendered,
            selected,
            provider_requests,
            elapsed,
            output,
            gallery,
            tuple(warnings),
        )


def _load_config(path: Path) -> PipelineConfig:
    import yaml

    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Pipeline config must be a YAML object.")
    return PipelineConfig(
        schema_version=int(raw.get("schema_version", 1)),
        candidates_per_language=int(raw.get("candidates_per_language", 3)),
        shortlist_count=int(raw.get("shortlist_count", 3)),
        render_limit=int(raw.get("render_limit", 3)),
        final_count=int(raw.get("final_count", 2)),
        max_correction_attempts=int(raw.get("max_correction_attempts", 1)),
        max_rerenders_per_candidate=int(raw.get("max_rerenders_per_candidate", 1)),
    )


def _validate_run_preferences(values: dict[str, str]) -> dict[str, str]:
    allowed = {"language", "category", "format", "tone", "background_mode"}
    if set(values) - allowed:
        raise ValueError("Run preferences contain unsupported fields.")
    normalized = {}
    for key, value in values.items():
        if not isinstance(value, str) or len(value) > 80:
            raise ValueError("Run preference values must be short text values.")
        cleaned = value.strip()
        if not cleaned or cleaned.casefold() == "automatic":
            continue
        normalized[key] = cleaned
    if "language" in normalized and normalized["language"] not in {
        "English",
        "Hindi",
        "Hinglish",
    }:
        raise ValueError("Custom language must be English, Hindi, or Hinglish.")
    if "background_mode" in normalized and normalized["background_mode"] not in {
        "static_photo",
        "animated_photo",
        "moving_footage",
    }:
        raise ValueError("Custom background mode is unsupported.")
    return normalized


def _format_instruction(value: str) -> str:
    mapping = {
        "one_liner": "one-liner",
        "short_expression": "short expression",
        "multiline": "short multiline",
        "POV": "short POV expression",
        "shayari": "concise natural shayari",
        "dialogue": "short natural dialogue",
        "observation": "concise observation",
        "question": "thoughtful question",
    }
    return mapping.get(value, value)


def _normalize_match_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def _matches_preferences(candidate: dict[str, Any], preferences: dict[str, str]) -> bool:
    if "language" in preferences:
        if str(candidate.get("language") or "").casefold() != preferences["language"].casefold():
            return False
    if "category" in preferences:
        if (
            str(candidate.get("primary_category") or "").casefold()
            != preferences["category"].casefold()
        ):
            return False
    if "format" in preferences:
        want = _normalize_match_token(_format_instruction(preferences["format"]))
        raw_want = _normalize_match_token(preferences["format"])
        got = _normalize_match_token(str(candidate.get("format") or ""))
        if not got or (
            raw_want not in got
            and want not in got
            and not any(tok in got for tok in want.split() if len(tok) >= 4)
        ):
            return False
    if "tone" in preferences:
        want_tone = _normalize_match_token(preferences["tone"])
        got_tone = _normalize_match_token(str(candidate.get("emotional_tone") or ""))
        if want_tone not in got_tone:
            return False
    return True


def _atomic_json(path: Path, value: dict[str, Any]) -> None:
    temp = path.with_suffix(path.suffix + ".partial")
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(path)


def _enrich_json_object(path: Path, key: str, value: dict[str, Any]) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    data[key] = value
    _atomic_json(path, data)


def _ranking_background(background: Any) -> dict[str, Any]:
    value = asdict(background)
    value["provenance"] = background.source_page or None
    value["authorized"] = background.production_eligible is True
    return value


def _background_provenance_text(brief: CreativeBrief) -> str:
    background = brief.background
    values = (
        background.asset_id,
        background.asset_sha256,
        background.provider,
        background.source_page,
        background.creator,
        background.license_name,
        background.license_url,
        background.review_status,
        background.authorization_status,
    )
    return "; ".join(str(value) for value in values if value)


def _learned_music_weights(summary: dict[str, Any]) -> dict[str, float]:
    """Return small, evidence-thresholded adjustments for the existing catalog ranking."""
    result: dict[str, float] = {}
    for item in summary.get("learned_preferences", []):
        if (
            not isinstance(item, dict)
            or item.get("dimension") not in {"music:music_track", "music:music_artist"}
            or int(item.get("support", 0)) < 2
        ):
            continue
        label = str(item.get("trait", "")).casefold()
        if not label:
            continue
        delta = max(-0.06, min(0.06, (float(item.get("mean_rating", 3)) - 3) * 0.025))
        if item["dimension"] == "music:music_track":
            result[label] = delta
        else:
            result[f"artist:{label}"] = delta
    return result


def _unique_checks(checks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[tuple[str, str, str], dict[str, Any]] = {}
    for check in checks:
        key = (
            str(check.get("check_id", "")),
            str(check.get("status", "")),
            json.dumps(check.get("evidence", {}), ensure_ascii=False, sort_keys=True),
        )
        unique[key] = check
    return list(unique.values())


def _aggregate_check_status(checks: list[dict[str, Any]], dimension: str) -> str:
    """Recompute a dimension status when pre- and post-render checks are combined."""
    selected = [
        item
        for item in checks
        if item.get("dimension") == dimension and item.get("applicability") != "not_applicable"
    ]
    if any(item.get("critical") is True and item.get("status") == "fail" for item in selected):
        return "fail"
    if any(
        item.get("applicability") == "required"
        and item.get("status") in {"not_assessed", "review_required"}
        for item in selected
    ):
        return "review_required"
    if any(item.get("status") == "warning" for item in selected):
        return "warning"
    if any(item.get("status") == "review_required" for item in selected):
        return "review_required"
    return (
        "pass" if any(item.get("status") != "not_assessed" for item in selected) else "not_assessed"
    )


def _is_layout_planning_failure(error: Exception) -> bool:
    message = str(error).casefold()
    return (
        "no layout satisfied text-fit" in message
        or "automatic placement regions conflict" in message
    )


def _new_critical_failures(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> bool:
    """Return whether reassessment introduced a critical failure absent before."""

    def signature(row: dict[str, Any]) -> tuple[str, str]:
        return str(row.get("check_id", "")), str(row.get("dimension", ""))

    previous = {
        signature(row) for row in before if row.get("critical") and row.get("status") == "fail"
    }
    revised = {
        signature(row) for row in after if row.get("critical") and row.get("status") == "fail"
    }
    return bool(revised - previous)


def _candidate_lifecycle(
    events: list[dict[str, Any]], records: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    by_id = {
        str(item["candidate_id"]): item for item in records if item.get("candidate_id") is not None
    }
    summary = next(
        (event["payload"] for event in events if event["operation_key"] == "generation:summary"),
        {},
    )
    ids = [str(value) for value in summary.get("candidate_ids", [])]
    shortlist_event = next(
        (event["payload"] for event in events if event["operation_key"] == "shortlist"), {}
    )
    shortlist_ids = set(shortlist_event.get("candidate_ids", []))
    score_rows = {
        row.get("candidate_id"): row
        for row in shortlist_event.get("scores", [])
        if isinstance(row, dict)
    }
    rendered_events = {
        event["operation_key"].removeprefix("render:"): event
        for event in events
        if event["operation_key"].startswith("render:")
    }
    brief_events = {
        event["operation_key"].removeprefix("brief:"): event
        for event in events
        if event["operation_key"].startswith("brief:")
    }
    assessment_events = {
        event["operation_key"].removeprefix("assessment:"): event["payload"].get("assessment", {})
        for event in events
        if event["operation_key"].startswith("assessment:") and event["status"] == "complete"
    }
    selected: dict[str, dict[str, Any]] = {}
    package_event = next((event for event in events if event["operation_key"] == "package"), None)
    if package_event:
        for folder in package_event["payload"].get("packages", []):
            path = Path(str(folder)) / "manifest.json"
            try:
                manifest = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            selected[str(manifest.get("candidate_id", ""))] = manifest
    lifecycle = []
    for candidate_id in ids:
        candidate = by_id.get(candidate_id, {})
        brief = brief_events.get(candidate_id)
        render = rendered_events.get(candidate_id)
        correction = render.get("payload", {}).get("correction") if render else None
        score = score_rows.get(candidate_id, {})
        manifest = selected.get(candidate_id)
        assessment = assessment_events.get(candidate_id, {})
        decision = str(assessment.get("decision", "not_assessed"))
        rejection = list(candidate.get("rejection_reasons", []))
        if brief and brief["status"] == "blocked":
            rejection.extend([str(brief["payload"].get("reason", "brief blocked"))])
        lifecycle.append(
            {
                "candidate_id": candidate_id,
                "language": candidate.get("language"),
                "category": candidate.get("primary_category"),
                "content_status": candidate.get("record_status", "missing"),
                "validated": candidate_id in assessment_events and decision != "fail",
                "validation_decision": decision,
                "validation_missing_evidence": assessment.get("missing_evidence", []),
                "shortlisted": candidate_id in shortlist_ids,
                "rank": score.get("rank"),
                "rank_score": score.get("score"),
                "selection_reason": score.get("rationale", []),
                "render_status": render.get("status") if render else "not_run",
                "rendered": bool(
                    render
                    and render["status"] == "complete"
                    and Path(str(render["payload"].get("path", ""))).is_file()
                ),
                "corrected": bool(correction and correction.get("status") == "verified"),
                "correction": correction,
                "evaluation_selected": manifest is not None,
                "production_eligible": bool(
                    manifest and manifest.get("production_eligible") is True
                ),
                "rejection_reasons": rejection,
                "failure": (
                    render.get("payload", {}).get("reason")
                    if render and render["status"] != "complete"
                    else brief.get("payload", {}).get("reason")
                    if brief and brief["status"] == "blocked"
                    else None
                ),
            }
        )
    return lifecycle


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _usage_from_events(events: list[dict[str, Any]]) -> dict[str, int]:
    completed = [
        event
        for event in events
        if event["stage"] == "generation"
        and event["operation_key"] != "generation:summary"
        and event["status"] == "complete"
    ]
    return {
        "requests": len(completed),
        "reported_input_tokens": sum(
            int(event["payload"].get("reported_input_tokens") or 0) for event in completed
        ),
        "reported_output_tokens": sum(
            int(event["payload"].get("reported_output_tokens") or 0) for event in completed
        ),
    }


def _active_stage_seconds(events: list[dict[str, Any]]) -> float:
    seconds = 0.0
    for event in events:
        payload = event.get("payload", {})
        if event["stage"] == "generation":
            seconds += float(payload.get("latency_seconds") or 0)
        elif event["stage"] == "brief_background_music":
            seconds += float(payload.get("elapsed_seconds") or 0)
        elif event["stage"] == "shortlist":
            seconds += float(payload.get("elapsed_seconds") or 0)
        elif event["stage"] == "render_assess":
            seconds += float(payload.get("render_seconds") or 0)
            seconds += float(payload.get("quality_assessment", {}).get("elapsed_seconds") or 0)
        elif event["stage"] == "package":
            seconds += float(payload.get("elapsed_seconds") or 0)
    return round(seconds, 3)


def _elapsed_metrics(
    created_at: object, started_perf_counter: float, now_utc: datetime, current_perf_counter: float
) -> tuple[float, float | None]:
    """Return current invocation duration separately from total persisted session age."""
    elapsed = round(max(0.0, current_perf_counter - started_perf_counter), 3)
    try:
        created = datetime.fromisoformat(str(created_at))
        if created.tzinfo is None:
            created = created.replace(tzinfo=UTC)
        session_age = round(max(0.0, (now_utc - created.astimezone(UTC)).total_seconds()), 3)
    except (TypeError, ValueError):
        session_age = None
    return elapsed, session_age


def _diverse_generation_slots(
    language: str,
    history: list[dict[str, Any]],
    session_id: str,
    *,
    preferences: dict[str, str] | None = None,
) -> tuple[dict[str, str], ...]:
    """Choose distinct low-repetition category x technique x length slots.

    Strictly honors explicit Custom preferences (category / format / tone) without override.
    """
    from reelstudio.creativity.techniques import select_adaptive_assignments

    if language not in _DIVERSITY_POOLS:
        raise PipelineError(f"No creative diversity pool exists for {language}.")
    prefs = dict(preferences or {})
    if prefs.get("format"):
        prefs["format"] = _format_instruction(prefs["format"])
    return select_adaptive_assignments(
        language,
        history,
        session_id,
        preferences=prefs,
        count=3,
    )


def _matching_research(
    research: dict[str, Any],
    language: str,
    slots: tuple[tuple[str, str], ...],
) -> list[dict[str, Any]]:
    categories = {category.casefold() for category, _ in slots}
    return [
        item
        for item in research.get("corroborated_cached_research_signals", [])
        if str(item.get("category", "")).casefold() in categories
        and str(item.get("language", "")).casefold() == language.casefold()
        and int(item.get("source_count", 0)) >= 2
    ]
