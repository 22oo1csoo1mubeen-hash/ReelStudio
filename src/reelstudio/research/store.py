"""SQLite persistence, normalized caches and provider-specific retention controls."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.research.meta import reclassify_meta_item
from reelstudio.research.models import (
    PopularityMetric,
    ResearchError,
    ResearchEvidence,
    SourceItem,
    utc_now,
)
from reelstudio.research.relevance import classify_metadata


class ResearchStore:
    def __init__(self, root: Path) -> None:
        self.path = root / "data" / "research.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS research_runs (
                    run_id TEXT PRIMARY KEY,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    status TEXT NOT NULL CHECK(status IN ('running','complete','partial','failed')),
                    config_json TEXT NOT NULL,
                    summary_json TEXT NOT NULL DEFAULT '{}'
                );
                CREATE TABLE IF NOT EXISTS research_queries (
                    query_id INTEGER PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    provider TEXT NOT NULL,
                    query_text TEXT NOT NULL,
                    window_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0,
                    cache_hit INTEGER NOT NULL DEFAULT 0,
                    error_code TEXT,
                    error_message TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    provider TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_item_id TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    last_seen_at TEXT NOT NULL,
                    expires_at TEXT,
                    UNIQUE(provider, source_item_id)
                );
                CREATE TABLE IF NOT EXISTS research_observations (
                    observation_id INTEGER PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    evidence_id TEXT NOT NULL REFERENCES research_evidence(evidence_id)
                        ON DELETE CASCADE,
                    observed_at TEXT NOT NULL,
                    metrics_json TEXT NOT NULL DEFAULT '[]',
                    UNIQUE(run_id, evidence_id)
                );
                CREATE TABLE IF NOT EXISTS research_cache (
                    provider TEXT NOT NULL,
                    cache_key TEXT NOT NULL,
                    normalized_items_json TEXT NOT NULL,
                    etag TEXT,
                    last_modified TEXT,
                    fetched_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    PRIMARY KEY(provider, cache_key)
                );
                CREATE TABLE IF NOT EXISTS research_source_events (
                    event_id INTEGER PRIMARY KEY,
                    run_id TEXT NOT NULL REFERENCES research_runs(run_id),
                    provider TEXT NOT NULL,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    message TEXT NOT NULL,
                    occurred_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_provider_cooldowns (
                    provider TEXT PRIMARY KEY,
                    retry_after_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_quality_feedback (
                    provider TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    category TEXT NOT NULL,
                    language TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    result_count INTEGER NOT NULL DEFAULT 0,
                    heuristic_candidate_count INTEGER NOT NULL DEFAULT 0,
                    classifier_version TEXT NOT NULL DEFAULT 'legacy_v1',
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(provider,purpose,category,language)
                );
                CREATE INDEX IF NOT EXISTS research_evidence_expiry_idx
                    ON research_evidence(expires_at);
                CREATE INDEX IF NOT EXISTS research_evidence_category_idx
                    ON research_evidence(source_type, provider, last_seen_at);
                """
            )
            feedback_columns = {
                row["name"] for row in db.execute("PRAGMA table_info(research_quality_feedback)")
            }
            if "classifier_version" not in feedback_columns:
                db.execute(
                    "ALTER TABLE research_quality_feedback ADD COLUMN "
                    "classifier_version TEXT NOT NULL DEFAULT 'legacy_v1'"
                )

    def expire_provider_data(self, provider: str, now: str | None = None) -> int:
        """Delete expired provider evidence and cascaded metric observations."""
        current = now or utc_now()
        deleted = 0
        with self.connect() as db:
            ids = [
                row["evidence_id"]
                for row in db.execute(
                    "SELECT evidence_id FROM research_evidence "
                    "WHERE provider=? AND expires_at IS NOT NULL AND expires_at<=?",
                    (provider, current),
                )
            ]
            if ids:
                db.executemany(
                    "DELETE FROM research_evidence WHERE evidence_id=?", ((item,) for item in ids)
                )
                deleted = len(ids)
            db.execute(
                "DELETE FROM research_cache WHERE provider=? AND expires_at<=?",
                (provider, current),
            )
        if deleted:
            self._compact_after_delete()
        return deleted

    def refresh_meta_caption_labels(self) -> int:
        """Update existing Meta records with the current local caption-only classifier."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT evidence_id,evidence_json FROM research_evidence "
                "WHERE provider='meta_business_discovery'"
            ).fetchall()
            for row in rows:
                evidence = ResearchEvidence.from_json(row["evidence_json"])
                updated = reclassify_meta_item(
                    SourceItem(
                        provider=evidence.provider,
                        source_type=evidence.source_type,
                        source_url=evidence.source_url,
                        source_item_id=evidence.source_item_id,
                        title=evidence.title,
                        summary=evidence.summary,
                        published_at=evidence.published_at,
                        observed_at=evidence.observed_at,
                        region=evidence.region,
                        language=evidence.language,
                        topic=evidence.topic,
                        content_format=evidence.content_format,
                        themes=evidence.themes,
                        categories=evidence.categories,
                        popularity_metrics=evidence.popularity_metrics,
                        evidence_kind=evidence.evidence_kind,
                        observations=evidence.observations,
                        relevance=evidence.relevance,
                        relevance_basis=evidence.relevance_basis,
                        limitations=evidence.limitations,
                        script=evidence.script,
                        presentation=evidence.presentation,
                    )
                )
                updated_evidence = ResearchEvidence(
                    **{
                        **evidence.__dict__,
                        "language": updated.language,
                        "script": updated.script,
                        "presentation": updated.presentation,
                        "content_format": updated.content_format,
                        "themes": updated.themes,
                        "categories": updated.categories,
                        "observations": updated.observations,
                        "relevance": updated.relevance,
                        "relevance_basis": updated.relevance_basis,
                    }
                )
                db.execute(
                    "UPDATE research_evidence SET evidence_json=? WHERE evidence_id=?",
                    (updated_evidence.to_json(), row["evidence_id"]),
                )
            return len(rows)

    def refresh_search_interest_labels(self) -> int:
        """Reclassify retained Trends records with the current provider-specific rules."""
        with self.connect() as db:
            rows = db.execute(
                "SELECT evidence_id,evidence_json FROM research_evidence "
                "WHERE provider='google_trends_rss'"
            ).fetchall()
            for row in rows:
                evidence = ResearchEvidence.from_json(row["evidence_json"])
                categories, content_format, relevance, basis, observations = classify_metadata(
                    evidence.title,
                    evidence.summary or "",
                    source_type="search_interest",
                )
                updated = ResearchEvidence(
                    **{
                        **evidence.__dict__,
                        "categories": categories,
                        "themes": categories,
                        "content_format": content_format,
                        "relevance": relevance,
                        "relevance_basis": basis,
                        "observations": observations,
                    }
                )
                db.execute(
                    "UPDATE research_evidence SET evidence_json=? WHERE evidence_id=?",
                    (updated.to_json(), row["evidence_id"]),
                )
            return len(rows)

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA secure_delete=ON")
        return db

    def _compact_after_delete(self) -> None:
        """Flush deleted Platform Data from the WAL and free pages after expiry."""
        with self.connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute("VACUUM")

    def start_run(self, run_id: str, started_at: str, config: dict[str, Any]) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO research_runs(run_id,started_at,status,config_json) VALUES(?,?,?,?)",
                (run_id, started_at, "running", json.dumps(config, ensure_ascii=False)),
            )

    def finish_run(
        self, run_id: str, completed_at: str, status: str, summary: dict[str, Any]
    ) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE research_runs SET completed_at=?,status=?,summary_json=? WHERE run_id=?",
                (completed_at, status, json.dumps(summary, ensure_ascii=False), run_id),
            )

    def cache_get(self, provider: str, cache_key: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT * FROM research_cache WHERE provider=? AND cache_key=?",
                (provider, cache_key),
            ).fetchone()
        return dict(row) if row else None

    def cache_put(
        self,
        provider: str,
        cache_key: str,
        items: tuple[SourceItem, ...],
        *,
        fetched_at: str,
        expires_at: str,
        etag: str | None = None,
        last_modified: str | None = None,
    ) -> None:
        payload = json.dumps([asdict(item) for item in items], ensure_ascii=False)
        with self.connect() as db:
            db.execute(
                """INSERT INTO research_cache(
                     provider,cache_key,normalized_items_json,etag,last_modified,
                     fetched_at,expires_at) VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(provider,cache_key) DO UPDATE SET
                     normalized_items_json=excluded.normalized_items_json,etag=excluded.etag,
                     last_modified=excluded.last_modified,fetched_at=excluded.fetched_at,
                     expires_at=excluded.expires_at""",
                (provider, cache_key, payload, etag, last_modified, fetched_at, expires_at),
            )

    def save_evidence(
        self,
        run_id: str,
        item: SourceItem,
        *,
        retrieved_at: str,
        expires_at: str | None,
    ) -> tuple[ResearchEvidence, bool]:
        if item.provider == "youtube_data_api":
            raise ResearchError(
                "YouTube API Data cannot be stored by the Phase 13 creative-research workflow."
            )
        evidence_id = hashlib.sha256(f"{item.provider}\0{item.source_item_id}".encode()).hexdigest()
        evidence = ResearchEvidence(
            evidence_id=evidence_id,
            provider=item.provider,
            source_type=item.source_type,
            source_url=item.source_url,
            source_item_id=item.source_item_id,
            title=item.title[:240],
            summary=item.summary[:400] if item.summary else None,
            published_at=item.published_at,
            retrieved_at=retrieved_at,
            observed_at=item.observed_at,
            region=item.region,
            language=item.language,
            topic=item.topic,
            content_format=item.content_format,
            themes=item.themes,
            categories=item.categories,
            popularity_metrics=item.popularity_metrics,
            evidence_kind=item.evidence_kind,
            observations=item.observations,
            relevance=item.relevance,
            relevance_basis=item.relevance_basis,
            limitations=item.limitations,
            expires_at=expires_at,
            query_text=item.query_text,
            script=item.script,
            presentation=item.presentation,
        )
        with self.connect() as db:
            existing = db.execute(
                "SELECT 1 FROM research_evidence WHERE evidence_id=?", (evidence_id,)
            ).fetchone()
            duplicate = existing is not None
            db.execute(
                """INSERT INTO research_evidence(evidence_id,provider,source_type,source_item_id,
                     evidence_json,first_seen_at,last_seen_at,expires_at) VALUES(?,?,?,?,?,?,?,?)
                   ON CONFLICT(evidence_id) DO UPDATE SET evidence_json=excluded.evidence_json,
                     last_seen_at=excluded.last_seen_at,expires_at=excluded.expires_at""",
                (
                    evidence_id,
                    item.provider,
                    item.source_type,
                    item.source_item_id,
                    evidence.to_json(),
                    retrieved_at,
                    retrieved_at,
                    expires_at,
                ),
            )
            db.execute(
                "INSERT OR IGNORE INTO research_observations("
                "run_id,evidence_id,observed_at,metrics_json) VALUES(?,?,?,?)",
                (
                    run_id,
                    evidence_id,
                    retrieved_at,
                    json.dumps(
                        [asdict(metric) for metric in item.popularity_metrics], ensure_ascii=False
                    ),
                ),
            )
        return evidence, duplicate

    def record_query(
        self,
        *,
        run_id: str,
        provider: str,
        query_text: str,
        window_name: str,
        status: str,
        request_count: int,
        cache_hit: bool,
        error_code: str | None,
        error_message: str | None,
        started_at: str,
        completed_at: str,
    ) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO research_queries(run_id,provider,query_text,window_name,status,
                     request_count,cache_hit,error_code,error_message,started_at,completed_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    run_id,
                    provider,
                    query_text,
                    window_name,
                    status,
                    request_count,
                    int(cache_hit),
                    error_code,
                    error_message,
                    started_at,
                    completed_at,
                ),
            )

    def record_error(
        self, run_id: str, provider: str, status: str, code: str, message: str
    ) -> None:
        with self.connect() as db:
            db.execute(
                "INSERT INTO research_source_events("
                "run_id,provider,status,error_code,message,occurred_at) VALUES(?,?,?,?,?,?)",
                (run_id, provider, status, code, message[:300], utc_now()),
            )

    def set_provider_cooldown(self, provider: str, retry_after_seconds: int) -> str:
        until = add_seconds(utc_now(), max(1, min(retry_after_seconds, 86400)))
        with self.connect() as db:
            db.execute(
                "INSERT INTO research_provider_cooldowns(provider,retry_after_at) VALUES(?,?) "
                "ON CONFLICT(provider) DO UPDATE SET retry_after_at=excluded.retry_after_at",
                (provider, until),
            )
        return until

    def provider_cooldown_until(self, provider: str) -> str | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT retry_after_at FROM research_provider_cooldowns WHERE provider=?",
                (provider,),
            ).fetchone()
        return row["retry_after_at"] if row else None

    def record_quality_feedback(
        self,
        *,
        provider: str,
        purpose: str,
        category: str,
        language: str,
        result_count: int,
        heuristic_candidate_count: int,
        classifier_version: str = "v2",
        updated_at: str | None = None,
    ) -> None:
        """Persist aggregate query quality, without storing new source content."""
        if (
            min(result_count, heuristic_candidate_count) < 0
            or heuristic_candidate_count > result_count
        ):
            raise ValueError("Query-quality feedback counts are invalid.")
        with self.connect() as db:
            db.execute(
                "INSERT INTO research_quality_feedback "
                "(provider,purpose,category,language,attempts,result_count,"
                "heuristic_candidate_count,classifier_version,updated_at) "
                "VALUES(?,?,?,?,1,?,?,?,?) "
                "ON CONFLICT(provider,purpose,category,language) DO UPDATE SET "
                "attempts=CASE WHEN classifier_version=excluded.classifier_version "
                "THEN attempts+1 ELSE 1 END,"
                "result_count=CASE WHEN classifier_version=excluded.classifier_version "
                "THEN result_count+excluded.result_count ELSE excluded.result_count END,"
                "heuristic_candidate_count=CASE "
                "WHEN classifier_version=excluded.classifier_version "
                "THEN heuristic_candidate_count+excluded.heuristic_candidate_count "
                "ELSE excluded.heuristic_candidate_count END,"
                "classifier_version=excluded.classifier_version,updated_at=excluded.updated_at",
                (
                    provider,
                    purpose,
                    category,
                    language,
                    result_count,
                    heuristic_candidate_count,
                    classifier_version,
                    updated_at or utc_now(),
                ),
            )

    def quality_feedback(self, provider: str) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT purpose,category,language,attempts,result_count,"
                "heuristic_candidate_count,classifier_version,updated_at "
                "FROM research_quality_feedback WHERE provider=?",
                (provider,),
            ).fetchall()
        return [dict(row) for row in rows]

    def expire_youtube_data(self, now: str | None = None) -> int:
        current = now or utc_now()
        with self.connect() as db:
            ids = [
                row["evidence_id"]
                for row in db.execute(
                    "SELECT evidence_id FROM research_evidence "
                    "WHERE provider='youtube_data_api' AND expires_at IS NOT NULL "
                    "AND expires_at<=?",
                    (current,),
                )
            ]
            if ids:
                db.executemany(
                    "DELETE FROM research_evidence WHERE evidence_id=?", ((item,) for item in ids)
                )
            return len(ids)

    def evidence_for_run(self, run_id: str) -> list[ResearchEvidence]:
        now = utc_now()
        with self.connect() as db:
            rows = db.execute(
                "SELECT e.evidence_json FROM research_evidence e "
                "JOIN research_observations o USING(evidence_id) "
                "WHERE o.run_id=? AND (e.expires_at IS NULL OR e.expires_at>?) "
                "ORDER BY e.provider,e.last_seen_at DESC,e.source_item_id",
                (run_id, now),
            ).fetchall()
        return [ResearchEvidence.from_json(row["evidence_json"]) for row in rows]

    def evidence_for_provider(self, provider: str) -> list[ResearchEvidence]:
        """List unexpired evidence from one provider for a consolidated private report."""
        now = utc_now()
        with self.connect() as db:
            rows = db.execute(
                "SELECT evidence_json FROM research_evidence WHERE provider=? "
                "AND (expires_at IS NULL OR expires_at>?) "
                "ORDER BY last_seen_at DESC, source_item_id",
                (provider, now),
            ).fetchall()
        return [ResearchEvidence.from_json(row["evidence_json"]) for row in rows]

    def evidence_all(self) -> list[ResearchEvidence]:
        """List all currently unexpired locally retained evidence."""
        now = utc_now()
        with self.connect() as db:
            rows = db.execute(
                "SELECT evidence_json FROM research_evidence "
                "WHERE expires_at IS NULL OR expires_at>? "
                "ORDER BY provider,last_seen_at DESC,source_item_id",
                (now,),
            ).fetchall()
        return [ResearchEvidence.from_json(row["evidence_json"]) for row in rows]

    def delete_all(self) -> None:
        """Delete all locally stored research records and cached provider data."""
        with self.connect() as db:
            db.execute("DELETE FROM research_observations")
            db.execute("DELETE FROM research_source_events")
            db.execute("DELETE FROM research_queries")
            db.execute("DELETE FROM research_evidence")
            db.execute("DELETE FROM research_cache")
            db.execute("DELETE FROM research_provider_cooldowns")
            db.execute("DELETE FROM research_runs")
            db.commit()
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute("VACUUM")

    def list_runs(self, *, limit: int = 20) -> list[dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT run_id,started_at,completed_at,status,config_json,summary_json "
                "FROM research_runs ORDER BY started_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [
            {
                **dict(row),
                "config": json.loads(row["config_json"]),
                "summary": json.loads(row["summary_json"]),
            }
            for row in rows
        ]

    def load_cached_items(self, row: dict[str, Any]) -> tuple[SourceItem, ...]:
        output = []
        for item in json.loads(row["normalized_items_json"]):
            item["themes"] = tuple(item.get("themes", ()))
            item["categories"] = tuple(item.get("categories", ()))
            item["observations"] = tuple(item.get("observations", ()))
            item["limitations"] = tuple(item.get("limitations", ()))
            item["popularity_metrics"] = tuple(
                PopularityMetric(**metric) for metric in item.get("popularity_metrics", ())
            )
            output.append(SourceItem(**item))
        return tuple(output)

    @staticmethod
    def cache_is_fresh(row: dict[str, Any], now: str) -> bool:
        return row["expires_at"] > now


def add_seconds(timestamp: str, seconds: int) -> str:
    parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    return (
        (parsed.astimezone(UTC) + timedelta(seconds=seconds))
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def add_days(timestamp: str, days: int) -> str:
    return add_seconds(timestamp, days * 86400)
