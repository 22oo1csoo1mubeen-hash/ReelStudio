"""Isolated tests for 5 GB rolling storage policy, rejected cleanup, and strict review gate."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from pathlib import Path

import pytest

from reelstudio.media.background_settings import load_background_settings
from reelstudio.media.storage_policy import (
    cleanup_consumed_raw_background,
    cleanup_unselected_renders,
    delete_reel_media,
    enforce_approved_storage_cap,
    pending_unreviewed_reels,
)


def _make_package(
    root: Path,
    *,
    session_id: str,
    candidate_id: str,
    revision_id: str,
    size_bytes: int = 2000,
    mtime: float | None = None,
) -> tuple[Path, Path]:
    rev_key = hashlib.sha256(revision_id.encode()).hexdigest()[:12]
    sess_dir = root / "references" / "reports" / "pipeline" / "phase19-review" / session_id
    pkg_dir = sess_dir / "packages" / candidate_id / rev_key
    renders_dir = sess_dir / "renders"
    trans_dir = renders_dir / "transformed"
    pkg_dir.mkdir(parents=True, exist_ok=True)
    trans_dir.mkdir(parents=True, exist_ok=True)
    mp4 = pkg_dir / "reel.mp4"
    mp4.write_bytes(b"v" * size_bytes)
    work = renders_dir / f"{candidate_id}-work.mp4"
    work.write_bytes(b"w" * 500)
    trans = trans_dir / f"{candidate_id}-tx.mp4"
    trans.write_bytes(b"t" * 500)
    if mtime is not None:
        os.utime(mp4, (mtime, mtime))
    manifest = {
        "session_id": session_id,
        "candidate_id": candidate_id,
        "revision_id": revision_id,
        "text": f"Unique Reel {candidate_id}",
    }
    manifest_path = pkg_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    return mp4, manifest_path


def test_config_sets_5000mb_caps(tmp_path: Path) -> None:
    cfg_dir = tmp_path / "config"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path("config/backgrounds.yaml"), cfg_dir / "backgrounds.yaml")
    settings = load_background_settings(tmp_path)
    assert settings.library_max_mb == 5000
    assert settings.approved_reels_max_mb == 5000
    assert settings.auto_cleanup_consumed_raw is True


def test_delete_reel_media_removes_videos_and_marks_manifest(tmp_path: Path) -> None:
    mp4, manifest_path = _make_package(
        tmp_path, session_id="s1", candidate_id="cand-a", revision_id="cand-a:r1"
    )
    res = delete_reel_media(
        tmp_path,
        candidate_id="cand-a",
        revision_id="cand-a:r1",
        session_id="s1",
        reason="rejected_by_owner",
    )
    assert res["files_removed"] == 3
    assert res["bytes_freed"] == 3000
    assert not mp4.exists()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["media_deleted"] is True
    assert data["media_deleted_reason"] == "rejected_by_owner"


def test_cleanup_unselected_renders_only_deletes_unselected(tmp_path: Path) -> None:
    mp4_keep, _ = _make_package(
        tmp_path, session_id="s2", candidate_id="keep-1", revision_id="keep-1:r1"
    )
    mp4_drop, _ = _make_package(
        tmp_path, session_id="s2", candidate_id="drop-2", revision_id="drop-2:r1"
    )
    res = cleanup_unselected_renders(tmp_path, session_id="s2", selected_candidate_ids={"keep-1"})
    assert res["files_removed"] == 2
    assert (mp4_keep.parents[3] / "renders" / "keep-1-work.mp4").exists()
    assert not (mp4_drop.parents[3] / "renders" / "drop-2-work.mp4").exists()


def test_enforce_approved_storage_cap_evicts_oldest_approved_only(tmp_path: Path) -> None:
    now = time.time()
    mb = 1024 * 1024
    # Three 45 MB approved Reels + one 45 MB pending Reel -> cap at 100 MB (min allowed).
    old_mp4, old_man = _make_package(
        tmp_path,
        session_id="s3",
        candidate_id="old-app",
        revision_id="old-app:r1",
        size_bytes=45 * mb,
        mtime=now - 300,
    )
    mid_mp4, _ = _make_package(
        tmp_path,
        session_id="s3",
        candidate_id="mid-app",
        revision_id="mid-app:r1",
        size_bytes=45 * mb,
        mtime=now - 200,
    )
    new_mp4, _ = _make_package(
        tmp_path,
        session_id="s3",
        candidate_id="new-app",
        revision_id="new-app:r1",
        size_bytes=45 * mb,
        mtime=now - 100,
    )
    pending_mp4, _ = _make_package(
        tmp_path,
        session_id="s3",
        candidate_id="pending-1",
        revision_id="pending-1:r1",
        size_bytes=45 * mb,
        mtime=now - 400,  # oldest, but UNREVIEWED so must NEVER be evicted!
    )
    reviews = {
        "old-app": {"revision_id": "old-app:r1", "decision": "approved"},
        "mid-app": {"revision_id": "mid-app:r1", "decision": "approved"},
        "new-app": {"revision_id": "new-app:r1", "decision": "approved"},
    }
    res = enforce_approved_storage_cap(tmp_path, max_mb=100, reviews_by_candidate=reviews)
    assert res["evicted_reels"] == ["old-app:r1", "mid-app:r1"]
    assert not old_mp4.exists()
    assert not mid_mp4.exists()
    assert new_mp4.exists()
    assert pending_mp4.exists()
    assert json.loads(old_man.read_text(encoding="utf-8"))["media_deleted_reason"] == (
        "storage_cap_rotated"
    )


def test_cleanup_consumed_raw_background_respects_bounds(tmp_path: Path) -> None:
    raw = tmp_path / "assets" / "backgrounds" / "pixabay" / "videos" / "p1.mp4"
    raw.parent.mkdir(parents=True, exist_ok=True)
    raw.write_bytes(b"z" * 4096)
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"o" * 1024)
    assert cleanup_consumed_raw_background(tmp_path, asset_id="p1", file_path=str(outside)) == 0
    assert outside.exists()
    assert cleanup_consumed_raw_background(tmp_path, asset_id="p1", file_path=str(raw)) == 4096
    assert not raw.exists()


def test_pending_unreviewed_reels_and_strict_gate(tmp_path: Path) -> None:
    pkgs = [
        {"candidate_id": "c1", "revision_id": "c1:r1", "review": None},
        {
            "candidate_id": "c2",
            "revision_id": "c2:r1",
            "review": {"revision_id": "c2:r1", "decision": "approved"},
        },
        {
            "candidate_id": "c3",
            "revision_id": "c3:r1",
            "review": {"revision_id": "c3:OLD", "decision": "approved"},
        },
        # Regenerated candidate: old revision unreviewed, latest revision approved -> NOT pending!
        {
            "candidate_id": "c4",
            "revision_id": "c4:r1",
            "review": {"revision_id": "c4:r2", "decision": "approved"},
        },
        {
            "candidate_id": "c4",
            "revision_id": "c4:r2",
            "review": {"revision_id": "c4:r2", "decision": "approved"},
        },
        # Regenerated candidate: old approved, latest unreviewed -> STILL pending!
        {
            "candidate_id": "c5",
            "revision_id": "c5:r1",
            "review": {"revision_id": "c5:r1", "decision": "approved"},
        },
        {
            "candidate_id": "c5",
            "revision_id": "c5:r2",
            "review": {"revision_id": "c5:r1", "decision": "approved"},
        },
    ]
    pending = pending_unreviewed_reels(pkgs)
    assert [p["candidate_id"] for p in pending] == ["c1", "c3", "c5"]

    # Backend strict gate refuses start_run while latest session has unreviewed Reels.
    from reelstudio.pipeline.store import PipelineStore
    from reelstudio.webapp import WebApplication

    cfg = tmp_path / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path("config/pipeline.yaml"), cfg / "pipeline.yaml")
    shutil.copy2(Path("config/backgrounds.yaml"), cfg / "backgrounds.yaml")
    app = WebApplication(tmp_path)
    store = PipelineStore(tmp_path)
    store.create("s-gate", "evaluation", {})
    mp4, _ = _make_package(tmp_path, session_id="s-gate", candidate_id="g1", revision_id="g1:r1")
    store.record(
        "s-gate",
        "package",
        "package",
        "complete",
        {"packages": [str(mp4.parent)]},
    )
    store.finish("s-gate", "completed", {"selected": 1})
    with pytest.raises(RuntimeError, match="approve or reject"):
        app.start_run("req_gate_test_1", {"quantity": 2, "offline_evaluation": True})

    # Rejecting immediately removes the MP4 from disk and unlocks generation!
    rev = app.review("g1", "g1:r1", "rejected", "unsuitable_background")
    assert rev["decision"] == "rejected"
    assert not mp4.exists()
    state = app.state()
    assert state["pending_review_count"] == 0
    # Once rejected, cannot flip to approved!
    with pytest.raises(RuntimeError, match="already rejected"):
        app.review("g1", "g1:r1", "approved")


def test_downloaded_revisions_persist_in_backend_for_cross_browser_sync(tmp_path: Path) -> None:
    from reelstudio.webapp import WebApplication

    cfg = tmp_path / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path("config/pipeline.yaml"), cfg / "pipeline.yaml")
    shutil.copy2(Path("config/backgrounds.yaml"), cfg / "backgrounds.yaml")
    app = WebApplication(tmp_path)
    res = app.mark_downloaded(
        {
            "candidate_id": "cand_1",
            "revision_id": "cand_1:r-abc123",
            "keys": ["cand_2:cand_2:r-def456", "cand_1:cand_1:r-abc123"],
        }
    )
    assert res["downloaded_revisions"] == [
        "cand_1:cand_1:r-abc123",
        "cand_2:cand_2:r-def456",
    ]
    state = app.state()
    assert state["downloaded_revisions"] == res["downloaded_revisions"]
