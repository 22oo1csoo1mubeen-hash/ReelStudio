"""Private SQLite cache and reusable local background-asset records."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.media.background_models import BackgroundCandidate, BackgroundSearch


class BackgroundLibrary:
    def __init__(self, project_root: Path) -> None:
        self.root = project_root
        self.path = project_root / "data" / "backgrounds.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_assets(
                asset_id TEXT PRIMARY KEY, provider TEXT NOT NULL, provider_asset_id TEXT NOT NULL,
                sha256 TEXT, record_json TEXT NOT NULL, updated_at TEXT NOT NULL,
                UNIQUE(provider,provider_asset_id))"""
            )
            db.execute(
                """CREATE INDEX IF NOT EXISTS idx_background_sha256
                   ON background_assets(sha256) WHERE sha256 IS NOT NULL"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_search_cache(
                cache_key TEXT PRIMARY KEY, expires_at TEXT NOT NULL, page_json TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_provider_events(
                event_id INTEGER PRIMARY KEY AUTOINCREMENT, provider TEXT NOT NULL,
                created_at TEXT NOT NULL, request_kind TEXT NOT NULL, query TEXT NOT NULL,
                http_status INTEGER, rate_headers_json TEXT NOT NULL, message TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_provider_cooldowns(
                provider TEXT PRIMARY KEY, cooldown_until TEXT NOT NULL, reason TEXT NOT NULL)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_usage(
                usage_id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id TEXT NOT NULL,
                reel_id TEXT NOT NULL, used_at TEXT NOT NULL, usage_type TEXT NOT NULL,
                FOREIGN KEY(asset_id) REFERENCES background_assets(asset_id))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS background_rejections(
                rejection_id INTEGER PRIMARY KEY AUTOINCREMENT, asset_id TEXT NOT NULL,
                query TEXT NOT NULL, reason TEXT NOT NULL, created_at TEXT NOT NULL)"""
            )

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def get_search(
        self, request: BackgroundSearch, *, provider: str = "pixabay"
    ) -> list[BackgroundCandidate] | None:
        key = _cache_key(request, provider)
        now = datetime.now(UTC).isoformat()
        with self.connect() as db:
            row = db.execute(
                "SELECT page_json FROM background_search_cache WHERE cache_key=? AND expires_at>?",
                (key, now),
            ).fetchone()
            if row is None:
                db.execute("DELETE FROM background_search_cache WHERE expires_at<=?", (now,))
                return None
        try:
            return [BackgroundCandidate.from_dict(item) for item in json.loads(row[0])]
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    def save_search(
        self,
        request: BackgroundSearch,
        candidates: tuple[BackgroundCandidate, ...],
        *,
        ttl_hours: int = 24,
        provider: str = "pixabay",
    ) -> None:
        expiry = (datetime.now(UTC) + timedelta(hours=ttl_hours)).isoformat()
        body = json.dumps(
            [item.to_dict(include_download_url=True) for item in candidates], ensure_ascii=False
        )
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO background_search_cache VALUES(?,?,?)",
                (_cache_key(request, provider), expiry, body),
            )

    def save_candidates(self, candidates: list[BackgroundCandidate]) -> None:
        now = datetime.now(UTC).isoformat()
        with self.connect() as db:
            for candidate in candidates:
                stored = db.execute(
                    "SELECT record_json FROM background_assets WHERE asset_id=?",
                    (candidate.asset_id,),
                ).fetchone()
                if stored is not None:
                    try:
                        prior = BackgroundCandidate.from_dict(json.loads(stored[0]))
                        candidate = replace(
                            candidate,
                            file_path=prior.file_path or candidate.file_path,
                            sha256=prior.sha256 or candidate.sha256,
                            downloaded_at=prior.downloaded_at or candidate.downloaded_at,
                            technical=prior.technical or candidate.technical,
                            review_status=(
                                prior.review_status
                                if prior.review_status in {"accepted", "rejected"}
                                else candidate.review_status
                            ),
                        )
                    except (TypeError, ValueError, json.JSONDecodeError):
                        pass
                duplicate = None
                if candidate.sha256:
                    duplicate = db.execute(
                        "SELECT record_json FROM background_assets WHERE sha256=? LIMIT 1",
                        (candidate.sha256,),
                    ).fetchone()
                if duplicate is not None:
                    try:
                        prior = BackgroundCandidate.from_dict(json.loads(duplicate[0]))
                        if prior.file_path and Path(prior.file_path).is_file():
                            candidate = BackgroundCandidate.from_dict(
                                {
                                    **candidate.to_dict(include_download_url=True),
                                    "file_path": prior.file_path,
                                    "warnings": tuple(
                                        dict.fromkeys(
                                            (
                                                *candidate.warnings,
                                                "Exact duplicate file; reused existing asset.",
                                            )
                                        )
                                    ),
                                }
                            )
                    except (OSError, TypeError, ValueError, json.JSONDecodeError):
                        pass
                body = json.dumps(candidate.to_dict(include_download_url=True), ensure_ascii=False)
                db.execute(
                    """INSERT INTO background_assets(
                       asset_id,provider,provider_asset_id,sha256,record_json,updated_at)
                       VALUES(?,?,?,?,?,?) ON CONFLICT(asset_id) DO UPDATE SET
                       record_json=excluded.record_json,
                       sha256=COALESCE(excluded.sha256,background_assets.sha256),
                       updated_at=excluded.updated_at""",
                    (
                        candidate.asset_id,
                        candidate.provider,
                        candidate.provider_asset_id,
                        candidate.sha256,
                        body,
                        now,
                    ),
                )

    def get(self, asset_id: str) -> BackgroundCandidate | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT record_json FROM background_assets WHERE asset_id=?", (asset_id,)
            ).fetchone()
        if row is None:
            return None
        return BackgroundCandidate.from_dict(json.loads(row[0]))

    def list(self, *, media_kind: str | None = None) -> list[BackgroundCandidate]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT record_json FROM background_assets ORDER BY updated_at DESC"
            ).fetchall()
        candidates = [BackgroundCandidate.from_dict(json.loads(row[0])) for row in rows]
        if media_kind:
            candidates = [item for item in candidates if item.media_kind == media_kind]
        return candidates

    def mark_review(self, asset_id: str, status: str) -> BackgroundCandidate:
        if status not in {"accepted", "rejected"}:
            raise ValueError("Review status must be accepted or rejected.")
        candidate = self.get(asset_id)
        if candidate is None:
            raise KeyError(f"Unknown background candidate: {asset_id}")
        updated = BackgroundCandidate.from_dict(
            {**candidate.to_dict(include_download_url=True), "review_status": status}
        )
        self.save_candidates([updated])
        return updated

    def record_provider_event(
        self,
        *,
        provider: str,
        request_kind: str,
        query: str,
        status: int | None,
        rate_headers: dict[str, str] | None = None,
        message: str = "",
    ) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO background_provider_events(
                   provider,created_at,request_kind,query,http_status,rate_headers_json,message)
                   VALUES(?,?,?,?,?,?,?)""",
                (
                    provider,
                    datetime.now(UTC).isoformat(),
                    request_kind,
                    query[:100],
                    status,
                    json.dumps(rate_headers or {}, sort_keys=True),
                    message[:400],
                ),
            )

    def set_cooldown(self, provider: str, seconds: int, reason: str) -> None:
        until = datetime.now(UTC) + timedelta(seconds=max(0, min(seconds, 86400)))
        with self.connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO background_provider_cooldowns VALUES(?,?,?)",
                (provider, until.isoformat(), reason[:200]),
            )

    def cooldown_remaining(self, provider: str) -> int:
        with self.connect() as db:
            row = db.execute(
                "SELECT cooldown_until FROM background_provider_cooldowns WHERE provider=?",
                (provider,),
            ).fetchone()
        if row is None:
            return 0
        try:
            remaining = (datetime.fromisoformat(row[0]) - datetime.now(UTC)).total_seconds()
        except ValueError:
            return 0
        return max(0, int(remaining + 0.999))

    def provider_events(self, *, limit: int = 30) -> list[dict[str, object]]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT provider,created_at,request_kind,query,http_status,
                          rate_headers_json,message FROM background_provider_events
                   ORDER BY event_id DESC LIMIT ?""",
                (limit,),
            ).fetchall()
        return [
            {
                "provider": row["provider"],
                "created_at": row["created_at"],
                "request_kind": row["request_kind"],
                "query": row["query"],
                "http_status": row["http_status"],
                "rate_headers": json.loads(row["rate_headers_json"]),
                "message": row["message"],
            }
            for row in rows
        ]

    def record_usage(self, asset_id: str, reel_id: str, *, usage_type: str = "final_reel") -> None:
        if not reel_id.strip() or len(reel_id) > 120:
            raise ValueError("reel_id must contain 1–120 characters.")
        if usage_type not in {"final_reel", "evaluation"}:
            raise ValueError("usage_type must be final_reel or evaluation.")
        candidate = self.get(asset_id)
        if candidate is None:
            raise KeyError(f"Unknown background candidate: {asset_id}")
        if usage_type == "final_reel" and not candidate.production_eligible:
            raise ValueError(
                "Only manually accepted, downloaded, technically valid assets can be marked used."
            )
        with self.connect() as db:
            db.execute(
                "INSERT INTO background_usage(asset_id,reel_id,used_at,usage_type) VALUES(?,?,?,?)",
                (asset_id, reel_id.strip(), datetime.now(UTC).isoformat(), usage_type),
            )

    def usage_history(self, asset_id: str | None = None) -> list[dict[str, object]]:
        with self.connect() as db:
            if asset_id:
                rows = db.execute(
                    "SELECT asset_id,reel_id,used_at,usage_type FROM background_usage "
                    "WHERE asset_id=? ORDER BY usage_id",
                    (asset_id,),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT asset_id,reel_id,used_at,usage_type FROM background_usage "
                    "ORDER BY usage_id"
                ).fetchall()
        return [dict(row) for row in rows]

    def record_rejection(self, asset_id: str, query: str, reason: str) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO background_rejections(
                   asset_id,query,reason,created_at) VALUES(?,?,?,?)""",
                (asset_id[:120], query[:100], reason[:500], datetime.now(UTC).isoformat()),
            )

    def clear_rejections(self, asset_id: str) -> None:
        """Remove stale rejection notes once a later download validates successfully."""
        with self.connect() as db:
            db.execute("DELETE FROM background_rejections WHERE asset_id=?", (asset_id,))

    def rejections(self, *, limit: int = 100) -> list[dict[str, object]]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT asset_id,query,reason,created_at FROM background_rejections "
                "ORDER BY rejection_id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(row) for row in rows]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cache_key(request: BackgroundSearch, provider: str = "pixabay") -> str:
    value: dict[str, Any] = {
        "schema": 4,
        "provider": provider.casefold(),
        "query": request.query.casefold().strip(),
        "kind": request.media_kind,
        "page": request.page,
        "per_page": request.per_page,
        "orientation": request.orientation,
        "order": getattr(request, "order", "popular"),
    }
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode("utf-8")).hexdigest()
