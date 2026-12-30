"""Rolling 5 GB storage policy, rejected-Reel media cleanup, and strict review gate helpers.

Safety invariants:
- NEVER deletes or mutates SQLite databases (`data/*.sqlite3`).
- NEVER deletes outside `references/reports/pipeline/` or `assets/backgrounds/`.
- Preserves `manifest.json` metadata records (marking `media_deleted: true`) so permanent
  history, provenance, text fingerprints, and background/music cooldowns stay intact.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_VIDEO_SUFFIXES = {".mp4", ".mov", ".webm", ".mkv"}


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def _unlink_safe(path: Path, allowed_root: Path) -> int:
    if not path.is_file() or not _is_within(path, allowed_root):
        return 0
    try:
        size = path.stat().st_size
        path.unlink(missing_ok=True)
        return size
    except OSError:
        return 0


def _mark_manifest_deleted(manifest_path: Path, reason: str) -> None:
    if not manifest_path.is_file():
        return
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        data["media_deleted"] = True
        data["media_deleted_reason"] = reason
        data["media_deleted_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        temp = manifest_path.with_suffix(".json.partial")
        temp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(manifest_path)
    except (OSError, json.JSONDecodeError):
        pass


def pipeline_video_bytes(project_root: Path) -> int:
    pipe_root = project_root.resolve() / "references" / "reports" / "pipeline"
    if not pipe_root.is_dir():
        return 0
    total = 0
    for path in pipe_root.rglob("*"):
        if path.is_file() and path.suffix.lower() in _VIDEO_SUFFIXES:
            try:
                total += path.stat().st_size
            except OSError:
                continue
    return total


def delete_reel_media(
    project_root: Path,
    *,
    candidate_id: str,
    revision_id: str,
    session_id: str | None = None,
    reason: str = "rejected_by_owner",
) -> dict[str, Any]:
    """Delete video MP4s for one Reel revision (package + working renders) while keeping DB."""
    pipe_root = (project_root.resolve() / "references" / "reports" / "pipeline").resolve()
    if not pipe_root.is_dir():
        return {"files_removed": 0, "bytes_freed": 0}
    rev_key = hashlib.sha256(revision_id.encode()).hexdigest()[:12]
    removed = 0
    freed = 0

    # Locate matching session directory if provided, else scan review folders.
    search_roots = (
        [pipe_root / "phase19-review" / session_id]
        if session_id and (pipe_root / "phase19-review" / session_id).is_dir()
        else list((pipe_root / "phase19-review").glob("*"))
        if (pipe_root / "phase19-review").is_dir()
        else []
    )
    for sess_dir in search_roots:
        if not sess_dir.is_dir():
            continue
        pkg_dir = sess_dir / "packages" / candidate_id / rev_key
        if pkg_dir.is_dir():
            for fname in ("reel.mp4", "reel.partial.mp4"):
                b = _unlink_safe(pkg_dir / fname, pipe_root)
                if b:
                    removed += 1
                    freed += b
            _mark_manifest_deleted(pkg_dir / "manifest.json", reason)
        renders_dir = sess_dir / "renders"
        if renders_dir.is_dir():
            for p in renders_dir.glob(f"{candidate_id}*.mp4"):
                b = _unlink_safe(p, pipe_root)
                if b:
                    removed += 1
                    freed += b
            trans_dir = renders_dir / "transformed"
            if trans_dir.is_dir():
                for p in trans_dir.glob(f"{candidate_id}*"):
                    if p.is_file() and p.suffix.lower() in _VIDEO_SUFFIXES:
                        b = _unlink_safe(p, pipe_root)
                        if b:
                            removed += 1
                            freed += b
    return {"files_removed": removed, "bytes_freed": freed}


def cleanup_unselected_renders(
    project_root: Path,
    *,
    session_id: str,
    selected_candidate_ids: set[str],
) -> dict[str, Any]:
    """Delete working render MP4s & transformed videos for candidates not selected in session."""
    pipe_root = (project_root.resolve() / "references" / "reports" / "pipeline").resolve()
    renders_dir = pipe_root / "phase19-review" / session_id / "renders"
    if not renders_dir.is_dir():
        return {"files_removed": 0, "bytes_freed": 0}
    removed = 0
    freed = 0
    for p in list(renders_dir.glob("*.mp4")):
        if not any(p.name.startswith(cid) for cid in selected_candidate_ids):
            b = _unlink_safe(p, pipe_root)
            if b:
                removed += 1
                freed += b
    trans_dir = renders_dir / "transformed"
    if trans_dir.is_dir():
        for p in list(trans_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in _VIDEO_SUFFIXES:
                if not any(p.name.startswith(cid) for cid in selected_candidate_ids):
                    b = _unlink_safe(p, pipe_root)
                    if b:
                        removed += 1
                        freed += b
    return {"files_removed": removed, "bytes_freed": freed}


def cleanup_consumed_raw_background(
    project_root: Path,
    *,
    asset_id: str,
    file_path: str | None,
) -> int:
    """Remove a raw downloaded background file once its Reel is packaged and DB hash saved.

    Preserves owner-accepted background files and keeps all SQLite cooldown/fingerprint records.
    """
    if not file_path:
        return 0
    bg_root = (project_root.resolve() / "assets" / "backgrounds").resolve()
    target = Path(file_path)
    if not target.is_file() or not _is_within(target, bg_root):
        return 0
    try:
        from reelstudio.media.background_library import BackgroundLibrary

        lib = BackgroundLibrary(project_root)
        item = next((a for a in lib.list() if a.asset_id == asset_id), None)
        if item is not None and item.review_status == "accepted":
            return 0
    except Exception:
        return 0
    return _unlink_safe(target, bg_root)


def purge_rejected_reels(
    project_root: Path, rejected_items: list[tuple[str, str]]
) -> dict[str, Any]:
    """Delete video files for all already-rejected Reels while preserving DB memory."""
    total_files = 0
    total_bytes = 0
    for cid, rid in rejected_items:
        res = delete_reel_media(
            project_root,
            candidate_id=cid,
            revision_id=rid,
            reason="rejected_by_owner",
        )
        total_files += int(res["files_removed"])
        total_bytes += int(res["bytes_freed"])
    return {
        "reels_processed": len(rejected_items),
        "files_removed": total_files,
        "bytes_freed": total_bytes,
    }


def enforce_approved_storage_cap(
    project_root: Path,
    *,
    max_mb: int = 5000,
    reviews_by_candidate: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Evict oldest approved Reel MP4s when total saved Reel video storage exceeds max_mb.

    Never deletes pending/unreviewed Reels awaiting owner Approve/Reject decision.
    """
    pipe_root = (project_root.resolve() / "references" / "reports" / "pipeline").resolve()
    limit_bytes = max(100, int(max_mb)) * 1024 * 1024
    total = pipeline_video_bytes(project_root)
    if total <= limit_bytes or not pipe_root.is_dir():
        return {
            "evicted_reels": [],
            "bytes_freed": 0,
            "total_bytes_after": total,
            "limit_bytes": limit_bytes,
        }
    candidates: list[tuple[float, str, str, str | None]] = []
    for manifest_path in (pipe_root / "phase19-review").glob("*/packages/*/*/manifest.json"):
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("media_deleted") is True:
            continue
        cid = str(data.get("candidate_id") or "")
        rid = str(data.get("revision_id") or "")
        sid = str(data.get("session_id") or "") or None
        rev = reviews_by_candidate.get(cid)
        if not (rev and rev.get("revision_id") == rid and rev.get("decision") == "approved"):
            continue
        video_file = manifest_path.parent / "reel.mp4"
        if not video_file.is_file():
            continue
        ts = video_file.stat().st_mtime
        candidates.append((ts, cid, rid, sid))
    candidates.sort(key=lambda item: item[0])
    evicted: list[str] = []
    freed = 0
    for _ts, cid, rid, sid in candidates:
        if total <= limit_bytes:
            break
        res = delete_reel_media(
            project_root,
            candidate_id=cid,
            revision_id=rid,
            session_id=sid,
            reason="storage_cap_rotated",
        )
        fb = int(res["bytes_freed"])
        if fb > 0:
            total = max(0, total - fb)
            freed += fb
            evicted.append(rid)
    return {
        "evicted_reels": evicted,
        "bytes_freed": freed,
        "total_bytes_after": total,
        "limit_bytes": limit_bytes,
    }


def pending_unreviewed_reels(packages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return latest-revision packages lacking explicit 'approved' or 'rejected' review.

    Superseded revisions from regeneration are ignored because only each candidate's
    latest revision is shown for owner review in Today's reels.
    """
    latest_by_candidate: dict[str, dict[str, Any]] = {}
    for item in packages:
        cid = str(item.get("candidate_id") or "")
        rid = str(item.get("revision_id") or "")
        if not cid or not rid:
            continue
        latest_by_candidate[cid] = item

    pending: list[dict[str, Any]] = []
    for item in latest_by_candidate.values():
        rid = str(item.get("revision_id") or "")
        rev = item.get("review")
        if (
            isinstance(rev, dict)
            and rev.get("revision_id") == rid
            and rev.get("decision") in {"approved", "rejected"}
        ):
            continue
        pending.append(item)
    return pending
