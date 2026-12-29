"""Validate provenance and exact associations across ReelStudio render artifacts."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from reelstudio.quality.models import QualityEvidence


class EvidenceAssociationError(ValueError):
    """Raised when a brief, composition, manifest or encoded output do not agree."""


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvidenceAssociationError(f"Evidence file could not be read: {path.name}.") from exc
    if not isinstance(data, dict):
        raise EvidenceAssociationError(f"Evidence file is not an object: {path.name}.")
    return data


def _same_path(left: str | Path, right: str | Path) -> bool:
    return str(Path(left).resolve()).casefold() == str(Path(right).resolve()).casefold()


def build_evidence(
    brief_path: Path,
    composition_path: Path,
    render_manifest_path: Path,
    encoded_path: Path,
    *,
    output_manifest: Path | None = None,
    transformed_source_path: Path | None = None,
) -> QualityEvidence:
    """Check artifact identity and record hashes before assessment or later reuse."""
    brief = _load(brief_path)
    composition = _load(composition_path)
    renderer = _load(render_manifest_path)
    encoded_path = encoded_path.resolve()
    if not encoded_path.is_file() or encoded_path.stat().st_size == 0:
        raise EvidenceAssociationError("The associated encoded Reel is missing or empty.")

    content = brief.get("content", {})
    background = brief.get("background", {})
    candidate_id = str(content.get("candidate_id", ""))
    brief_id = str(brief.get("brief_id", ""))
    if not candidate_id or not brief_id:
        raise EvidenceAssociationError("Brief lacks stable candidate or brief identity.")
    if not _same_path(composition.get("render", {}).get("video", ""), encoded_path):
        raise EvidenceAssociationError("Composition report points to a different encoded Reel.")
    spec = composition.get("typography_spec", {})
    blocks = spec.get("blocks", [])
    if len(blocks) != 1:
        raise EvidenceAssociationError("Expected one resolved text block for this evidence bundle.")
    measured_text = str(blocks[0].get("text", ""))
    if not measured_text and blocks[0].get("spans"):
        measured_text = "".join(str(span.get("text", "")) for span in blocks[0]["spans"])
    text = str(content.get("display_text", ""))
    # Compare after collapsing layout line-wrap whitespace while requiring exact text & punctuation.
    if " ".join(measured_text.split()) != " ".join(text.split()):
        raise EvidenceAssociationError(
            "Composition text does not exactly match its candidate brief."
        )

    brief_source = str(background.get("source_path", ""))
    composition_source = str(composition.get("background", {}).get("path", ""))
    renderer_source = str(renderer.get("source_path", ""))
    if not brief_source or not composition_source or not renderer_source:
        raise EvidenceAssociationError("Source provenance is incomplete in linked render records.")
    expected_render_source = (
        str(transformed_source_path) if transformed_source_path is not None else brief_source
    )
    if not (
        _same_path(expected_render_source, composition_source)
        and _same_path(expected_render_source, renderer_source)
    ):
        raise EvidenceAssociationError(
            "Brief, composition and renderer name different backgrounds."
        )

    bytes_now = encoded_path.stat().st_size
    expected_bytes = renderer.get("validation", {}).get("file_size_bytes")
    composition_bytes = composition.get("render", {}).get("validation", {}).get("file_size_bytes")
    if expected_bytes != bytes_now or composition_bytes != bytes_now:
        raise EvidenceAssociationError(
            "Encoded Reel size no longer matches its render measurements."
        )

    selected = composition.get("selected", {})
    typography = spec.get("blocks", [{}])[0]
    bounds = selected.get("normalized_bounds")
    safe = spec.get("safe_area", {})
    safe_area = {
        "bounds_normalized": bounds,
        "insets": safe,
        "inside": _inside(bounds, safe) if bounds else None,
        "scope": "measured at composition time; normalized canvas coordinates",
    }
    selected_readability = selected.get("readability", {})
    region = selected.get("region_measurements", {})
    temporal = composition.get("temporal_sampling", {})
    analysis = composition.get("analysis", {})
    mode = str(background.get("mode", "unknown"))
    duration = float(brief.get("playback", {}).get("duration_seconds", 0) or 0)
    fps = int(composition.get("render", {}).get("frame_rate", 30) or 30)
    output_hash = _file_hash(encoded_path)
    composition_hash = _file_hash(composition_path)
    renderer_hash = _file_hash(render_manifest_path)
    background_path = Path(brief_source)
    background_hash = _file_hash(background_path) if background_path.is_file() else None
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    measurement_time = datetime.fromtimestamp(composition_path.stat().st_mtime, UTC).isoformat(
        timespec="seconds"
    )
    payload_id = "|".join(
        (candidate_id, brief_id, text_hash, output_hash, composition_hash, renderer_hash)
    )
    evidence_id = hashlib.sha256(payload_id.encode("utf-8")).hexdigest()

    evidence = QualityEvidence(
        evidence_id=evidence_id,
        schema_version=1,
        candidate_id=candidate_id,
        brief_id=brief_id,
        rendered_asset_id=f"sha256:{output_hash}",
        text_sha256=text_hash,
        brief_sha256=_file_hash(brief_path),
        encoded_sha256=output_hash,
        composition_sha256=composition_hash,
        render_manifest_sha256=renderer_hash,
        background_asset_id=str(background.get("asset_id", "")) or None,
        background_sha256=background_hash,
        measurement_timestamp=measurement_time,
        captured_at=datetime.now(UTC).isoformat(timespec="seconds"),
        typography={
            "font_family": selected.get("font_family"),
            "requested_font_size": selected.get("requested_font_size"),
            "actual_font_size": selected.get("actual_font_size"),
            "weight": typography.get("weight"),
            "alignment": selected.get("alignment"),
            "anchor": selected.get("anchor"),
            "fit_mode": selected.get("fit_mode"),
            "line_height": typography.get("line_height"),
            "line_count": None,
            "measured_bounds_px": selected.get("text_bounds"),
            "bounds_normalized": bounds,
            "overflow": selected.get("overflow"),
            "glyph_coverage": selected.get("coverage"),
            "measurement_source": selected.get("measurement_source", "linked composition report"),
            "intended_layout_sha256": hashlib.sha256(
                json.dumps(spec, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest(),
        },
        contrast={
            "post_treatment_p10_ratio": selected_readability.get("contrast_ratio_10th_percentile"),
            "threshold": selected_readability.get("threshold"),
            "pre_treatment_region_min_ratio": region.get("contrast_ratio_10th_percentile"),
            "frame_count": analysis.get("frame_count"),
            "output_sample_timestamps_seconds": temporal.get("output_seconds", []),
            "measurement_source": "composition engine processed-frame/text-region measurement",
        },
        safe_area=safe_area,
        background={
            "mode": mode,
            "provider": background.get("provider"),
            "asset_id": background.get("asset_id"),
            "source_dimensions": background.get("dimensions"),
            "production_eligible": background.get("production_eligible"),
            "evaluation_only": background.get("evaluation_only"),
            "frame_analysis": analysis.get("frames", []),
            "analysis_method": analysis.get("method"),
            "source_quality": renderer.get("source_quality", {}),
        },
        motion={
            "mode": mode,
            "duration_seconds": duration,
            "sample_timestamps_seconds": temporal.get("output_seconds", []),
            "frame_analysis": analysis.get("frames", []),
            "measurement_limit": (
                "Composition-time summaries; encoded motion is measured separately."
            ),
        },
        render_configuration={
            "output_path": str(encoded_path),
            "width": composition.get("canvas", {}).get("width"),
            "height": composition.get("canvas", {}).get("height"),
            "duration_seconds": duration,
            "frame_rate": fps,
            "audio_policy": renderer.get("audio_policy", "silent render"),
            "validation_bytes": expected_bytes,
        },
        provenance={
            "asset_id": background.get("asset_id"),
            "asset_sha256": background.get("asset_sha256"),
            "provider": background.get("provider"),
            "source_page": background.get("source_page"),
            "creator": background.get("creator"),
            "license_name": background.get("license_name"),
            "license_url": background.get("license_url"),
            "production_eligible": background.get("production_eligible"),
            "evaluation_only": background.get("evaluation_only"),
            "review_status": background.get("review_status"),
            "authorization_status": background.get("authorization_status"),
            "usage_restrictions": background.get("usage_restrictions", []),
        },
        source_paths={
            "brief": str(brief_path.resolve()),
            "composition": str(composition_path.resolve()),
            "render_manifest": str(render_manifest_path.resolve()),
            "encoded": str(encoded_path),
            "background": str(background_path.resolve())
            if background_path.is_file()
            else brief_source,
        },
    )
    if output_manifest is not None:
        output_manifest.parent.mkdir(parents=True, exist_ok=True)
        output_manifest.write_text(
            json.dumps(evidence.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8"
        )
    return evidence


def verify_evidence_manifest(path: Path) -> QualityEvidence:
    """Reject an evidence record if any associated local artifact has changed."""
    raw = _load(path)
    try:
        evidence = QualityEvidence(**raw)
    except (TypeError, ValueError) as exc:
        raise EvidenceAssociationError("Stored quality evidence schema is invalid.") from exc
    if evidence.schema_version != 1:
        raise EvidenceAssociationError("Unsupported quality evidence schema version.")
    paths = evidence.source_paths
    current_hashes = {
        "brief_sha256": _file_hash(Path(paths["brief"])),
        "encoded_sha256": _file_hash(Path(paths["encoded"])),
        "composition_sha256": _file_hash(Path(paths["composition"])),
        "render_manifest_sha256": _file_hash(Path(paths["render_manifest"])),
        "text_sha256": hashlib.sha256(
            str(_load(Path(paths["brief"])).get("content", {}).get("display_text", "")).encode(
                "utf-8"
            )
        ).hexdigest(),
    }
    if any(getattr(evidence, key) != value for key, value in current_hashes.items()):
        raise EvidenceAssociationError("A linked artifact changed after evidence was captured.")
    if paths.get("background") and evidence.background_sha256:
        if _file_hash(Path(paths["background"])) != evidence.background_sha256:
            raise EvidenceAssociationError(
                "The linked background changed after evidence was captured."
            )
    return evidence


def _inside(bounds: Any, safe: dict[str, Any]) -> bool:
    if not isinstance(bounds, list) or len(bounds) != 4:
        return False
    try:
        left, top, right, bottom = (float(item) for item in bounds)
        return (
            left >= float(safe.get("left", 0.08))
            and top >= float(safe.get("top", 0.08))
            and right <= 1 - float(safe.get("right", 0.08))
            and bottom <= 1 - float(safe.get("bottom", 0.14))
        )
    except (TypeError, ValueError):
        return False
