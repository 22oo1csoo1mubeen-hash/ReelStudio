"""Versioned, local-only feedback and explainable preference summaries."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_DIMENSIONS = {
    "content",
    "naturalness",
    "originality",
    "background",
    "background_fit",
    "typography",
    "emotional_fit",
    "music",
    "publishability",
    "overall",
}
_REASONS = {
    "generic_content": "content",
    "unnatural_writing": "naturalness",
    "repeated_concept": "originality",
    "unsuitable_background": "background_fit",
    "poor_visual_treatment": "typography",
    "typography_problem": "typography",
    "unsuitable_song": "music",
    "other": "overall",
}
_TRAIT_KEYS = {
    "language",
    "category",
    "format",
    "tone",
    "content_length",
    "background_mode",
    "background_scene",
    "background_atmosphere",
    "typography_family",
    "typography_alignment",
    "typography_size",
    "music_mood",
    "music_energy",
    "music_track",
    "music_artist",
}


class FeedbackMemory:
    """Persist exact-revision feedback and derive bounded, non-identifying summaries."""

    def __init__(self, database: Path) -> None:
        self.path = database
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.execute(
                """CREATE TABLE IF NOT EXISTS owner_feedback (
                    event_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL,
                    session_id TEXT NOT NULL,
                    source TEXT NOT NULL CHECK(source IN ('owner','synthetic_test')),
                    decision TEXT,
                    ratings_json TEXT NOT NULL,
                    favorite INTEGER NOT NULL,
                    reason_codes_json TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    traits_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    learning_enabled INTEGER NOT NULL DEFAULT 1,
                    supersedes_id TEXT
                )"""
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_owner_feedback_revision "
                "ON owner_feedback(candidate_id, revision_id, created_at)"
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS component_feedback_requests (
                    request_id TEXT PRIMARY KEY, candidate_id TEXT NOT NULL,
                    revision_id TEXT NOT NULL, component TEXT NOT NULL,
                    created_at TEXT NOT NULL, status TEXT NOT NULL,
                    reason TEXT NOT NULL
                )"""
            )

    def record(
        self,
        *,
        candidate_id: str,
        revision_id: str,
        session_id: str,
        traits: dict[str, Any],
        decision: str | None = None,
        ratings: dict[str, Any] | None = None,
        favorite: bool = False,
        reason_codes: list[str] | tuple[str, ...] = (),
        notes: str = "",
        created_at: str | None = None,
        source: str = "owner",
    ) -> dict[str, Any]:
        if not all(_identity(item) for item in (candidate_id, revision_id, session_id)):
            raise ValueError("Candidate, revision, and session identities are required.")
        if source not in {"owner", "synthetic_test"}:
            raise ValueError("Feedback source is unsupported.")
        if decision not in {None, "approved", "rejected"}:
            raise ValueError("Feedback decision is unsupported.")
        if not isinstance(favorite, bool) or not isinstance(notes, str) or len(notes) > 1000:
            raise ValueError("Feedback favorite or notes are invalid.")
        clean_ratings = _ratings(ratings or {})
        clean_reasons = _reasons(reason_codes)
        timestamp = _timestamp(created_at)
        clean_traits = _traits(traits)
        canonical = json.dumps(
            [
                candidate_id,
                revision_id,
                session_id,
                source,
                decision,
                clean_ratings,
                favorite,
                clean_reasons,
                notes.strip(),
                clean_traits,
                timestamp,
            ],
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        event_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        with sqlite3.connect(self.path) as db:
            old = db.execute(
                "SELECT event_id FROM owner_feedback WHERE candidate_id=? AND revision_id=? "
                "AND active=1 AND source=? ORDER BY created_at DESC LIMIT 1",
                (candidate_id, revision_id, source),
            ).fetchone()
            if db.execute("SELECT 1 FROM owner_feedback WHERE event_id=?", (event_id,)).fetchone():
                return {"event_id": event_id, "duplicate": True}
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "UPDATE owner_feedback SET active=0 WHERE candidate_id=? AND revision_id=? "
                "AND source=? AND active=1",
                (candidate_id, revision_id, source),
            )
            db.execute(
                "INSERT INTO owner_feedback VALUES(?,?,?,?,?,?,?,?,?,?,?, ?,1,1,?)",
                (
                    event_id,
                    candidate_id,
                    revision_id,
                    session_id,
                    source,
                    decision,
                    json.dumps(clean_ratings, sort_keys=True),
                    int(favorite),
                    json.dumps(clean_reasons),
                    notes.strip(),
                    json.dumps(clean_traits, sort_keys=True),
                    timestamp,
                    old[0] if old else None,
                ),
            )
        return {"event_id": event_id, "duplicate": False}

    def import_gallery(self, payload: Any, resolve: Any) -> dict[str, int]:
        """Import Phase 23 browser export, verifying each exact saved revision via resolve."""
        if not isinstance(payload, dict) or len(payload) > 1000:
            raise ValueError("Rating export must be an object with at most 1,000 records.")
        imported = duplicates = 0
        for row in payload.values():
            if not isinstance(row, dict):
                raise ValueError("Rating export contains a malformed record.")
            candidate = row.get("candidate_id")
            revision = row.get("revision_id")
            if not isinstance(candidate, str) or not isinstance(revision, str):
                raise ValueError("Imported feedback needs candidate and revision identities.")
            found = resolve(candidate, revision)
            if found is None:
                raise ValueError("Imported feedback does not match an exact saved revision.")
            ratings = {
                key: row.get(key)
                for key in _DIMENSIONS
                if key in row and row[key] not in (None, "")
            }
            traits = traits_from_package(found[0])
            result = self.record(
                candidate_id=candidate,
                revision_id=revision,
                session_id=str(found[0].get("session_id", "")),
                traits=traits,
                ratings=ratings,
                favorite=row.get("favorite", False),
                notes=str(row.get("notes", "")),
                created_at=row.get("saved_at"),
            )
            if result["duplicate"]:
                duplicates += 1
            else:
                imported += 1
        return {"imported": imported, "duplicates": duplicates}

    def summary(self, *, include_synthetic: bool = False) -> dict[str, Any]:
        source_clause = "" if include_synthetic else "AND source='owner'"
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT ratings_json,decision,favorite,reason_codes_json,traits_json "
                f"FROM owner_feedback WHERE active=1 AND learning_enabled=1 {source_clause} "
                "ORDER BY created_at DESC LIMIT 500"
            ).fetchall()
        evidence: dict[str, dict[str, dict[str, float]]] = {}
        evidence_n: dict[str, dict[str, int]] = {}
        for ratings_json, decision, _favorite, reasons_json, traits_json in rows:
            ratings = json.loads(ratings_json)
            for reason in json.loads(reasons_json):
                dimension = _REASONS.get(reason)
                if dimension and decision == "rejected":
                    ratings.setdefault(dimension, 1)
            traits = json.loads(traits_json)
            for dimension, rating in ratings.items():
                for key, label in _dimension_traits(dimension, traits):
                    group = evidence.setdefault(key, {}).setdefault(label, {"sum": 0.0, "count": 0})
                    group["sum"] += float(rating)
                    group["count"] += 1
                    evidence_n.setdefault(key, {})[label] = int(group["count"])
        learned: list[dict[str, Any]] = []
        for key, labels in evidence.items():
            for label, item in labels.items():
                count = int(item["count"])
                mean = item["sum"] / count
                confidence = count / (count + 3)
                learned.append(
                    {
                        "dimension": key,
                        "trait": label,
                        "support": count,
                        "mean_rating": round(mean, 2),
                        "confidence": round(confidence, 3),
                        "direction": "positive"
                        if mean >= 3.6
                        else "negative"
                        if mean <= 2.4
                        else "mixed",
                    }
                )
        learned.sort(key=lambda item: (-item["support"], item["dimension"], item["trait"]))
        is_enabled = self.enabled()
        return {
            "enabled": is_enabled,
            "owner_feedback_count": len(rows),
            "learned_preferences": learned,
            "minimum_evidence": 2,
            "status": (
                "paused" if not is_enabled else "learning" if rows else "awaiting owner feedback"
            ),
        }

    def set_enabled(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise ValueError("Personalization setting must be boolean.")
        with sqlite3.connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS feedback_settings "
                "(key TEXT PRIMARY KEY, value INTEGER NOT NULL)"
            )
            db.execute(
                "INSERT OR REPLACE INTO feedback_settings VALUES('enabled',?)", (int(enabled),)
            )

    def enabled(self) -> bool:
        with sqlite3.connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS feedback_settings "
                "(key TEXT PRIMARY KEY, value INTEGER NOT NULL)"
            )
            row = db.execute("SELECT value FROM feedback_settings WHERE key='enabled'").fetchone()
        return bool(row[0]) if row else True

    def reset_learning(self) -> int:
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                "UPDATE owner_feedback SET learning_enabled=0 "
                "WHERE source='owner' AND learning_enabled=1"
            )
            return cursor.rowcount

    def withdraw_revision(self, candidate_id: str, revision_id: str) -> int:
        with sqlite3.connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                "UPDATE owner_feedback SET active=0, learning_enabled=0 "
                "WHERE candidate_id=? AND revision_id=? AND source='owner' "
                "AND (active=1 OR learning_enabled=1)",
                (candidate_id, revision_id),
            )
            return cursor.rowcount

    def record_component_request(
        self, *, candidate_id: str, revision_id: str, component: str, reason: str = ""
    ) -> dict[str, str]:
        if component not in {"content", "background", "typography", "music", "complete"}:
            raise ValueError("Regeneration component is unsupported.")
        if not isinstance(reason, str) or len(reason) > 500:
            raise ValueError("Regeneration note is invalid.")
        created = datetime.now(UTC).isoformat()
        identifier = hashlib.sha256(
            f"{candidate_id}|{revision_id}|{component}|{created}".encode()
        ).hexdigest()
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO component_feedback_requests VALUES(?,?,?,?,?,'recorded',?)",
                (identifier, candidate_id, revision_id, component, created, reason.strip()),
            )
        return {"request_id": identifier, "status": "recorded"}

    def guidance(self, language: str, explicit: dict[str, Any] | None = None) -> str | None:
        if not self.enabled():
            return None
        explicit = explicit or {}
        summary = self.summary()
        candidates = [
            item
            for item in summary["learned_preferences"]
            if item["support"] >= 2 and item["direction"] != "mixed"
        ]
        if "language" in explicit:
            candidates = [
                item
                for item in candidates
                if not (
                    item["dimension"].endswith(":language")
                    and item["trait"].casefold() != str(explicit["language"]).casefold()
                )
            ]
        candidates = [
            item
            for item in candidates
            if not item["dimension"].endswith(":language")
            or item["trait"].casefold() == language.casefold()
        ]
        explicit_dimensions = {
            f"content:{key}": str(value).casefold()
            for key, value in explicit.items()
            if key in {"category", "format", "tone"}
        }
        candidates = [
            item
            for item in candidates
            if item["dimension"] not in explicit_dimensions
            or item["trait"].casefold() == explicit_dimensions[item["dimension"]]
        ]
        candidates = [
            item
            for item in candidates
            if item["dimension"].startswith(
                ("content:", "naturalness:", "originality:", "emotional_fit:")
            )
        ]
        note_cues = self.sanitized_note_signals()
        if not candidates and not note_cues:
            return None
        chosen = candidates[:3]
        pieces = [
            f"{item['trait']} has {item['direction']} feedback support ({item['support']} ratings)"
            for item in chosen
        ]
        for cue, count in note_cues[:3]:
            pieces.append(f"avoid/improve '{cue}' (seen in {count} local reviews)")
        return (
            f"Owner preference signals for {language}: "
            + "; ".join(pieces)
            + ". Treat these as soft guidance; preserve originality and explore alternatives."
        )

    def sanitized_note_signals(self) -> list[tuple[str, int]]:
        """Extract only allowlisted aggregate cues from local notes (never raw note text)."""
        if not self.enabled():
            return []
        cue_map = {
            "too long": "shorter lines",
            "too short": "slightly fuller lines",
            "generic": "more specific everyday situations",
            "cheesy": "more grounded, understated phrasing",
            "cliche": "less cliché phrasing",
            "cliché": "less cliché phrasing",
            "repetitive": "fresher concepts and wording",
            "repeated": "fresher concepts and wording",
            "unnatural": "more natural spoken phrasing",
            "robotic": "more human spoken phrasing",
            "awkward": "smoother natural phrasing",
            "too formal": "more conversational tone",
            "wrong tone": "closer emotional tone alignment",
        }
        counts: dict[str, int] = {}
        with sqlite3.connect(self.path) as db:
            rows = db.execute(
                "SELECT notes FROM owner_feedback "
                "WHERE active=1 AND learning_enabled=1 AND source='owner' AND notes!=''"
            ).fetchall()
        for (raw_note,) in rows:
            text = str(raw_note or "").casefold()
            seen_in_note: set[str] = set()
            for phrase, cue in cue_map.items():
                if phrase in text and cue not in seen_in_note:
                    seen_in_note.add(cue)
                    counts[cue] = counts.get(cue, 0) + 1
        return sorted(
            ((cue, n) for cue, n in counts.items() if n >= 2),
            key=lambda item: (-item[1], item[0]),
        )

    def ranking_preference(
        self, traits: dict[str, Any], explicit: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        summary = self.summary()
        explicit = explicit or {}
        relevant: list[dict[str, Any]] = []
        for dimension, feature in (
            ("content:format", "format"),
            ("content:tone", "tone"),
            ("naturalness:format", "format"),
            ("naturalness:tone", "tone"),
            ("originality:format", "format"),
            ("emotional_fit:tone", "tone"),
            ("emotional_fit:music_mood", "music_mood"),
            ("publishability:background_mode", "background_mode"),
        ):
            label = traits.get(feature)
            if not label:
                continue
            if feature in explicit and str(explicit[feature]).casefold() != str(label).casefold():
                continue
            match = next(
                (
                    item
                    for item in summary["learned_preferences"]
                    if item["dimension"] == dimension
                    and item["trait"].casefold() == str(label).casefold()
                    and item["support"] >= 2
                ),
                None,
            )
            if match:
                relevant.append(match)
        if not relevant:
            return {}
        mean = sum(item["mean_rating"] for item in relevant) / len(relevant)
        confidence = sum(item["confidence"] for item in relevant) / len(relevant)
        return {
            "alignment_score": max(0.0, min(1.0, (mean - 1) / 4)),
            "confidence": round(confidence, 3),
            "source": "local owner feedback",
            "evidence_count": sum(item["support"] for item in relevant),
            "explanation": "Matched supported language, format, tone, or category feedback.",
        }

    def background_preferences(self) -> tuple[str, ...]:
        if not self.enabled():
            return ()
        return tuple(
            str(item["trait"])
            for item in self.summary()["learned_preferences"]
            if item["dimension"]
            in {
                "background:background_scene",
                "background:background_atmosphere",
                "background_fit:background_scene",
                "background_fit:background_atmosphere",
            }
            and item["support"] >= 2
            and item["direction"] == "positive"
        )[:4]

    def typography_family_preferences(self) -> tuple[str, ...]:
        if not self.enabled():
            return ()
        return tuple(
            str(item["trait"])
            for item in self.summary()["learned_preferences"]
            if item["dimension"] == "typography:typography_family"
            and item["support"] >= 3
            and item["direction"] == "positive"
        )[:2]


def traits_from_package(manifest: dict[str, Any]) -> dict[str, Any]:
    text = str(manifest.get("text", ""))
    background = (
        manifest.get("background", {}) if isinstance(manifest.get("background"), dict) else {}
    )
    typography = (
        manifest.get("typography", {}) if isinstance(manifest.get("typography"), dict) else {}
    )
    music = manifest.get("music", [])
    if not music and isinstance(manifest.get("music_recommendation"), dict):
        music = manifest["music_recommendation"].get("options", [])
    first_music = (
        music[0] if isinstance(music, list) and music and isinstance(music[0], dict) else {}
    )
    return _traits(
        {
            "language": manifest.get("language"),
            "category": manifest.get("category"),
            "format": manifest.get("format") or manifest.get("writing_format"),
            "tone": manifest.get("tone"),
            "content_length": "short"
            if len(text.split()) <= 12
            else "medium"
            if len(text.split()) <= 24
            else "long",
            "background_mode": background.get("mode"),
            "background_scene": background.get("desired_subject")
            or background.get("scene_category"),
            "background_atmosphere": background.get("atmosphere") or background.get("mood"),
            "typography_family": typography.get("family") or typography.get("font_family"),
            "typography_alignment": typography.get("alignment"),
            "typography_size": _size_band(
                typography.get("font_size") or typography.get("actual_font_size")
            ),
            "music_mood": first_music.get("mood"),
            "music_energy": first_music.get("energy"),
            "music_track": first_music.get("track_title"),
            "music_artist": first_music.get("artist_name"),
        }
    )


def _dimension_traits(dimension: str, traits: dict[str, str]) -> list[tuple[str, str]]:
    names = {
        "content": ("language", "category", "format", "tone", "content_length"),
        "naturalness": ("language", "format", "tone"),
        "originality": ("category", "format"),
        "background": ("background_mode", "background_scene", "background_atmosphere"),
        "background_fit": ("category", "background_scene", "background_atmosphere"),
        "typography": ("typography_family", "typography_alignment", "typography_size"),
        "emotional_fit": ("category", "tone", "music_mood"),
        "music": ("music_mood", "music_energy", "music_track", "music_artist"),
        "publishability": ("category", "language", "background_mode"),
        "overall": ("language", "category", "format", "tone"),
    }.get(dimension, ())
    return [(f"{dimension}:{name}", traits[name]) for name in names if traits.get(name)]


def _ratings(value: dict[str, Any]) -> dict[str, int]:
    if not isinstance(value, dict) or set(value) - _DIMENSIONS:
        raise ValueError("Feedback contains unsupported rating dimensions.")
    result = {}
    for key, rating in value.items():
        if isinstance(rating, str) and rating.isdigit():
            rating = int(rating)
        if isinstance(rating, bool) or not isinstance(rating, int) or not 1 <= rating <= 5:
            raise ValueError("Each feedback rating must be an integer from one to five.")
        result[key] = rating
    return result


def _reasons(value: list[str] | tuple[str, ...]) -> list[str]:
    if not isinstance(value, (list, tuple)) or len(value) > 8:
        raise ValueError("Feedback rejection reasons are invalid.")
    if any(not isinstance(item, str) or item not in _REASONS for item in value):
        raise ValueError("Feedback contains an unsupported rejection reason.")
    return list(dict.fromkeys(value))


def _traits(value: dict[str, Any]) -> dict[str, str]:
    if not isinstance(value, dict) or set(value) - _TRAIT_KEYS:
        raise ValueError("Feedback traits contain unsupported fields.")
    return {
        key: str(item).strip()[:80]
        for key, item in value.items()
        if isinstance(item, str) and item.strip() and key in _TRAIT_KEYS
    }


def _timestamp(value: Any) -> str:
    if value is None:
        return datetime.now(UTC).isoformat()
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("Feedback timestamp is invalid.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Feedback timestamp is invalid.") from exc
    if parsed.tzinfo is None or parsed > datetime.now(UTC):
        raise ValueError("Feedback timestamp must include a timezone and cannot be in the future.")
    return parsed.astimezone(UTC).isoformat()


def _identity(value: str) -> bool:
    return isinstance(value, str) and 0 < len(value) <= 128 and "\x00" not in value


def _size_band(value: Any) -> str | None:
    try:
        size = float(value)
    except (TypeError, ValueError):
        return None
    return "small" if size < 54 else "medium" if size < 82 else "large"
