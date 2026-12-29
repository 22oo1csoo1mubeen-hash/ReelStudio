"""Independent persistent background usage memory, strict cooldown and source-family locking.

Stored in `data/backgrounds.sqlite3` independently of visible Reel generation history.
Deleting a Reel from visible UI/history does NOT erase its background cooldown memory.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from reelstudio.media.background_settings import DEFAULT_COOLDOWN_REELS, MIN_COOLDOWN_REELS
from reelstudio.media.background_similarity import (
    SimilarityResult,
    VisualFingerprint,
    compare_fingerprints,
)

# Default quarantine list for Phase 5 dev-gallery assets repeatedly exposed during development.
LEGACY_GALLERY_QUARANTINE_REASON = (
    "legacy_development_gallery: repeatedly used during development; quarantined from normal runs"
)
_DEFAULT_RESERVATION_MINUTES = 45


@dataclass(frozen=True)
class FamilyMatch:
    family_id: str
    asset_id: str
    similarity: SimilarityResult
    last_used_seq: int | None
    total_uses: int
    quarantined: bool


@dataclass(frozen=True)
class CooldownDecision:
    eligible: bool
    reason: str
    family_id: str
    last_used_seq: int | None
    current_seq: int
    reels_since_last_use: int | None
    reels_remaining: int
    total_uses: int
    quarantined: bool
    reserved_by_other: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class BackgroundMemory:
    """Concurrency-safe persistent ledger enforcing source-family cooldown across all flows."""

    def __init__(
        self,
        project_root: Path,
        *,
        cooldown_reels: int = DEFAULT_COOLDOWN_REELS,
        allow_reuse_after_cooldown: bool = False,
    ) -> None:
        if cooldown_reels < MIN_COOLDOWN_REELS:
            raise ValueError(
                f"Background cooldown cannot be set below {MIN_COOLDOWN_REELS} completed Reels."
            )
        self.root = project_root.resolve()
        self.path = self.root / "data" / "backgrounds.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.cooldown_reels = int(cooldown_reels)
        self.allow_reuse_after_cooldown = bool(allow_reuse_after_cooldown)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def _init_schema(self) -> None:
        with self.connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS background_sequence_state (
                    singleton INTEGER PRIMARY KEY CHECK(singleton = 1),
                    current_seq INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_source_families (
                    family_id TEXT PRIMARY KEY,
                    canonical_key TEXT UNIQUE NOT NULL,
                    primary_asset_id TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    provider_asset_id TEXT NOT NULL,
                    source_url TEXT NOT NULL DEFAULT '',
                    creator TEXT NOT NULL DEFAULT '',
                    media_kind TEXT NOT NULL DEFAULT 'unknown',
                    sha256 TEXT,
                    fingerprints_json TEXT,
                    last_used_seq INTEGER,
                    total_uses INTEGER NOT NULL DEFAULT 0,
                    quarantined INTEGER NOT NULL DEFAULT 0,
                    quarantine_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_bg_family_sha256
                    ON background_source_families(sha256) WHERE sha256 IS NOT NULL;
                CREATE INDEX IF NOT EXISTS idx_bg_family_provider_id
                    ON background_source_families(provider, provider_asset_id);
                CREATE TABLE IF NOT EXISTS background_usage_ledger (
                    ledger_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    seq INTEGER NOT NULL,
                    family_id TEXT NOT NULL REFERENCES background_source_families(family_id),
                    asset_id TEXT NOT NULL,
                    reel_id TEXT NOT NULL,
                    session_id TEXT,
                    usage_type TEXT NOT NULL,
                    source_mode TEXT,
                    transformation_recipe TEXT,
                    transformed_sha256 TEXT,
                    used_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_bg_usage_ledger_family
                    ON background_usage_ledger(family_id, seq);
                CREATE INDEX IF NOT EXISTS idx_bg_usage_ledger_reel
                    ON background_usage_ledger(reel_id);
                CREATE TABLE IF NOT EXISTS background_reservations (
                    reservation_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    family_id TEXT NOT NULL REFERENCES background_source_families(family_id),
                    asset_id TEXT NOT NULL,
                    reserved_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('active', 'committed', 'released')),
                    UNIQUE(session_id, candidate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_bg_res_family_status
                    ON background_reservations(family_id, status);
                CREATE TABLE IF NOT EXISTS background_query_cursors (
                    cursor_key TEXT PRIMARY KEY,
                    next_page INTEGER NOT NULL DEFAULT 1,
                    last_order TEXT NOT NULL DEFAULT 'popular',
                    total_hits INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_recipe_history (
                    entry_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recipe_id TEXT NOT NULL,
                    family_id TEXT NOT NULL,
                    reel_id TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_asset_fingerprints (
                    asset_id TEXT PRIMARY KEY,
                    family_id TEXT NOT NULL REFERENCES background_source_families(family_id),
                    sha256 TEXT,
                    media_kind TEXT NOT NULL,
                    fingerprint_json TEXT NOT NULL,
                    properties_json TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_memory_meta (
                    meta_key TEXT PRIMARY KEY,
                    meta_value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_provider_stats (
                    provider TEXT PRIMARY KEY,
                    searches INTEGER NOT NULL DEFAULT 0,
                    search_ok INTEGER NOT NULL DEFAULT 0,
                    downloads INTEGER NOT NULL DEFAULT 0,
                    download_ok INTEGER NOT NULL DEFAULT 0,
                    dup_rejects INTEGER NOT NULL DEFAULT 0,
                    quality_rejects INTEGER NOT NULL DEFAULT 0,
                    total_latency_ms INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT NOT NULL DEFAULT '',
                    last_used_at TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS background_search_history (
                    search_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    provider TEXT NOT NULL,
                    media_kind TEXT NOT NULL,
                    query TEXT NOT NULL,
                    page INTEGER NOT NULL,
                    sort_order TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            now = _now()
            db.execute(
                "INSERT OR IGNORE INTO background_sequence_state"
                "(singleton, current_seq, updated_at) VALUES(1, 0, ?)",
                (now,),
            )

    def current_sequence(self) -> int:
        with self.connect() as db:
            row = db.execute(
                "SELECT current_seq FROM background_sequence_state WHERE singleton=1"
            ).fetchone()
        return int(row[0]) if row else 0

    def register_family(
        self,
        *,
        asset_id: str,
        provider: str,
        provider_asset_id: str = "",
        source_url: str = "",
        creator: str = "",
        media_kind: str = "unknown",
        sha256: str | None = None,
        fingerprint: VisualFingerprint | None = None,
        properties: dict[str, Any] | None = None,
        quarantined: bool = False,
        quarantine_reason: str | None = None,
    ) -> str:
        """Register or merge an asset into its canonical source family."""
        canonical_key = _canonical_key(provider, provider_asset_id or asset_id, source_url, sha256)
        now = _now()
        fp_json = json.dumps(fingerprint.to_dict(), sort_keys=True) if fingerprint else None
        props_json = json.dumps(properties, sort_keys=True) if properties else None
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = self._find_family_locked(
                db,
                canonical_key=canonical_key,
                provider=provider,
                provider_asset_id=provider_asset_id or asset_id,
                source_url=source_url,
                sha256=sha256,
            )
            if existing is None and fingerprint is not None:
                # Merge visually identical/near-duplicate assets into the SAME source family so
                # renaming, re-downloading, cropping, mirroring or re-grading can't bypass cooldown.
                matched = self._find_visual_family_locked(db, fingerprint)
                if matched is not None:
                    existing = matched.family_id
            if existing is not None:
                family_id = existing
                db.execute(
                    """UPDATE background_source_families
                       SET sha256 = COALESCE(sha256, ?),
                           fingerprints_json = COALESCE(fingerprints_json, ?),
                           source_url = CASE WHEN source_url='' THEN ? ELSE source_url END,
                           creator = CASE WHEN creator='' THEN ? ELSE creator END,
                           quarantined = CASE WHEN ? THEN 1 ELSE quarantined END,
                           quarantine_reason = COALESCE(quarantine_reason, ?),
                           updated_at = ?
                       WHERE family_id = ?""",
                    (
                        sha256.casefold() if sha256 else None,
                        fp_json,
                        source_url,
                        creator,
                        int(quarantined),
                        quarantine_reason,
                        now,
                        family_id,
                    ),
                )
            else:
                family_id = "fam-" + hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()[:16]
                db.execute(
                    """INSERT OR IGNORE INTO background_source_families(
                        family_id, canonical_key, primary_asset_id, provider, provider_asset_id,
                        source_url, creator, media_kind, sha256, fingerprints_json,
                        last_used_seq, total_uses, quarantined, quarantine_reason,
                        created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,NULL,0,?,?,?,?)""",
                    (
                        family_id,
                        canonical_key,
                        asset_id,
                        provider.casefold(),
                        provider_asset_id or asset_id,
                        source_url,
                        creator,
                        media_kind,
                        sha256.casefold() if sha256 else None,
                        fp_json,
                        int(quarantined),
                        quarantine_reason,
                        now,
                        now,
                    ),
                )
            if fingerprint is not None:
                db.execute(
                    """INSERT INTO background_asset_fingerprints(
                        asset_id, family_id, sha256, media_kind, fingerprint_json,
                        properties_json, updated_at
                    ) VALUES(?,?,?,?,?,?,?)
                    ON CONFLICT(asset_id) DO UPDATE SET
                        family_id=excluded.family_id,
                        sha256=COALESCE(excluded.sha256, background_asset_fingerprints.sha256),
                        fingerprint_json=excluded.fingerprint_json,
                        properties_json=COALESCE(
                            excluded.properties_json,
                            background_asset_fingerprints.properties_json
                        ),
                        updated_at=excluded.updated_at""",
                    (
                        asset_id,
                        family_id,
                        sha256.casefold() if sha256 else None,
                        media_kind,
                        fp_json,
                        props_json,
                        now,
                    ),
                )
            return family_id

    def lookup_family(
        self,
        *,
        asset_id: str,
        provider: str,
        provider_asset_id: str = "",
        source_url: str = "",
        sha256: str | None = None,
    ) -> str | None:
        canonical_key = _canonical_key(provider, provider_asset_id or asset_id, source_url, sha256)
        with self.connect() as db:
            return self._find_family_locked(
                db,
                canonical_key=canonical_key,
                provider=provider,
                provider_asset_id=provider_asset_id or asset_id,
                source_url=source_url,
                sha256=sha256,
            )

    def find_visual_matches(self, fingerprint: VisualFingerprint) -> list[FamilyMatch]:
        """Return exact, near-duplicate, and similar-environment matches across families."""
        matches: list[FamilyMatch] = []
        with self.connect() as db:
            rows = db.execute(
                """SELECT family_id, primary_asset_id, fingerprints_json, last_used_seq,
                          total_uses, quarantined
                   FROM background_source_families
                   WHERE fingerprints_json IS NOT NULL"""
            ).fetchall()
        for row in rows:
            try:
                other = VisualFingerprint.from_dict(json.loads(row["fingerprints_json"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            sim = compare_fingerprints(fingerprint, other)
            if sim.classification != "distinct":
                matches.append(
                    FamilyMatch(
                        family_id=str(row["family_id"]),
                        asset_id=str(row["primary_asset_id"]),
                        similarity=sim,
                        last_used_seq=(
                            int(row["last_used_seq"]) if row["last_used_seq"] is not None else None
                        ),
                        total_uses=int(row["total_uses"]),
                        quarantined=bool(row["quarantined"]),
                    )
                )
        matches.sort(
            key=lambda m: (
                {"exact_duplicate": 0, "near_duplicate": 1, "similar_environment": 2}.get(
                    m.similarity.classification, 3
                ),
                -m.similarity.confidence,
            )
        )
        return matches

    def get_fingerprint(self, asset_id: str) -> VisualFingerprint | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT fingerprint_json FROM background_asset_fingerprints WHERE asset_id=?",
                (asset_id,),
            ).fetchone()
        if not row or not row[0]:
            return None
        try:
            return VisualFingerprint.from_dict(json.loads(row[0]))
        except (TypeError, ValueError, json.JSONDecodeError):
            return None

    def get_properties(self, asset_id: str) -> dict[str, Any] | None:
        with self.connect() as db:
            row = db.execute(
                "SELECT properties_json FROM background_asset_fingerprints WHERE asset_id=?",
                (asset_id,),
            ).fetchone()
        if not row or not row[0]:
            return None
        try:
            value = json.loads(row[0])
            return value if isinstance(value, dict) else None
        except (TypeError, json.JSONDecodeError):
            return None

    def check_eligibility(
        self,
        *,
        asset_id: str,
        provider: str,
        provider_asset_id: str = "",
        source_url: str = "",
        sha256: str | None = None,
        fingerprint: VisualFingerprint | None = None,
        session_id: str | None = None,
        candidate_id: str | None = None,
        cooldown_reels: int | None = None,
        allow_reuse_after_cooldown: bool | None = None,
    ) -> CooldownDecision:
        cooldown = self._validate_cooldown(cooldown_reels)
        allow_reuse = (
            self.allow_reuse_after_cooldown
            if allow_reuse_after_cooldown is None
            else bool(allow_reuse_after_cooldown)
        )
        now_iso = _now()
        with self.connect() as db:
            self._expire_reservations_locked(db, now_iso)
            seq = self._seq_locked(db)
            canonical_key = _canonical_key(
                provider, provider_asset_id or asset_id, source_url, sha256
            )
            family_id = self._find_family_locked(
                db,
                canonical_key=canonical_key,
                provider=provider,
                provider_asset_id=provider_asset_id or asset_id,
                source_url=source_url,
                sha256=sha256,
            )
            if family_id is None and fingerprint is not None:
                dup = self._find_visual_family_locked(db, fingerprint)
                if dup is not None:
                    family_id = dup.family_id
            if family_id is None:
                return CooldownDecision(
                    eligible=True,
                    reason="unseen_source_family",
                    family_id="",
                    last_used_seq=None,
                    current_seq=seq,
                    reels_since_last_use=None,
                    reels_remaining=0,
                    total_uses=0,
                    quarantined=False,
                    reserved_by_other=False,
                )
            row = db.execute(
                "SELECT last_used_seq, total_uses, quarantined, quarantine_reason "
                "FROM background_source_families WHERE family_id=?",
                (family_id,),
            ).fetchone()
            if row is None:
                return CooldownDecision(
                    eligible=True,
                    reason="unseen_source_family",
                    family_id=family_id,
                    last_used_seq=None,
                    current_seq=seq,
                    reels_since_last_use=None,
                    reels_remaining=0,
                    total_uses=0,
                    quarantined=False,
                    reserved_by_other=False,
                )
            last_seq = int(row["last_used_seq"]) if row["last_used_seq"] is not None else None
            total_uses = int(row["total_uses"])
            quarantined = bool(row["quarantined"])
            if quarantined:
                return CooldownDecision(
                    eligible=False,
                    reason=str(row["quarantine_reason"] or "quarantined"),
                    family_id=family_id,
                    last_used_seq=last_seq,
                    current_seq=seq,
                    reels_since_last_use=(seq - last_seq) if last_seq is not None else None,
                    reels_remaining=cooldown,
                    total_uses=total_uses,
                    quarantined=True,
                    reserved_by_other=False,
                )
            if last_seq is not None:
                elapsed = max(0, seq - last_seq)
                if elapsed < cooldown:
                    return CooldownDecision(
                        eligible=False,
                        reason=f"cooldown_active ({elapsed}/{cooldown} Reels elapsed)",
                        family_id=family_id,
                        last_used_seq=last_seq,
                        current_seq=seq,
                        reels_since_last_use=elapsed,
                        reels_remaining=cooldown - elapsed,
                        total_uses=total_uses,
                        quarantined=False,
                        reserved_by_other=False,
                    )
                if not allow_reuse:
                    return CooldownDecision(
                        eligible=False,
                        reason=(
                            "previously_used_permanent_exclusion "
                            f"(used {total_uses}x; cooldown {elapsed}/{cooldown} elapsed; "
                            "reuse disabled by default)"
                        ),
                        family_id=family_id,
                        last_used_seq=last_seq,
                        current_seq=seq,
                        reels_since_last_use=elapsed,
                        reels_remaining=0,
                        total_uses=total_uses,
                        quarantined=False,
                        reserved_by_other=False,
                    )
            reserved = db.execute(
                """SELECT session_id, candidate_id FROM background_reservations
                   WHERE family_id=? AND status='active' AND expires_at>?""",
                (family_id, now_iso),
            ).fetchall()
            other = any(
                not (r["session_id"] == session_id and r["candidate_id"] == candidate_id)
                for r in reserved
            )
            if other:
                return CooldownDecision(
                    eligible=False,
                    reason="reserved_by_another_reel",
                    family_id=family_id,
                    last_used_seq=last_seq,
                    current_seq=seq,
                    reels_since_last_use=(seq - last_seq) if last_seq is not None else None,
                    reels_remaining=0,
                    total_uses=total_uses,
                    quarantined=False,
                    reserved_by_other=True,
                )
            return CooldownDecision(
                eligible=True,
                reason="cooldown_satisfied" if last_seq is not None else "unused",
                family_id=family_id,
                last_used_seq=last_seq,
                current_seq=seq,
                reels_since_last_use=(seq - last_seq) if last_seq is not None else None,
                reels_remaining=0,
                total_uses=total_uses,
                quarantined=False,
                reserved_by_other=False,
            )

    def reserve(
        self,
        *,
        session_id: str,
        candidate_id: str,
        asset_id: str,
        provider: str,
        provider_asset_id: str = "",
        source_url: str = "",
        creator: str = "",
        media_kind: str = "unknown",
        sha256: str | None = None,
        fingerprint: VisualFingerprint | None = None,
        cooldown_reels: int | None = None,
        allow_reuse_after_cooldown: bool | None = None,
        ttl_minutes: int = _DEFAULT_RESERVATION_MINUTES,
    ) -> str | None:
        """Atomically reserve a source family if eligible; returns reservation_id or None."""
        cooldown = self._validate_cooldown(cooldown_reels)
        allow_reuse = (
            self.allow_reuse_after_cooldown
            if allow_reuse_after_cooldown is None
            else bool(allow_reuse_after_cooldown)
        )
        now = datetime.now(UTC)
        now_iso = now.isoformat()
        expires_iso = (now + timedelta(minutes=max(1, ttl_minutes))).isoformat()
        canonical_key = _canonical_key(provider, provider_asset_id or asset_id, source_url, sha256)
        fp_json = json.dumps(fingerprint.to_dict(), sort_keys=True) if fingerprint else None
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._expire_reservations_locked(db, now_iso)
            seq = self._seq_locked(db)
            family_id = self._find_family_locked(
                db,
                canonical_key=canonical_key,
                provider=provider,
                provider_asset_id=provider_asset_id or asset_id,
                source_url=source_url,
                sha256=sha256,
            )
            if family_id is None and fingerprint is not None:
                dup = self._find_visual_family_locked(db, fingerprint)
                if dup is not None:
                    family_id = dup.family_id
            if family_id is None:
                family_id = "fam-" + hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()[:16]
                db.execute(
                    """INSERT INTO background_source_families(
                        family_id, canonical_key, primary_asset_id, provider, provider_asset_id,
                        source_url, creator, media_kind, sha256, fingerprints_json,
                        last_used_seq, total_uses, quarantined, quarantine_reason,
                        created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,NULL,0,0,NULL,?,?)""",
                    (
                        family_id,
                        canonical_key,
                        asset_id,
                        provider.casefold(),
                        provider_asset_id or asset_id,
                        source_url,
                        creator,
                        media_kind,
                        sha256.casefold() if sha256 else None,
                        fp_json,
                        now_iso,
                        now_iso,
                    ),
                )
            else:
                row = db.execute(
                    "SELECT last_used_seq, quarantined FROM background_source_families "
                    "WHERE family_id=?",
                    (family_id,),
                ).fetchone()
                if row is not None:
                    if row["quarantined"]:
                        return None
                    if row["last_used_seq"] is not None:
                        if max(0, seq - int(row["last_used_seq"])) < cooldown:
                            return None
                        if not allow_reuse:
                            return None
            # Reject if ANY other active reservation holds this family (even within the same batch).
            conflict = db.execute(
                """SELECT 1 FROM background_reservations
                   WHERE family_id=? AND status='active' AND expires_at>?
                     AND NOT (session_id=? AND candidate_id=?)""",
                (family_id, now_iso, session_id, candidate_id),
            ).fetchone()
            if conflict is not None:
                return None
            reservation_id = f"res-{uuid.uuid4().hex[:16]}"
            db.execute(
                """INSERT INTO background_reservations(
                    reservation_id, session_id, candidate_id, family_id, asset_id,
                    reserved_at, expires_at, status
                ) VALUES(?,?,?,?,?,?,?,'active')
                ON CONFLICT(session_id, candidate_id) DO UPDATE SET
                    reservation_id=excluded.reservation_id,
                    family_id=excluded.family_id,
                    asset_id=excluded.asset_id,
                    reserved_at=excluded.reserved_at,
                    expires_at=excluded.expires_at,
                    status='active'""",
                (
                    reservation_id,
                    session_id,
                    candidate_id,
                    family_id,
                    asset_id,
                    now_iso,
                    expires_iso,
                ),
            )
            return reservation_id

    def commit_usage(
        self,
        *,
        asset_id: str,
        provider: str,
        reel_id: str,
        session_id: str | None = None,
        candidate_id: str | None = None,
        provider_asset_id: str = "",
        source_url: str = "",
        creator: str = "",
        media_kind: str = "unknown",
        sha256: str | None = None,
        fingerprint: VisualFingerprint | None = None,
        usage_type: str = "completed_reel",
        source_mode: str = "",
        transformation_recipe: str = "",
        transformed_sha256: str = "",
        used_at: str | None = None,
        allow_cooldown_bypass: bool = False,
    ) -> dict[str, Any]:
        """Record completed Reel usage, advancing global monotonic Reel sequence atomically."""
        now_iso = used_at or _now()
        canonical_key = _canonical_key(provider, provider_asset_id or asset_id, source_url, sha256)
        fp_json = json.dumps(fingerprint.to_dict(), sort_keys=True) if fingerprint else None
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # Idempotency: if this exact reel_id already committed this family, return existing seq.
            prior = db.execute(
                "SELECT seq, family_id FROM background_usage_ledger WHERE reel_id=? LIMIT 1",
                (reel_id,),
            ).fetchone()
            if prior is not None:
                return {
                    "seq": int(prior["seq"]),
                    "family_id": str(prior["family_id"]),
                    "duplicate": True,
                }

            family_id = self._find_family_locked(
                db,
                canonical_key=canonical_key,
                provider=provider,
                provider_asset_id=provider_asset_id or asset_id,
                source_url=source_url,
                sha256=sha256,
            )
            if family_id is None and fingerprint is not None:
                dup = self._find_visual_family_locked(db, fingerprint)
                if dup is not None:
                    family_id = dup.family_id
            if family_id is None:
                family_id = "fam-" + hashlib.sha256(canonical_key.encode("utf-8")).hexdigest()[:16]
                db.execute(
                    """INSERT INTO background_source_families(
                        family_id, canonical_key, primary_asset_id, provider, provider_asset_id,
                        source_url, creator, media_kind, sha256, fingerprints_json,
                        last_used_seq, total_uses, quarantined, quarantine_reason,
                        created_at, updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,NULL,0,0,NULL,?,?)""",
                    (
                        family_id,
                        canonical_key,
                        asset_id,
                        provider.casefold(),
                        provider_asset_id or asset_id,
                        source_url,
                        creator,
                        media_kind,
                        sha256.casefold() if sha256 else None,
                        fp_json,
                        now_iso,
                        now_iso,
                    ),
                )
            current = self._seq_locked(db)
            row = db.execute(
                "SELECT last_used_seq, total_uses FROM background_source_families "
                "WHERE family_id=?",
                (family_id,),
            ).fetchone()
            if not allow_cooldown_bypass and row is not None and row["last_used_seq"] is not None:
                elapsed = max(0, current - int(row["last_used_seq"]))
                if elapsed < self.cooldown_reels:
                    raise RuntimeError(
                        f"Background family {family_id} is under cooldown "
                        f"({elapsed}/{self.cooldown_reels} Reels elapsed)."
                    )
                if not self.allow_reuse_after_cooldown:
                    raise RuntimeError(
                        f"Background family {family_id} was previously used and automatic "
                        "recycling is disabled by default."
                    )
            next_seq = current + 1
            db.execute(
                "UPDATE background_sequence_state SET current_seq=?, updated_at=? "
                "WHERE singleton=1",
                (next_seq, now_iso),
            )
            db.execute(
                """UPDATE background_source_families
                   SET last_used_seq=?,
                       total_uses=total_uses+1,
                       sha256=COALESCE(sha256, ?),
                       fingerprints_json=COALESCE(fingerprints_json, ?),
                       updated_at=?
                   WHERE family_id=?""",
                (
                    next_seq,
                    sha256.casefold() if sha256 else None,
                    fp_json,
                    now_iso,
                    family_id,
                ),
            )
            db.execute(
                """INSERT INTO background_usage_ledger(
                    seq, family_id, asset_id, reel_id, session_id, usage_type,
                    source_mode, transformation_recipe, transformed_sha256, used_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    next_seq,
                    family_id,
                    asset_id,
                    reel_id,
                    session_id,
                    usage_type,
                    source_mode,
                    transformation_recipe,
                    transformed_sha256,
                    now_iso,
                ),
            )
            if transformation_recipe:
                db.execute(
                    "INSERT INTO background_recipe_history"
                    "(recipe_id, family_id, reel_id, created_at) VALUES(?,?,?,?)",
                    (transformation_recipe, family_id, reel_id, now_iso),
                )
            if session_id and candidate_id:
                db.execute(
                    "UPDATE background_reservations SET status='committed' "
                    "WHERE session_id=? AND candidate_id=?",
                    (session_id, candidate_id),
                )
            elif session_id:
                db.execute(
                    "UPDATE background_reservations SET status='committed' "
                    "WHERE session_id=? AND family_id=? AND status='active'",
                    (session_id, family_id),
                )
            return {"seq": next_seq, "family_id": family_id, "duplicate": False}

    def release_session_reservations(self, session_id: str) -> int:
        with self.connect() as db:
            cur = db.execute(
                "UPDATE background_reservations SET status='released' "
                "WHERE session_id=? AND status='active'",
                (session_id,),
            )
            return cur.rowcount

    def quarantine_family(self, family_id: str, reason: str) -> None:
        with self.connect() as db:
            db.execute(
                "UPDATE background_source_families SET quarantined=1, quarantine_reason=?, "
                "updated_at=? WHERE family_id=?",
                (reason[:300], _now(), family_id),
            )

    def record_provider_metric(
        self,
        provider: str,
        *,
        searches: int = 0,
        search_ok: int = 0,
        downloads: int = 0,
        download_ok: int = 0,
        dup_rejects: int = 0,
        quality_rejects: int = 0,
        latency_ms: int = 0,
        error: str = "",
    ) -> None:
        prov = provider.casefold()
        now = _now()
        with self.connect() as db:
            db.execute(
                """INSERT INTO background_provider_stats(
                    provider, searches, search_ok, downloads, download_ok,
                    dup_rejects, quality_rejects, total_latency_ms, last_error,
                    last_used_at, updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(provider) DO UPDATE SET
                    searches=searches+excluded.searches,
                    search_ok=search_ok+excluded.search_ok,
                    downloads=downloads+excluded.downloads,
                    download_ok=download_ok+excluded.download_ok,
                    dup_rejects=dup_rejects+excluded.dup_rejects,
                    quality_rejects=quality_rejects+excluded.quality_rejects,
                    total_latency_ms=total_latency_ms+excluded.total_latency_ms,
                    last_error=CASE
                        WHEN excluded.last_error!='' THEN excluded.last_error
                        ELSE last_error
                    END,
                    last_used_at=excluded.last_used_at,
                    updated_at=excluded.updated_at""",
                (
                    prov,
                    searches,
                    search_ok,
                    downloads,
                    download_ok,
                    dup_rejects,
                    quality_rejects,
                    max(0, latency_ms),
                    error[:240],
                    now,
                    now,
                ),
            )

    def provider_metrics(self) -> dict[str, dict[str, Any]]:
        with self.connect() as db:
            rows = db.execute("SELECT * FROM background_provider_stats").fetchall()
        result: dict[str, dict[str, Any]] = {}
        for row in rows:
            item = dict(row)
            searches = int(item["searches"])
            downloads = int(item["downloads"])
            item["search_success_rate"] = (
                round(item["search_ok"] / searches, 3) if searches else None
            )
            item["download_success_rate"] = (
                round(item["download_ok"] / downloads, 3) if downloads else None
            )
            item["avg_latency_ms"] = (
                round(item["total_latency_ms"] / searches, 1) if searches else None
            )
            result[str(item["provider"])] = item
        return result

    def record_search_history(
        self,
        *,
        provider: str,
        media_kind: str,
        query: str,
        page: int,
        sort_order: str,
        result_count: int,
    ) -> None:
        with self.connect() as db:
            db.execute(
                """INSERT INTO background_search_history(
                    provider, media_kind, query, page, sort_order, result_count, created_at
                ) VALUES(?,?,?,?,?,?,?)""",
                (
                    provider.casefold(),
                    media_kind,
                    query[:100],
                    page,
                    sort_order,
                    max(0, result_count),
                    _now(),
                ),
            )

    def prune_disposable_downloads(
        self,
        *,
        downloaded_assets: list[Any],
        max_library_bytes: int,
        max_age_days: int = 14,
    ) -> dict[str, Any]:
        """Safely expire old disposable unused downloads while keeping fingerprints & used media.

        Never removes: accepted/owner-saved assets, assets referenced by active reservations,
        or assets used in completed Reel packages. Always retains source-family fingerprints!
        """
        cutoff = datetime.now(UTC) - timedelta(days=max(1, max_age_days))
        total_bytes = sum(
            Path(a.file_path).stat().st_size
            for a in downloaded_assets
            if getattr(a, "file_path", None) and Path(a.file_path).is_file()
        )
        removed: list[str] = []
        freed = 0
        if total_bytes <= max_library_bytes:
            return {"pruned": removed, "bytes_freed": 0, "total_bytes_after": total_bytes}
        with self.connect() as db:
            active_res = {
                str(r[0])
                for r in db.execute(
                    "SELECT asset_id FROM background_reservations WHERE status='active'"
                ).fetchall()
            }
            used_ids = {
                str(r[0])
                for r in db.execute(
                    "SELECT DISTINCT asset_id FROM background_usage_ledger"
                ).fetchall()
            }
        # Only consider non-accepted, unused, unreserved files older than max_age_days first.
        candidates = []
        for asset in downloaded_assets:
            if (
                asset.review_status == "accepted"
                or asset.asset_id in active_res
                or asset.asset_id in used_ids
                or not getattr(asset, "file_path", None)
            ):
                continue
            p = Path(asset.file_path)
            if not p.is_file():
                continue
            try:
                mtime = datetime.fromtimestamp(p.stat().st_mtime, UTC)
                size = p.stat().st_size
            except OSError:
                continue
            candidates.append((mtime, size, asset.asset_id, p))
        candidates.sort(key=lambda item: item[0])
        for mtime, size, aid, path in candidates:
            if total_bytes <= max_library_bytes:
                break
            if mtime > cutoff and total_bytes <= int(max_library_bytes * 1.15):
                continue
            try:
                path.unlink(missing_ok=True)
                total_bytes -= size
                freed += size
                removed.append(aid)
            except OSError:
                continue
        return {"pruned": removed, "bytes_freed": freed, "total_bytes_after": total_bytes}

    def recent_recipes(self, limit: int = 8) -> list[str]:
        with self.connect() as db:
            rows = db.execute(
                "SELECT recipe_id FROM background_recipe_history ORDER BY entry_id DESC LIMIT ?",
                (max(1, limit),),
            ).fetchall()
        return [str(r[0]) for r in rows]

    def recent_environments(self, limit: int = 10) -> list[VisualFingerprint]:
        """Return fingerprints of the most recently used backgrounds for diversity penalties."""
        with self.connect() as db:
            rows = db.execute(
                """SELECT f.fingerprints_json
                   FROM background_usage_ledger l
                   JOIN background_source_families f ON f.family_id = l.family_id
                   WHERE f.fingerprints_json IS NOT NULL
                   ORDER BY l.seq DESC LIMIT ?""",
                (max(1, limit),),
            ).fetchall()
        result: list[VisualFingerprint] = []
        for row in rows:
            try:
                result.append(VisualFingerprint.from_dict(json.loads(row[0])))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
        return result

    def recent_creators(self, limit: int = 10) -> set[str]:
        with self.connect() as db:
            rows = db.execute(
                """SELECT f.creator FROM background_usage_ledger l
                   JOIN background_source_families f ON f.family_id = l.family_id
                   WHERE f.creator != ''
                   ORDER BY l.seq DESC LIMIT ?""",
                (max(1, limit),),
            ).fetchall()
        return {str(r[0]).casefold() for r in rows}

    def next_search_cursor(
        self, *, provider: str, query: str, media_kind: str, max_pages: int = 20
    ) -> tuple[int, str]:
        """Return (page, order) rotating popular/latest and advancing pagination across calls."""
        key = hashlib.sha256(
            f"{provider.casefold()}|{media_kind}|{query.casefold().strip()}".encode()
        ).hexdigest()[:24]
        with self.connect() as db:
            row = db.execute(
                "SELECT next_page, last_order FROM background_query_cursors WHERE cursor_key=?",
                (key,),
            ).fetchone()
            if row is None:
                return 1, "popular"
            page = max(1, min(max_pages, int(row["next_page"])))
            order = "latest" if row["last_order"] == "popular" else "popular"
            return page, order

    def advance_search_cursor(
        self,
        *,
        provider: str,
        query: str,
        media_kind: str,
        page_used: int,
        order_used: str,
        total_hits: int,
        per_page: int,
    ) -> None:
        key = hashlib.sha256(
            f"{provider.casefold()}|{media_kind}|{query.casefold().strip()}".encode()
        ).hexdigest()[:24]
        max_page = max(1, min(25, (max(0, total_hits) + max(1, per_page) - 1) // max(1, per_page)))
        next_page = page_used + 1 if page_used < max_page else 1
        with self.connect() as db:
            db.execute(
                """INSERT INTO background_query_cursors(
                    cursor_key, next_page, last_order, total_hits, updated_at
                ) VALUES(?,?,?,?,?)
                ON CONFLICT(cursor_key) DO UPDATE SET
                    next_page=excluded.next_page,
                    last_order=excluded.last_order,
                    total_hits=excluded.total_hits,
                    updated_at=excluded.updated_at""",
                (key, next_page, order_used, max(0, total_hits), _now()),
            )

    def usage_stats_for_asset(
        self,
        *,
        asset_id: str,
        provider: str,
        provider_asset_id: str = "",
        source_url: str = "",
        sha256: str | None = None,
    ) -> dict[str, Any]:
        decision = self.check_eligibility(
            asset_id=asset_id,
            provider=provider,
            provider_asset_id=provider_asset_id,
            source_url=source_url,
            sha256=sha256,
        )
        return decision.to_dict()

    def backfill_from_pipeline_history(
        self, *, quarantine_legacy_gallery: bool = True
    ) -> dict[str, int]:
        """Idempotently reconstruct usage ledger from pipeline manifests and dev gallery."""
        int_db = self.root / "data" / "intelligence.sqlite3"
        committed = 0
        quarantined_count = 0
        if int_db.is_file():
            with sqlite3.connect(f"file:{int_db.as_posix()}?mode=ro", uri=True) as idb:
                idb.row_factory = sqlite3.Row
                tables = {
                    r[0] for r in idb.execute("SELECT name FROM sqlite_master WHERE type='table'")
                }
                if "pipeline_events" in tables:
                    rows = idb.execute(
                        "SELECT session_id, payload_json, created_at FROM pipeline_events "
                        "WHERE stage='package' AND status='complete' ORDER BY created_at ASC"
                    ).fetchall()
                    for row in rows:
                        try:
                            payload = json.loads(row["payload_json"])
                        except (TypeError, json.JSONDecodeError):
                            continue
                        for folder in payload.get("packages", []):
                            manifest_path = Path(str(folder)) / "manifest.json"
                            if not manifest_path.is_file():
                                continue
                            try:
                                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                            except (OSError, json.JSONDecodeError):
                                continue
                            bg = manifest.get("background") or {}
                            asset_id = str(bg.get("asset_id") or "")
                            if not asset_id:
                                continue
                            reel_id = (
                                f"{manifest.get('candidate_id')}:{manifest.get('revision_id')}"
                            )
                            res = self.commit_usage(
                                asset_id=asset_id,
                                provider=str(bg.get("provider") or "unknown"),
                                provider_asset_id=asset_id,
                                source_url=str(bg.get("source_page") or ""),
                                creator=str(bg.get("creator") or ""),
                                media_kind="video"
                                if str(bg.get("mode", "")).startswith("moving")
                                else "photo",
                                sha256=str(bg.get("asset_sha256") or "") or None,
                                reel_id=reel_id,
                                session_id=str(row["session_id"]),
                                usage_type="historical_backfill",
                                source_mode=str(bg.get("mode") or ""),
                                used_at=str(row["created_at"]),
                                allow_cooldown_bypass=True,
                            )
                            if not res["duplicate"]:
                                committed += 1

        if quarantine_legacy_gallery:
            gallery = (
                self.root
                / "references"
                / "reports"
                / "static-renderer-gallery"
                / "creative-review"
                / "gallery.json"
            )
            if gallery.is_file():
                try:
                    data = json.loads(gallery.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    data = {}
                for record in data.get("records", []):
                    aid = str(record.get("id") or "")
                    if not aid:
                        continue
                    self.register_family(
                        asset_id=aid,
                        provider="pexels",
                        provider_asset_id=aid,
                        source_url=str(record.get("page") or ""),
                        creator=str(record.get("author") or ""),
                        media_kind="photo",
                        quarantined=True,
                        quarantine_reason=LEGACY_GALLERY_QUARANTINE_REASON,
                    )
                    quarantined_count += 1
        return {
            "historical_reels_committed": committed,
            "legacy_assets_quarantined": quarantined_count,
        }

    def inventory_summary(self, *, downloaded_assets: list[Any]) -> dict[str, Any]:
        """Compute accurate cooldown-aware inventory dashboard statistics."""
        seq = self.current_sequence()
        photos = 0
        videos = 0
        eligible_photos = 0
        eligible_videos = 0
        under_cooldown = 0
        quarantined = 0
        recently_used = 0
        by_category: dict[str, int] = {}
        for asset in downloaded_assets:
            kind = str(getattr(asset, "media_kind", "photo"))
            if kind == "video":
                videos += 1
            else:
                photos += 1
            decision = self.check_eligibility(
                asset_id=str(asset.asset_id),
                provider=str(asset.provider),
                provider_asset_id=str(getattr(asset, "provider_asset_id", "")),
                source_url=str(getattr(asset, "listing_url", "")),
                sha256=getattr(asset, "sha256", None),
            )
            if decision.quarantined:
                quarantined += 1
            elif decision.last_used_seq is not None and decision.reels_remaining > 0:
                under_cooldown += 1
                if (
                    decision.reels_since_last_use is not None
                    and decision.reels_since_last_use <= 20
                ):
                    recently_used += 1
            elif decision.eligible:
                if kind == "video":
                    eligible_videos += 1
                else:
                    eligible_photos += 1
                cat = str(getattr(asset, "category", "") or "uncategorized").casefold()
                by_category[cat] = by_category.get(cat, 0) + 1
        eligible_total = eligible_photos + eligible_videos
        with self.connect() as db:
            rej_count = (
                int(db.execute("SELECT COUNT(*) FROM background_rejections").fetchone()[0])
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='background_rejections'"
                ).fetchone()
                else 0
            )
            family_count = int(
                db.execute("SELECT COUNT(*) FROM background_source_families").fetchone()[0]
            )
        return {
            "current_reel_sequence": seq,
            "cooldown_reels": self.cooldown_reels,
            "allow_reuse_after_cooldown": self.allow_reuse_after_cooldown,
            "total_source_families": family_count,
            "total_unique_images": photos,
            "total_unique_videos": videos,
            "unused_eligible_total": eligible_total,
            "unused_eligible_images": eligible_photos,
            "unused_eligible_videos": eligible_videos,
            "under_cooldown": under_cooldown,
            "recently_used_last_20": recently_used,
            "quarantined": quarantined,
            "rejected_candidates": rej_count,
            "eligible_by_category": dict(sorted(by_category.items())),
            "estimated_remaining_reels": eligible_total,
            "estimated_days_at_2_per_day": round(eligible_total / 2, 1),
        }

    def _validate_cooldown(self, override: int | None) -> int:
        value = self.cooldown_reels if override is None else int(override)
        if value < MIN_COOLDOWN_REELS:
            raise ValueError(
                f"Background cooldown cannot be below {MIN_COOLDOWN_REELS} completed Reels."
            )
        return value

    @staticmethod
    def _seq_locked(db: sqlite3.Connection) -> int:
        row = db.execute(
            "SELECT current_seq FROM background_sequence_state WHERE singleton=1"
        ).fetchone()
        return int(row[0]) if row else 0

    @staticmethod
    def _expire_reservations_locked(db: sqlite3.Connection, now_iso: str) -> None:
        db.execute(
            "UPDATE background_reservations SET status='released' "
            "WHERE status='active' AND expires_at<=?",
            (now_iso,),
        )

    @staticmethod
    def _find_family_locked(
        db: sqlite3.Connection,
        *,
        canonical_key: str,
        provider: str,
        provider_asset_id: str,
        source_url: str,
        sha256: str | None,
    ) -> str | None:
        row = db.execute(
            "SELECT family_id FROM background_source_families WHERE canonical_key=?",
            (canonical_key,),
        ).fetchone()
        if row:
            return str(row[0])
        if sha256:
            row = db.execute(
                "SELECT family_id FROM background_source_families WHERE sha256=? LIMIT 1",
                (sha256.casefold(),),
            ).fetchone()
            if row:
                return str(row[0])
        if provider and provider_asset_id:
            row = db.execute(
                "SELECT family_id FROM background_source_families "
                "WHERE provider=? AND provider_asset_id=? LIMIT 1",
                (provider.casefold(), provider_asset_id),
            ).fetchone()
            if row:
                return str(row[0])
        if source_url:
            row = db.execute(
                "SELECT family_id FROM background_source_families WHERE source_url=? LIMIT 1",
                (source_url,),
            ).fetchone()
            if row:
                return str(row[0])
        return None

    @staticmethod
    def _find_visual_family_locked(
        db: sqlite3.Connection, fingerprint: VisualFingerprint
    ) -> FamilyMatch | None:
        rows = db.execute(
            """SELECT family_id, primary_asset_id, fingerprints_json, last_used_seq,
                      total_uses, quarantined
               FROM background_source_families
               WHERE fingerprints_json IS NOT NULL"""
        ).fetchall()
        for row in rows:
            try:
                other = VisualFingerprint.from_dict(json.loads(row["fingerprints_json"]))
            except (TypeError, ValueError, json.JSONDecodeError):
                continue
            sim = compare_fingerprints(fingerprint, other)
            if sim.classification in {"exact_duplicate", "near_duplicate"}:
                return FamilyMatch(
                    family_id=str(row["family_id"]),
                    asset_id=str(row["primary_asset_id"]),
                    similarity=sim,
                    last_used_seq=(
                        int(row["last_used_seq"]) if row["last_used_seq"] is not None else None
                    ),
                    total_uses=int(row["total_uses"]),
                    quarantined=bool(row["quarantined"]),
                )
        return None


def _canonical_key(
    provider: str, provider_asset_id: str, source_url: str, sha256: str | None
) -> str:
    prov = (provider or "unknown").strip().casefold()
    pid = (provider_asset_id or "").strip().casefold()
    if pid:
        return f"{prov}:{pid}"
    if sha256:
        return f"sha256:{sha256.strip().casefold()}"
    return f"url:{source_url.strip().casefold()}"


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
