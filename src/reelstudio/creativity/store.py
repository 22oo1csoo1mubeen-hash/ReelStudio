"""Private, resumable persistence for generated content and evaluation runs."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from reelstudio.creativity.models import ContentCandidate


class ContentStore:
    def __init__(self, root: Path) -> None:
        self.path = root / "data" / "intelligence.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS content_runs (
                run_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, task_key TEXT NOT NULL,
                status TEXT NOT NULL, provider TEXT, model TEXT, latency_seconds REAL,
                reported_input_tokens INTEGER, reported_output_tokens INTEGER,
                error_code TEXT, metadata_json TEXT NOT NULL DEFAULT '{}')"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS content_candidates (
                candidate_id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES content_runs(run_id),
                status TEXT NOT NULL, candidate_json TEXT NOT NULL,
                rejection_json TEXT NOT NULL DEFAULT '[]')"""
            )
        self._migrate_legacy_local_budget_run()

    def _migrate_legacy_local_budget_run(self) -> None:
        """Keep the saved English run ID when applying the smaller resume-aware batch plan."""
        with self.connect() as db:
            if db.execute(
                "SELECT 1 FROM content_runs WHERE task_key=? LIMIT 1",
                ("phase10-eval:live:english:batch-1",),
            ).fetchone():
                return
            row = db.execute(
                """SELECT run_id,metadata_json FROM content_runs
                   WHERE task_key='phase10-eval:live:english' AND status='failed'
                     AND error_code='local_token_budget'
                   ORDER BY created_at DESC LIMIT 1"""
            ).fetchone()
            if row:
                metadata = json.loads(row["metadata_json"])
                metadata["resume_strategy"] = "single-batch-18"
                db.execute(
                    "UPDATE content_runs SET task_key=?,metadata_json=? WHERE run_id=?",
                    (
                        "phase10-eval:live:english:batch-1",
                        json.dumps(metadata, ensure_ascii=False),
                        row["run_id"],
                    ),
                )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def start(self, run_id: str, created_at: str, task_key: str, metadata: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO content_runs(run_id,created_at,task_key,status,metadata_json)
                   VALUES(?,?,?,?,?) ON CONFLICT(run_id) DO UPDATE SET
                   task_key=excluded.task_key,status='running',metadata_json=excluded.metadata_json""",
                (run_id, created_at, task_key, "running", json.dumps(metadata, ensure_ascii=False)),
            )

    def resumable_run_id(self, task_key: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                """SELECT run_id FROM content_runs WHERE task_key=?
                   AND status IN ('failed','partial','running')
                   ORDER BY created_at DESC LIMIT 1""",
                (task_key,),
            ).fetchone()
        return str(row[0]) if row else None

    def finish(
        self,
        run_id: str,
        *,
        status: str,
        provider: str | None = None,
        model: str | None = None,
        latency_seconds: float | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        error_code: str | None = None,
    ) -> None:
        with self.connect() as db:
            db.execute(
                """UPDATE content_runs SET status=?,provider=?,model=?,latency_seconds=?,
                reported_input_tokens=?,reported_output_tokens=?,error_code=? WHERE run_id=?""",
                (
                    status,
                    provider,
                    model,
                    latency_seconds,
                    input_tokens,
                    output_tokens,
                    error_code,
                    run_id,
                ),
            )

    def save_candidate(
        self, candidate: ContentCandidate, *, status: str, rejections: tuple[str, ...] = ()
    ) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO content_candidates(candidate_id,run_id,status,"
                "candidate_json,rejection_json) VALUES(?,?,?,?,?)",
                (
                    candidate.candidate_id,
                    candidate.run_id,
                    status,
                    json.dumps(candidate.to_dict(), ensure_ascii=False),
                    json.dumps(rejections),
                ),
            )

    def candidates(self, *, run_id: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT candidate_json,status,rejection_json FROM content_candidates"
        params: tuple[str, ...] = ()
        if run_id:
            query += " WHERE run_id=?"
            params = (run_id,)
        query += " ORDER BY rowid"
        with self.connect() as db:
            return [
                {
                    **json.loads(row[0]),
                    "record_status": row[1],
                    "rejection_reasons": json.loads(row[2]),
                }
                for row in db.execute(query, params)
            ]

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        """Retrieve one saved candidate by its stable ID for later local workflows."""
        with self.connect() as db:
            row = db.execute(
                "SELECT candidate_json,status,rejection_json FROM content_candidates "
                "WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        if row is None:
            return None
        value = json.loads(row["candidate_json"])
        value["record_status"] = row["status"]
        value["rejection_reasons"] = json.loads(row["rejection_json"])
        return value

    def revalidate_hinglish_language(self) -> dict[str, Any]:
        """Reconcile saved Hinglish labels against the current local mixture classifier."""
        from reelstudio.creativity.integrity import hinglish_language_issue

        checked = rejected = restored = 0
        versions: dict[str, int] = {}
        with self.connect() as db:
            rows = db.execute(
                "SELECT candidate_id,candidate_json,status,rejection_json FROM content_candidates"
            ).fetchall()
            for row in rows:
                try:
                    item = json.loads(row["candidate_json"])
                    rejection_reasons = json.loads(row["rejection_json"])
                except (TypeError, json.JSONDecodeError):
                    continue
                if item.get("language") != "Hinglish":
                    continue
                checked += 1
                issue = hinglish_language_issue(str(item.get("display_text", "")))
                language_reasons = {
                    "hinglish_requires_hindi_and_english_mixture",
                    "hinglish_english_only",
                    "hinglish_roman_hindi_only",
                    "hinglish_language_uncertain",
                    "hinglish_english_only_or_no_hindi_marker",
                }
                reasons = [reason for reason in rejection_reasons if reason not in language_reasons]
                warnings = [
                    warning
                    for warning in item.get("warnings", [])
                    if warning not in language_reasons
                ]
                previous_status = str(row["status"])
                previous_language_reasons = [
                    reason for reason in rejection_reasons if reason in language_reasons
                ]
                if not isinstance(item.get("validation_history"), list):
                    item["validation_history"] = []
                if issue is None:
                    if reasons:
                        continue
                    was_rejected = row["status"] != "usable"
                    if was_rejected or previous_language_reasons:
                        item["validation_history"].append(
                            {
                                "check": "hinglish_language",
                                "from": previous_status,
                                "to": "usable",
                                "removed_reasons": previous_language_reasons,
                            }
                        )
                    item["validation_status"] = "usable"
                    item["warnings"] = warnings
                    db.execute(
                        "UPDATE content_candidates SET candidate_json=?,status='usable',"
                        "rejection_json='[]' WHERE candidate_id=?",
                        (json.dumps(item, ensure_ascii=False), row["candidate_id"]),
                    )
                    restored += int(was_rejected)
                    continue
                reasons.append(issue)
                warnings.append(issue)
                if previous_language_reasons != [issue] or previous_status != "rejected":
                    item["validation_history"].append(
                        {
                            "check": "hinglish_language",
                            "from": previous_status,
                            "to": "rejected",
                            "reasons": [issue],
                        }
                    )
                item["validation_status"] = "rejected"
                item["warnings"] = warnings
                db.execute(
                    "UPDATE content_candidates SET candidate_json=?,status='rejected',"
                    "rejection_json=? WHERE candidate_id=?",
                    (
                        json.dumps(item, ensure_ascii=False),
                        json.dumps(reasons, ensure_ascii=False),
                        row["candidate_id"],
                    ),
                )
                rejected += int(row["status"] != "rejected" or issue not in rejection_reasons)
                version = str(item.get("prompt_version", "unknown"))
                versions[version] = versions.get(version, 0) + 1
        return {
            "checked": checked,
            "reclassified_rejected": rejected,
            "restored_usable": restored,
            "by_prompt_version": versions,
        }

    def revalidate_calibration_similarity(self) -> dict[str, Any]:
        """Reject stored candidates too close to any owner-approved calibration example."""
        from reelstudio.creativity.calibration import load_examples
        from reelstudio.creativity.integrity import batch_similarity

        examples = load_examples(self.path.parent.parent)
        checked = rejected = 0
        versions: dict[str, int] = {}
        with self.connect() as db:
            rows = db.execute(
                "SELECT candidate_id,candidate_json,status,rejection_json FROM content_candidates"
            ).fetchall()
            for row in rows:
                try:
                    item = json.loads(row["candidate_json"])
                    rejection_reasons = json.loads(row["rejection_json"])
                except (TypeError, json.JSONDecodeError):
                    continue
                text = str(item.get("display_text", ""))
                checked += 1
                similarity = max(
                    (batch_similarity(text, str(example.get("text", ""))) for example in examples),
                    default=0.0,
                )
                if similarity < 0.78:
                    continue
                reason = "too_close_to_calibration_example"
                reasons = list(rejection_reasons)
                if reason not in reasons:
                    reasons.append(reason)
                warnings = list(item.get("warnings", []))
                if reason not in warnings:
                    warnings.append(reason)
                item["validation_status"] = "rejected"
                item["warnings"] = warnings
                db.execute(
                    "UPDATE content_candidates SET candidate_json=?,status='rejected',"
                    "rejection_json=? WHERE candidate_id=?",
                    (
                        json.dumps(item, ensure_ascii=False),
                        json.dumps(reasons, ensure_ascii=False),
                        row["candidate_id"],
                    ),
                )
                rejected += 1
                version = str(item.get("prompt_version", "unknown"))
                versions[version] = versions.get(version, 0) + 1
        return {
            "checked": checked,
            "reclassified_rejected": rejected,
            "by_prompt_version": versions,
        }

    def evaluation_progress(self) -> dict[str, str]:
        with self.connect() as db:
            return {
                row[0]: row[1]
                for row in db.execute(
                    "SELECT task_key,status FROM content_runs "
                    "WHERE task_key LIKE 'phase10-eval:%' "
                    "OR task_key LIKE 'phase10-pilot:%' "
                    "OR task_key LIKE 'phase10-calibration:%' ORDER BY created_at"
                )
            }

    def latest_evaluation_error(self) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT error_code FROM content_runs WHERE task_key LIKE 'phase10-eval:%' "
                "AND status='failed' ORDER BY created_at DESC,rowid DESC LIMIT 1"
            ).fetchone()
        return str(row[0]) if row and row[0] else None

    def candidates_for_task(self, task_key: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT c.candidate_json,c.status,c.rejection_json FROM content_candidates c
                   JOIN content_runs r ON r.run_id=c.run_id WHERE r.task_key=? ORDER BY c.rowid""",
                (task_key,),
            )
            return [
                {
                    **json.loads(row[0]),
                    "record_status": row[1],
                    "rejection_reasons": json.loads(row[2]),
                }
                for row in rows
            ]

    def run_for_task(self, task_key: str) -> dict[str, Any] | None:
        """Return non-sensitive run metadata needed to recover a completed task safely."""
        with self.connect() as db:
            row = db.execute(
                "SELECT run_id,status,provider,model,latency_seconds,reported_input_tokens,"
                "reported_output_tokens,error_code FROM content_runs WHERE task_key=? "
                "ORDER BY created_at DESC,rowid DESC LIMIT 1",
                (task_key,),
            ).fetchone()
        return dict(row) if row else None

    def evaluation_candidates(
        self, *, offline: bool | None = None, prompt_version: str | None = None
    ) -> list[dict[str, Any]]:
        clauses = ["r.task_key LIKE 'phase10-eval:%'"]
        params: list[str] = []
        if offline is not None:
            mode = "offline" if offline else "live"
            clauses.append("r.task_key LIKE ?")
            params.append(f"phase10-eval:{mode}:%")
        if prompt_version == "v3":
            clauses.append("r.task_key LIKE '%:v3:%'")
        elif prompt_version == "baseline":
            clauses.append("r.task_key NOT LIKE '%:v3:%'")
        with self.connect() as db:
            rows = db.execute(
                """SELECT c.candidate_json,c.status,c.rejection_json FROM content_candidates c
                   JOIN content_runs r ON r.run_id=c.run_id WHERE """
                + " AND ".join(clauses)
                + " ORDER BY c.rowid",
                tuple(params),
            )
            return [
                {
                    **json.loads(row[0]),
                    "record_status": row[1],
                    "rejection_reasons": json.loads(row[2]),
                }
                for row in rows
            ]

    def candidates_for_prefix(self, task_prefix: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT c.candidate_json,c.status,c.rejection_json FROM content_candidates c
                   JOIN content_runs r ON r.run_id=c.run_id WHERE r.task_key LIKE ?
                   ORDER BY c.rowid""",
                (task_prefix + "%",),
            )
            return [
                {
                    **json.loads(row[0]),
                    "record_status": row[1],
                    "rejection_reasons": json.loads(row[2]),
                }
                for row in rows
            ]
