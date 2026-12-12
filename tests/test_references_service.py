import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from reelstudio.references.service import get_reference, list_references, scan_references

pytestmark = pytest.mark.skipif(
    shutil.which("ffprobe") is None,
    reason="FFprobe is required for reference validation",
)


def test_scan_registers_metadata_and_exact_duplicates(
    tmp_path: Path, synthetic_png: Callable[..., None]
) -> None:
    original = tmp_path / "references" / "images" / "अंतरिक्ष" / "original.png"
    duplicate = tmp_path / "references" / "videos" / "copy with spaces.png"
    synthetic_png(original)
    duplicate.parent.mkdir(parents=True, exist_ok=True)
    duplicate.write_bytes(original.read_bytes())

    summary = scan_references(tmp_path)

    assert summary.discovered_count == 2
    assert summary.unique_count == 1
    assert summary.duplicate_count == 1
    assert summary.new_count == 1
    assert summary.failed_count == 0
    references = list_references(tmp_path)
    assert len(references) == 1
    assert references[0]["copies"] == 2
    reference_id = references[0]["reference_id"]
    record = get_reference(tmp_path, reference_id)
    assert record is not None
    assert record["analysis"]["technical"]["width"] == 3
    assert record["analysis"]["technical"]["height"] == 2
    assert record["analysis"]["semantic_status"] == "pending"


def test_scan_skips_unchanged_media_and_detects_modified_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, synthetic_png: Callable[..., None]
) -> None:
    image = tmp_path / "references" / "images" / "scene.png"
    synthetic_png(image)
    first = scan_references(tmp_path)
    original_id = list_references(tmp_path)[0]["reference_id"]
    assert first.new_count == 1

    def unexpected_probe(_path: Path):
        raise AssertionError("unchanged media should reuse technical metadata")

    monkeypatch.setattr("reelstudio.references.service.probe_media", unexpected_probe)
    second = scan_references(tmp_path)
    assert second.unchanged_count == 1
    assert second.new_count == 0

    monkeypatch.undo()
    synthetic_png(image, width=4)
    third = scan_references(tmp_path)
    current = list_references(tmp_path)
    assert third.modified_count == 1
    assert third.new_count == 1
    assert len(current) == 1
    assert current[0]["reference_id"] != original_id
    old_record = get_reference(tmp_path, original_id)
    assert old_record is not None
    assert old_record["locations"][0]["present"] == 0


def test_corrupt_media_is_reported_without_aborting_other_items(
    tmp_path: Path, synthetic_png: Callable[..., None]
) -> None:
    good = tmp_path / "references" / "images" / "good.png"
    bad = tmp_path / "references" / "images" / "broken.jpg"
    synthetic_png(good)
    bad.parent.mkdir(parents=True, exist_ok=True)
    bad.write_bytes(b"not an image")

    summary = scan_references(tmp_path)

    assert summary.discovered_count == 2
    assert summary.failed_count == 1
    assert summary.new_count == 2
    assert len(summary.issues) == 1
    listed = list_references(tmp_path)
    assert {row["inventory_status"] for row in listed} == {"ready", "failed"}


def test_missing_references_remain_in_inventory(
    tmp_path: Path, synthetic_png: Callable[..., None]
) -> None:
    image = tmp_path / "references" / "images" / "gone.png"
    synthetic_png(image)
    scan_references(tmp_path)
    reference_id = list_references(tmp_path)[0]["reference_id"]

    image.unlink()
    scan_references(tmp_path)

    assert list_references(tmp_path) == []
    missing = list_references(tmp_path, include_missing=True)
    assert len(missing) == 1
    record = get_reference(tmp_path, reference_id)
    assert record is not None
    assert record["locations"][0]["present"] == 0
