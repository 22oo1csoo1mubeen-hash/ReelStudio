import sqlite3
from pathlib import Path

import pytest

from reelstudio.references.database import connect_database
from reelstudio.references.discovery import discover_media, sha256_file


def test_recursive_unicode_media_discovery_and_unsupported_files(tmp_path: Path) -> None:
    image = tmp_path / "references" / "images" / "नमूना folder" / "कहानी.PNG"
    video = tmp_path / "references" / "videos" / "nested" / "clip.Mp4"
    unsupported = tmp_path / "references" / "images" / "notes.txt"
    image.parent.mkdir(parents=True)
    video.parent.mkdir(parents=True)
    image.write_bytes(b"synthetic-image")
    video.write_bytes(b"synthetic-video")
    unsupported.write_text("not media", encoding="utf-8")
    (image.parent / ".gitkeep").touch()

    result = discover_media(tmp_path)

    assert [(item.relative_path, item.media_type) for item in result.media] == [
        ("references/images/नमूना folder/कहानी.PNG", "image"),
        ("references/videos/nested/clip.Mp4", "video"),
    ]
    assert result.unsupported == ("references/images/notes.txt",)


def test_sha256_is_content_stable_across_paths(tmp_path: Path) -> None:
    first = tmp_path / "one.bin"
    second = tmp_path / "two.bin"
    first.write_bytes(b"same synthetic bytes")
    second.write_bytes(b"same synthetic bytes")

    assert sha256_file(first) == sha256_file(second)


def test_database_schema_is_versioned_and_local(tmp_path: Path) -> None:
    connection = connect_database(tmp_path)
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row["name"]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        connection.close()

    assert version == 6
    assert {
        "reference_assets",
        "reference_locations",
        "reference_analyses",
        "reference_annotations",
        "reference_frames",
        "semantic_analyses",
        "semantic_provider_usage",
    } <= tables
    assert (tmp_path / "data" / "references.sqlite3").is_file()


@pytest.mark.parametrize("old_version", [1, 2, 3])
def test_database_schema_migrates_existing_frame_cache(tmp_path: Path, old_version: int) -> None:
    database_path = tmp_path / "data" / "references.sqlite3"
    database_path.parent.mkdir(parents=True)
    connection = sqlite3.connect(database_path)
    frame_hash_column = "frame_sha256 TEXT," if old_version >= 2 else ""
    visual_columns = (
        """
        visual_status TEXT NOT NULL DEFAULT 'pending',
        motion_status TEXT NOT NULL DEFAULT 'pending',
        provenance_json TEXT NOT NULL DEFAULT '{}',
        """
        if old_version >= 3
        else ""
    )
    connection.executescript(
        f"""
        CREATE TABLE reference_frames (
            reference_id TEXT NOT NULL,
            source_sha256 TEXT NOT NULL,
            timestamp_ms INTEGER NOT NULL,
            relative_path TEXT NOT NULL,
            {frame_hash_column}
            width INTEGER,
            height INTEGER,
            created_at TEXT NOT NULL,
            PRIMARY KEY (reference_id, source_sha256, timestamp_ms)
        );
        CREATE TABLE reference_analyses (
            reference_id TEXT PRIMARY KEY,
            schema_version TEXT NOT NULL,
            analyzer_version TEXT NOT NULL,
            technical_status TEXT NOT NULL,
            {visual_columns}
            semantic_status TEXT NOT NULL DEFAULT 'pending',
            technical_json TEXT NOT NULL,
            visual_json TEXT NOT NULL DEFAULT '{{}}',
            motion_json TEXT NOT NULL DEFAULT '{{}}',
            typography_json TEXT NOT NULL DEFAULT '{{}}',
            content_json TEXT NOT NULL DEFAULT '{{}}',
            warnings_json TEXT NOT NULL DEFAULT '[]',
            updated_at TEXT NOT NULL
        );
        PRAGMA user_version = {old_version};
        """
    )
    connection.close()

    migrated = connect_database(tmp_path)
    try:
        version = migrated.execute("PRAGMA user_version").fetchone()[0]
        frame_columns = {
            row["name"] for row in migrated.execute("PRAGMA table_info(reference_frames)")
        }
        analysis_columns = {
            row["name"] for row in migrated.execute("PRAGMA table_info(reference_analyses)")
        }
        table_names = {
            row["name"]
            for row in migrated.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    finally:
        migrated.close()

    assert version == 6
    assert "frame_sha256" in frame_columns
    assert {"visual_status", "motion_status", "provenance_json"} <= analysis_columns
    assert "reference_annotations" in table_names
    assert {"semantic_analyses", "semantic_provider_usage"} <= table_names
