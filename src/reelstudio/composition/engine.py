"""Explainable adaptive composition with optional existing-renderer integration."""

from __future__ import annotations

import json
import math
import tempfile
import time
import tracemalloc
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from reelstudio.composition.analysis import (
    analyze_background_frames,
    contrast_for_color,
    inside_safe_area,
    intersects,
    region_metrics,
)
from reelstudio.composition.spec import CompositionSpec
from reelstudio.knowledge.base import query_knowledge
from reelstudio.rendering.engine import PhotoReelRenderer
from reelstudio.rendering.images import prepare_background_frame, prepare_photo
from reelstudio.rendering.knowledge import background_guidance
from reelstudio.rendering.spec import ReelRenderSpec
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.video import (
    MovingBackgroundRenderer,
    extract_analysis_frames,
    inspect_video,
)
from reelstudio.rendering.video_spec import VideoRenderSpec
from reelstudio.typography.renderer import TypographyRenderer, TypographyRenderError
from reelstudio.typography.spec import TextBlock, TypographySpec, script_for

_POSITIONS = (
    ("top-left", "top-left", 0.10, 0.12),
    ("top-center", "top-center", 0.5, 0.12),
    ("top-right", "top-right", 0.90, 0.12),
    ("center-left", "center-left", 0.10, 0.49),
    ("center", "center", 0.5, 0.49),
    ("center-right", "center-right", 0.90, 0.49),
    ("bottom-left", "bottom-left", 0.10, 0.78),
    ("bottom-center", "bottom-center", 0.5, 0.81),
    ("bottom-right", "bottom-right", 0.90, 0.78),
)


class CompositionError(RuntimeError):
    """Raised when composition analysis or rendering cannot safely continue."""


@dataclass
class _Plan:
    report: dict[str, Any]
    typography: TypographySpec
    treatment: dict[str, Any]
    frames: list[Image.Image]


class CompositionEngine:
    """Plan and render a suitable typography arrangement over a supplied background."""

    def __init__(self, project_root: Path, tools: MediaTools | None = None) -> None:
        self.project_root = project_root.resolve()
        self.tools = tools or resolve_media_tools()
        self._typography: TypographyRenderer | None = None

    def __enter__(self) -> CompositionEngine:
        self._typography = TypographyRenderer(self.project_root)
        self._typography.__enter__()
        return self

    def __exit__(self, *_: object) -> None:
        if self._typography is not None:
            self._typography.close()
            self._typography = None

    def plan(self, spec: CompositionSpec) -> dict[str, Any]:
        """Return a measured, explainable layout plan without encoding a Reel."""
        return self._plan(spec).report

    def render(self, spec: CompositionSpec) -> dict[str, Any]:
        """Compose and validate an MP4 using the existing Phase 5 or 6 renderer."""
        started = time.perf_counter()
        plan = self._plan(spec)
        overlay_path = spec.output.with_name(f"{spec.output.stem}-composition-overlay.png")
        report_path = spec.output.with_suffix(".composition.json")
        if not spec.overwrite and any(
            path.exists() for path in (spec.output, overlay_path, report_path)
        ):
            raise CompositionError(
                "Composition output already exists; set overwrite=true to replace it."
            )
        if self._typography is None:
            raise CompositionError(
                "Use CompositionEngine as a context manager to reuse local Edge."
            )
        overlay_started = time.perf_counter()
        overlay_result = self._typography.render(plan.typography, overlay_path)
        plan.report["measurements"]["selected_overlay_render_seconds"] = round(
            time.perf_counter() - overlay_started, 3
        )
        plan.report["measurements"]["selected_overlay_browser_seconds"] = overlay_result[
            "render_seconds"
        ]
        if not overlay_result["valid"]:
            raise CompositionError("Selected typography did not pass Phase 4 layout validation.")
        if plan.treatment.get("scrim"):
            _apply_readability_scrim(
                overlay_path,
                plan.report["selected"]["text_bounds"],
                plan.treatment,
                spec.width,
                spec.height,
            )
        renderer_started = time.perf_counter()
        if spec.background_type == "photo":
            renderer_spec = ReelRenderSpec(
                source=spec.source,
                output=spec.output,
                overlay=overlay_path,
                width=spec.width,
                height=spec.height,
                duration_seconds=spec.duration_seconds,
                cover_time_seconds=spec.cover_time_seconds or 0.0,
                frame_rate=spec.frame_rate,
                source_use="user_asset",
                source_provenance=spec.source_provenance,
                crop=spec.crop,
                grade=spec.grade,
                effects=spec.effects,
                motion=spec.motion,
                overwrite=spec.overwrite,
            )
            render_result = PhotoReelRenderer(self.tools).render(renderer_spec)
        else:
            renderer_spec = VideoRenderSpec(
                source=spec.source,
                output=spec.output,
                overlay=overlay_path,
                stream_index=spec.stream_index,
                trim_start_seconds=spec.trim_start_seconds,
                trim_end_seconds=spec.trim_end_seconds,
                duration_seconds=spec.duration_seconds,
                width=spec.width,
                height=spec.height,
                frame_rate=spec.frame_rate,
                crop=spec.crop,
                playback_speed=spec.playback_speed,
                short_source_policy=("loop" if spec.video_loop_mode == "repeat" else "reject"),
                loop_mode=spec.video_loop_mode,
                grade=spec.grade,
                effects=spec.effects,
                cover_time_seconds=(
                    spec.cover_time_seconds
                    if spec.cover_time_seconds is not None
                    else spec.duration_seconds / 2
                ),
                overwrite=spec.overwrite,
            )
            render_result = MovingBackgroundRenderer(self.tools).render(renderer_spec)
        plan.report["measurements"]["background_encode_and_validation_seconds"] = round(
            time.perf_counter() - renderer_started, 3
        )
        plan.report["render"] = render_result
        plan.report["overlay"] = str(overlay_path)
        plan.report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
        plan.report["financial_expenditure"] = 0
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(
            json.dumps(plan.report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {"report": str(report_path), **render_result, "composition": plan.report}

    def _plan(self, spec: CompositionSpec) -> _Plan:
        tracing_was_active = tracemalloc.is_tracing()
        if not tracing_was_active:
            tracemalloc.start()
        try:
            return self._plan_measured(spec)
        finally:
            if not tracing_was_active and tracemalloc.is_tracing():
                tracemalloc.stop()

    def _plan_measured(self, spec: CompositionSpec) -> _Plan:
        if self._typography is None:
            raise CompositionError(
                "Use CompositionEngine as a context manager to reuse local Edge."
            )
        if not spec.source.is_file():
            raise CompositionError(f"Composition background does not exist: {spec.source}")
        if spec.source.resolve() == spec.output.resolve():
            raise CompositionError("Composition output cannot overwrite its source background.")
        if spec.output.suffix.lower() != ".mp4":
            raise CompositionError("Composition output must use the .mp4 extension.")
        start = time.perf_counter()
        background_started = time.perf_counter()
        frames, transform, sample_times = self._background_frames(spec)
        background_seconds = time.perf_counter() - background_started
        analysis_started = time.perf_counter()
        frame_analyses, analysis = analyze_background_frames(frames, spec.width, spec.height)
        analysis_seconds = time.perf_counter() - analysis_started
        knowledge_started = time.perf_counter()
        guidance = self._knowledge(spec)
        knowledge_seconds = time.perf_counter() - knowledge_started
        candidate_started = time.perf_counter()
        candidates, diagnostics, typography_measurement_seconds = self._evaluate_candidates(
            spec, frame_analyses, guidance, transform, frames[len(frames) // 2]
        )
        candidate_seconds = time.perf_counter() - candidate_started
        feasible = [item for item in candidates if not item["record"]["rejected_reasons"]]
        if not feasible:
            rejected_summary = [
                {
                    "candidate": item["record"].get("candidate_id"),
                    "position": item["record"].get("position"),
                    "reasons": item["record"].get("rejected_reasons"),
                }
                for item in candidates[:6]
            ]
            raise CompositionError(
                "No layout satisfied text-fit, safe-area and protected-region constraints. "
                "Adjust the text, safe area or caller regions and re-plan. "
                + json.dumps(rejected_summary, ensure_ascii=False)
            )
        selected = max(
            feasible, key=lambda item: (item["record"]["score"], -item["record"]["candidate_id"])
        )
        selected_spec = selected["spec"]
        treatment = selected["treatment"]
        selected_record = selected["record"]
        diagnostics.extend(selected_record.get("warnings", []))
        current, peak = tracemalloc.get_traced_memory()
        report: dict[str, Any] = {
            "composition_version": 1,
            "background": {"type": spec.background_type, "path": str(spec.source), **transform},
            "canvas": {
                "width": spec.width,
                "height": spec.height,
                "coordinates": "normalized final output canvas",
            },
            "analysis": analysis,
            "temporal_sampling": {
                "output_seconds": sample_times["output_seconds"],
                "source_seconds": sample_times["source_seconds"],
            },
            "knowledge": guidance,
            "candidate_count": len(candidates),
            "feasible_candidate_count": len(feasible),
            "selected": selected_record,
            "typography_spec": selected_spec.to_dict(),
            "readability_treatment": treatment,
            "candidates": [item["record"] for item in candidates],
            "warnings": diagnostics,
            "measurements": {
                "background_sampling_and_transform_seconds": round(background_seconds, 3),
                "downscaled_image_analysis_seconds": round(analysis_seconds, 3),
                "knowledge_lookup_seconds": round(knowledge_seconds, 3),
                "candidate_generation_measurement_and_scoring_seconds": round(candidate_seconds, 3),
                "typography_measurement_batch_seconds": round(typography_measurement_seconds, 4),
                "typography_measurement_total_seconds": round(typography_measurement_seconds, 4),
                "plan_total_seconds": round(time.perf_counter() - start, 3),
                "python_tracemalloc_current_bytes_after_planning": current,
                "python_tracemalloc_peak_bytes": peak,
                "temporary_candidate_overlay_bytes": sum(
                    item["record"].get("temporary_overlay_bytes", 0) for item in candidates
                ),
                "external_edge_and_ffmpeg_process_memory_included": False,
            },
            "input_instructions": {
                "explicit_values_preserved": _explicit_fields(spec),
                "automatic_values": _automatic_fields(spec),
            },
            "limitations": [
                "Image-complexity heuristics do not recognize faces or objects.",
                "Caller-protected regions are hard constraints; heuristic interest only affects "
                "candidate scores.",
                "Fixed layouts do not track moving subjects; sampling checks selected frames only.",
            ],
        }
        if spec.diagnostics_dir:
            self._write_diagnostics(
                spec, frames, frame_analyses, candidates, selected_record, report
            )
        return _Plan(report, selected_spec, treatment, frames)

    def _background_frames(
        self, spec: CompositionSpec
    ) -> tuple[list[Image.Image], dict[str, Any], dict[str, list[float]]]:
        output_times = _sample_output_times(spec.duration_seconds, spec.temporal_samples)
        if spec.background_type == "photo":
            base = ReelRenderSpec(
                source=spec.source,
                output=spec.output,
                width=spec.width,
                height=spec.height,
                duration_seconds=spec.duration_seconds,
                frame_rate=spec.frame_rate,
                crop=spec.crop,
                grade=spec.grade,
                effects=spec.effects,
                motion=spec.motion,
            )
            prepared = prepare_photo(base)
            if spec.motion.mode == "static" or len(output_times) == 1:
                backgrounds = [prepared.image]
                times = [0.0]
            else:
                backgrounds = [
                    prepare_background_frame(
                        prepared,
                        spec.motion,
                        round(t * spec.frame_rate),
                        spec.frame_rate * spec.duration_seconds,
                    )
                    for t in output_times
                ]
                times = output_times
            return (
                backgrounds,
                {
                    "crop_rectangle_source_pixels": list(prepared.crop_rectangle),
                    "crop_resolution_source_pixels": list(prepared.crop_resolution),
                    "grade_and_effects_applied_before_analysis": True,
                    "motion_mode": spec.motion.mode,
                    "source_warnings": list(prepared.metadata.warnings),
                },
                {"output_seconds": times, "source_seconds": times},
            )
        render_spec = VideoRenderSpec(
            source=spec.source,
            output=spec.output,
            stream_index=spec.stream_index,
            trim_start_seconds=spec.trim_start_seconds,
            trim_end_seconds=spec.trim_end_seconds,
            duration_seconds=spec.duration_seconds,
            width=spec.width,
            height=spec.height,
            frame_rate=spec.frame_rate,
            crop=spec.crop,
            playback_speed=spec.playback_speed,
            short_source_policy="reject",
            loop_mode=spec.video_loop_mode,
            grade=spec.grade,
            effects=spec.effects,
        )
        backgrounds, source_times = extract_analysis_frames(render_spec, output_times, self.tools)
        metadata = inspect_video(spec.source, self.tools)
        return (
            backgrounds,
            {
                "video_stream_count": metadata["video_stream_count"],
                "selected_stream_index": spec.stream_index,
                "trim_start_seconds": spec.trim_start_seconds,
                "trim_end_seconds": spec.trim_end_seconds,
                "playback_speed": spec.playback_speed,
                "crop_and_grade_match_renderer": True,
            },
            {"output_seconds": output_times, "source_seconds": source_times},
        )

    def _knowledge(self, spec: CompositionSpec) -> dict[str, Any]:
        try:
            guidance = background_guidance(self.project_root)
            filters = {"composition": spec.aesthetic} if spec.aesthetic != "balanced" else {}
            query = (
                query_knowledge(self.project_root, filters, limit=3)
                if filters
                else {"status": "not_requested", "results": []}
            )
            terms = guidance.get("terms", [])
            return {
                "status": "available",
                "aggregate_source": guidance.get("source"),
                "relevant_terms": [
                    {
                        "dimension": t["dimension"],
                        "attribute": t["attribute"],
                        "value": t["canonical_value"],
                        "support_count": t["support_count"],
                    }
                    for t in terms
                    if (t["dimension"], t["attribute"])
                    in {
                        ("composition", "text_placement"),
                        ("composition", "subject_placement"),
                        ("typography", "alignment"),
                        ("background", "lighting"),
                    }
                ][:12],
                "query": query,
                "limitations": guidance.get("limitations"),
            }
        except Exception as exc:  # knowledge is optional and must not block composition
            return {
                "status": "unavailable",
                "reason": f"{type(exc).__name__}: {exc}",
                "results": [],
            }

    def _evaluate_candidates(
        self,
        spec: CompositionSpec,
        frames: list[Any],
        knowledge: dict[str, Any],
        transform: dict[str, Any],
        preview_background: Image.Image,
    ) -> tuple[list[dict[str, Any]], list[str], float]:
        if spec.typography is not None:
            started = time.perf_counter()
            result = self._evaluate_manual(spec, frames)
            return (
                result,
                [
                    "Manual typography is preserved; automatic repositioning and resizing "
                    "are disabled."
                ],
                time.perf_counter() - started,
            )
        positions = self._rank_positions(spec, frames, knowledge)
        families = _font_families(spec)
        sizes = _font_sizes(spec)
        candidate_specs: list[TypographySpec] = []
        candidate_details: list[tuple[int, int, str]] = []
        count = 0
        for position in positions:
            for family_index, family in enumerate(families):
                for size in sizes:
                    if count >= spec.max_candidates:
                        break
                    count += 1
                    align = spec.alignment or _alignment(position[1])
                    color = spec.color or _automatic_color(
                        frames, _coarse_rect(spec, position, size)
                    )
                    content = spec.text or "".join(span.text for span in spec.spans)
                    content_script = script_for(content)
                    line_height = (
                        1.24
                        if "\n" in content
                        else 1.2
                        if content_script in {"devanagari", "mixed"}
                        else 1.18
                    )
                    block = TextBlock(
                        text=spec.text,
                        spans=spec.spans,
                        font_family=family,
                        font_size=size,
                        min_font_size=size
                        if spec.font_size is not None
                        else spec.minimum_font_size,
                        max_font_size=size
                        if spec.font_size is not None
                        else spec.maximum_font_size,
                        fit_mode="fixed" if spec.font_size is not None else "shrink",
                        weight=spec.font_weight,
                        italic=spec.font_italic,
                        line_height=spec.line_height or line_height,
                        align=align,
                        anchor=spec.anchor or position[1],
                        x=spec.position[0] if spec.position is not None else position[2],
                        y=spec.position[1] if spec.position is not None else position[3],
                        width=0.76 if spec.anchor is not None else 0.82,
                        height=_block_height(spec, size),
                        color=color,
                        letter_spacing=spec.letter_spacing,
                        shadow=spec.allow_shadow,
                    )
                    candidate_specs.append(
                        TypographySpec(
                            (block,), width=spec.width, height=spec.height, safe_area=spec.safe_area
                        )
                    )
                    candidate_details.append((count, family_index, position[0]))
                if count >= spec.max_candidates:
                    break
            if count >= spec.max_candidates:
                break

        measurement_started = time.perf_counter()
        measurements = self._typography.measure_many(candidate_specs)
        measurement_seconds = time.perf_counter() - measurement_started
        candidates = [
            self._measure_candidate(
                spec,
                frames,
                typography,
                measured,
                candidate_id,
                position,
                knowledge,
            )
            for typography, measured, (candidate_id, _family_order, position) in zip(
                candidate_specs, measurements, candidate_details, strict=True
            )
        ]
        for item, (_candidate_id, family_index, _position) in zip(
            candidates, candidate_details, strict=True
        ):
            item["record"]["font_family_candidate_order"] = family_index
            item["record"]["measurement_mode"] = "batched"
        if spec.diagnostics_dir:
            spec.diagnostics_dir.mkdir(parents=True, exist_ok=True)
            feasible_candidates = [
                item for item in candidates if not item["record"]["rejected_reasons"]
            ]
            top = sorted(
                feasible_candidates,
                key=lambda value: (
                    -value["record"].get("score", 0),
                    value["record"]["candidate_id"],
                ),
            )[:6]
            with tempfile.TemporaryDirectory(prefix="reelstudio-compose-preview-") as temp_dir:
                for item in top:
                    image_path = (
                        Path(temp_dir) / f"candidate-{item['record']['candidate_id']:02d}.png"
                    )
                    overlay = self._typography.render(item["spec"], image_path)
                    item["overlay_path"] = image_path
                    item["record"]["temporary_overlay_bytes"] = overlay["bytes"]
                    with Image.open(image_path) as candidate_overlay:
                        preview = Image.alpha_composite(
                            preview_background.convert("RGBA"), candidate_overlay.convert("RGBA")
                        ).convert("RGB")
                        preview.thumbnail((540, 960), Image.Resampling.LANCZOS)
                        preview.save(
                            spec.diagnostics_dir
                            / f"candidate-{item['record']['candidate_id']:02d}.jpg",
                            quality=90,
                        )
            candidate_overlay_count = len(top)
            for item in candidates:
                item["record"].setdefault("temporary_overlay_bytes", 0)
            if candidates:
                candidates[0]["record"]["candidate_preview_overlay_count"] = candidate_overlay_count
        if not candidates:
            raise CompositionError("No typography layout candidates could be measured.")
        return candidates, [], measurement_seconds

    def _evaluate_manual(self, spec: CompositionSpec, frames: list[Any]) -> list[dict[str, Any]]:
        with tempfile.TemporaryDirectory(prefix="reelstudio-compose-manual-") as temp_dir:
            measured = self._typography.render(spec.typography, Path(temp_dir) / "manual.png")
        bounds = [item["text_bounds"] for item in measured["blocks"]]
        rects = [_normalize_bounds(value, spec.width, spec.height) for value in bounds]
        reasons = []
        for i, rect in enumerate(rects):
            if not inside_safe_area(rect, spec.safe_area):
                reasons.append(f"manual block {i} leaves configured safe area")
            if any(_protected_overlap(rect, protected) for protected in spec.protected_regions):
                reasons.append(f"manual block {i} overlaps an explicit protected region")
        record = {
            "candidate_id": 1,
            "position": "manual",
            "score": 1.0 if not reasons and measured["valid"] else 0.0,
            "score_components": {"manual_override": 1.0},
            "text_bounds": bounds,
            "normalized_bounds": rects,
            "font_sizes": [item["font_size"] for item in measured["blocks"]],
            "colors": [block.color for block in spec.typography.blocks],
            "rejected_reasons": reasons
            + ([] if measured["valid"] else ["Phase 4 measured layout validation failed"]),
            "readability": [
                {"contrast_ratio_10th_percentile": contrast_for_color(frames, rect, block.color)}
                for rect, block in zip(rects, spec.typography.blocks, strict=False)
            ],
        }
        return [{"spec": spec.typography, "record": record, "treatment": {"scrim": False}}]

    def _measure_candidate(
        self,
        spec: CompositionSpec,
        frames: list[Any],
        typography: TypographySpec,
        measured: dict[str, Any],
        candidate_id: int,
        position: str,
        knowledge: dict[str, Any],
    ) -> dict[str, Any]:
        rejected: list[str] = []
        try:
            block_result = measured["blocks"][0]
            bounds = block_result["text_bounds"]
            rect = _normalize_bounds(bounds, spec.width, spec.height)
            if not measured["valid"]:
                rejected.append(
                    "Phase 4 text fitting, font coverage or safe-area validation failed"
                )
            if not inside_safe_area(rect, spec.safe_area):
                rejected.append("measured text bounds cross the safe area")
            if any(_protected_overlap(rect, protected) for protected in spec.protected_regions):
                rejected.append("measured text overlaps an explicit protected region")
            color = typography.blocks[0].color
            if spec.color is None:
                black, white = "#171615", "#FFFFFF"
                black_ratio = contrast_for_color(frames, rect, black)
                white_ratio = contrast_for_color(frames, rect, white)
                color = white if white_ratio >= black_ratio else black
                block = replace(typography.blocks[0], color=color)
                typography = replace(typography, blocks=(block,))
            contrast = contrast_for_color(frames, rect, color)
            large_text = block_result["font_size"] >= 72
            threshold = 3.0 if large_text else 4.5
            metrics = region_metrics(frames, rect)
            treatment = {"scrim": False, "shadow": spec.allow_shadow, "color": color}
            warnings = []
            if contrast < threshold and spec.allow_scrim and spec.scrim_opacity > 0:
                scrim_color = (
                    "#101010" if color.upper() not in {"#171615", "#000000"} else "#FFFFFF"
                )
                opacity, contrast = _adaptive_scrim_opacity(
                    frames,
                    rect,
                    color,
                    scrim_color,
                    spec.scrim_opacity,
                    threshold + spec.contrast_margin,
                )
                treatment = {
                    "scrim": True,
                    "scrim_color": scrim_color,
                    "opacity": opacity,
                    "feather_radius_px": 32,
                    "color": color,
                    "contrast_target": threshold,
                }
                padding = (24 + 1.5 * treatment["feather_radius_px"]) / min(spec.width, spec.height)
                treatment_rect = (
                    max(0.0, rect[0] - padding),
                    max(0.0, rect[1] - padding),
                    min(1.0, rect[2] + padding),
                    min(1.0, rect[3] + padding),
                )
                if any(
                    _protected_overlap(treatment_rect, protected)
                    for protected in spec.protected_regions
                ):
                    rejected.append("feathered readability treatment overlaps a protected region")
                if contrast < threshold - 0.001:
                    message = (
                        f"Sampled contrast remains {contrast:.2f}:1 below the "
                        f"{threshold:.1f}:1 target at maximum scrim opacity."
                    )
                    if spec.color is None:
                        rejected.append(message)
                    else:
                        warnings.append(message)
            elif contrast < threshold:
                message = f"Sampled contrast is {contrast:.2f}:1 below {threshold:.1f}:1."
                if spec.color is not None:
                    warnings.append(message)
                else:
                    rejected.append(message)
            shadow = spec.allow_shadow and not (
                contrast >= threshold + 2.0 and metrics["visual_interest"] < 0.2
            )
            block = replace(typography.blocks[0], shadow=shadow)
            typography = replace(typography, blocks=(block,))
            treatment["shadow"] = shadow
            negative_space = metrics["negative_space"]
            protection = 1 - min(1, metrics["visual_interest"])
            temporal = max(0, 1 - metrics["temporal_contrast_stddev"] / 6)
            target_size = _preferred_size(spec)
            size_fit = max(
                0, 1 - abs(block_result["font_size"] - target_size) / max(target_size, 1)
            )
            contrast_score = min(1, contrast / threshold)
            font_pairing = _font_background_pairing(
                spec,
                block.font_family,
                negative_space,
                metrics["visual_interest"],
            )
            knowledge_bonus, knowledge_reason = _knowledge_bonus(position, spec, knowledge)
            components = {
                "readability_contrast": round(contrast_score, 4),
                "negative_space": round(negative_space, 4),
                "visual_interest_avoidance": round(protection, 4),
                "temporal_stability": round(temporal, 4),
                "typographic_scale_fit": round(size_fit, 4),
                "background_font_pairing": round(font_pairing, 4),
                "knowledge_soft_prior": knowledge_bonus,
            }
            score = (
                0.30 * contrast_score
                + 0.23 * negative_space
                + 0.18 * protection
                + 0.14 * temporal
                + 0.10 * size_fit
                + 0.05 * font_pairing
                + knowledge_bonus
            )
            return {
                "spec": typography,
                "treatment": treatment,
                "overlay_path": None,
                "record": {
                    "candidate_id": candidate_id,
                    "position": position,
                    "alignment": typography.blocks[0].align,
                    "anchor": typography.blocks[0].anchor,
                    "normalized_position": {
                        "x": typography.blocks[0].x,
                        "y": typography.blocks[0].y,
                    },
                    "font_family": typography.blocks[0].font_family,
                    "requested_font_size": typography.blocks[0].font_size,
                    "actual_font_size": block_result["font_size"],
                    "fit_mode": typography.blocks[0].fit_mode,
                    "color": color,
                    "text_bounds": bounds,
                    "normalized_bounds": rect,
                    "score": round(score, 5),
                    "score_components": components,
                    "region_measurements": metrics,
                    "readability": {
                        "contrast_ratio_10th_percentile": round(contrast, 3),
                        "threshold": threshold,
                    },
                    "shadow": shadow,
                    "background_font_pairing": round(font_pairing, 4),
                    "knowledge_note": knowledge_reason,
                    "warnings": warnings,
                    "rejected_reasons": rejected,
                },
            }
        except (TypographyRenderError, OSError, ValueError, KeyError) as exc:
            return {
                "spec": typography,
                "treatment": {"scrim": False},
                "overlay_path": None,
                "record": {
                    "candidate_id": candidate_id,
                    "position": position,
                    "score": 0.0,
                    "score_components": {},
                    "rejected_reasons": [f"measurement failed: {type(exc).__name__}: {exc}"],
                },
            }

    def _rank_positions(
        self, spec: CompositionSpec, frames: list[Any], knowledge: dict[str, Any]
    ) -> list[tuple[str, str, float, float]]:
        if spec.position is not None:
            anchor = spec.anchor or "custom"
            return [("explicit", anchor, spec.position[0], spec.position[1])]
        if spec.anchor is not None:
            positions = {
                "top-left": (0.10, 0.12),
                "top-center": (0.5, 0.12),
                "top-right": (0.90, 0.12),
                "center-left": (0.10, 0.5),
                "center": (0.5, 0.5),
                "center-right": (0.90, 0.5),
                "bottom-left": (0.10, 0.78),
                "bottom-center": (0.5, 0.78),
                "bottom-right": (0.90, 0.78),
                "custom": (0.5, 0.5),
            }
            x, y = positions[spec.anchor]
            return [("explicit-anchor", spec.anchor, x, y)]
        choices = list(_POSITIONS)
        metrics = []
        for name, anchor, x, y in choices:
            size = spec.font_size or _preferred_size(spec)
            rect = _coarse_rect(spec, (name, anchor, x, y), size)
            region = region_metrics(frames, rect)
            protected_overlap = any(
                _protected_overlap(rect, item) for item in spec.protected_regions
            )
            if protected_overlap:
                quick = -1.0
            else:
                quick = (
                    0.55 * region["negative_space"]
                    + 0.45 * min(1, region["contrast_ratio_10th_percentile"] / 4.5)
                    - 0.08 * region["visual_interest"]
                )
                if spec.focal_point:
                    fx, fy = spec.focal_point
                    focal_rect = (
                        max(0, fx - 0.1),
                        max(0, fy - 0.1),
                        min(1, fx + 0.1),
                        min(1, fy + 0.1),
                    )
                    if intersects(rect, focal_rect):
                        quick -= 0.08
            quick += _knowledge_bonus(name, spec, knowledge)[0]
            metrics.append((quick, name, anchor, x, y))
        viable = [item for item in metrics if item[0] >= 0]
        if not viable:
            raise CompositionError(
                "All automatic placement regions conflict with explicit protected areas."
            )
        viable.sort(key=lambda item: (-item[0], item[1]))
        target_count = min(
            len(viable),
            max(
                1,
                spec.max_candidates
                // max(1, len(_font_families(spec)) * min(2, len(_font_sizes(spec)))),
            ),
        )
        selected = []
        for item in viable:
            anchor_x, anchor_y = item[3], item[4]
            if all(math.hypot(anchor_x - sx, anchor_y - sy) >= 0.18 for sx, sy in selected):
                selected.append((anchor_x, anchor_y))
                if len(selected) >= target_count:
                    break
        result = []
        for item in viable:
            if any(abs(item[3] - sx) < 1e-6 and abs(item[4] - sy) < 1e-6 for sx, sy in selected):
                result.append((item[1], item[2], item[3], item[4]))
        return result

    def _write_diagnostics(
        self,
        spec: CompositionSpec,
        frames: list[Image.Image],
        analyses: list[Any],
        candidates: list[dict[str, Any]],
        selected: dict[str, Any],
        report: dict[str, Any],
    ) -> None:
        target = spec.diagnostics_dir
        target.mkdir(parents=True, exist_ok=True)
        frame = frames[len(frames) // 2].convert("RGB")
        interest = analyses[len(analyses) // 2].visual_interest
        visual = Image.fromarray(np.uint8(np.clip(interest * 210, 0, 210)), mode="L").resize(
            frame.size
        )
        heat = Image.new("RGB", frame.size, (180, 35, 25))
        tint = Image.composite(heat, frame, visual)
        draw = ImageDraw.Draw(tint, "RGBA")
        selected_rects = selected.get("normalized_bounds", [])
        if isinstance(selected_rects, tuple):
            selected_rects = [selected_rects]
        for rect in selected_rects:
            if isinstance(rect, dict):
                rect = _normalize_bounds(rect, spec.width, spec.height)
            draw.rectangle(
                _pixel_rect(tuple(rect), frame.size), outline=(80, 255, 130, 255), width=5
            )
        for region in spec.protected_regions:
            draw.rectangle(_pixel_rect(region, frame.size), outline=(255, 65, 65, 255), width=5)
        tint.save(target / "background-analysis-map.jpg", quality=88)
        report["diagnostic_files"] = {
            "analysis_map": str(target / "background-analysis-map.jpg"),
            "candidate_previews": sorted(p.name for p in target.glob("candidate-*.jpg")),
        }
        (target / "composition-plan.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )


def _font_families(spec: CompositionSpec) -> list[str]:
    if spec.font_family:
        return [spec.font_family]
    if spec.preferred_font_families:
        return list(spec.preferred_font_families)
    content = spec.text or "".join(span.text for span in spec.spans)
    script = script_for(content)
    styles = {
        "minimal": ["Inter", "Cormorant Garamond"],
        "expressive": ["Caveat", "Cormorant Garamond"],
        "serif": ["Cormorant Garamond", "Noto Serif Devanagari"],
        "sans": ["Inter", "Noto Sans Devanagari"],
        "handwritten": ["Caveat", "Cormorant Garamond"],
        "balanced": ["Cormorant Garamond", "Inter"],
    }
    if script == "devanagari":
        return ["Noto Serif Devanagari", "Noto Sans Devanagari"]
    return styles[spec.aesthetic]


def _font_sizes(spec: CompositionSpec) -> list[int]:
    if spec.font_size is not None:
        return [spec.font_size]
    count = len((spec.text or "".join(span.text for span in spec.spans)).replace("\n", " ").strip())
    base = spec.preferred_font_size or (
        102 if count <= 18 else 90 if count <= 38 else 76 if count <= 70 else 64
    )
    if spec.aesthetic == "minimal":
        base = round(base * 0.88)
    elif spec.aesthetic == "expressive":
        base = round(base * 1.12)
    base = max(spec.minimum_font_size, min(spec.maximum_font_size, base))
    small = max(spec.minimum_font_size, round(base * 0.78))
    return [base, small] if base != small else [base]


def _preferred_size(spec: CompositionSpec) -> int:
    return spec.font_size or spec.preferred_font_size or _font_sizes(spec)[0]


def _alignment(position: str) -> str:
    return (
        "left" if position.endswith("left") else "right" if position.endswith("right") else "center"
    )


def _block_height(spec: CompositionSpec, size: int) -> float:
    content = spec.text or "".join(span.text for span in spec.spans)
    lines = content.count("\n") + 1
    chars = max((len(line) for line in content.splitlines() or [content]), default=1)
    if chars > 28:
        lines += math.ceil(chars / 28) - 1
    return min(0.65, max(0.14, (lines * size * 1.24 + 30) / spec.height))


def _coarse_rect(
    spec: CompositionSpec,
    position: tuple[str, str, float, float],
    size: int,
) -> tuple[float, float, float, float]:
    name, _, x, y = position
    width = 0.82
    height = _block_height(spec, size)
    if name.endswith("left"):
        left = x
        right = min(1.0, x + width)
    elif name.endswith("right"):
        left = max(0.0, x - width)
        right = x
    else:
        left, right = x - width / 2, x + width / 2
    if name.startswith("top"):
        top, bottom = y, min(1.0, y + height)
    elif name.startswith("bottom"):
        top, bottom = max(0.0, y - height), y
    else:
        top, bottom = y - height / 2, y + height / 2
    return (max(0, left), max(0, top), min(1, right), min(1, bottom))


def _position_center(
    position: tuple[str, str, float, float], spec: CompositionSpec, size: int
) -> tuple[float, float]:
    rect = _coarse_rect(spec, position, size)
    return ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2)


def _automatic_color(frames: list[Any], rect: tuple[float, float, float, float]) -> str:
    black, white = "#171615", "#FFFFFF"
    return (
        white
        if contrast_for_color(frames, rect, white) >= contrast_for_color(frames, rect, black)
        else black
    )


def _normalize_bounds(
    bounds: dict[str, float], width: int, height: int
) -> tuple[float, float, float, float]:
    return (
        bounds["x"] / width,
        bounds["y"] / height,
        bounds["right"] / width,
        bounds["bottom"] / height,
    )


def _protected_overlap(
    rect: tuple[float, float, float, float],
    protected: tuple[float, float, float, float],
    padding: float = 0.008,
) -> bool:
    expanded = (
        max(0.0, protected[0] - padding),
        max(0.0, protected[1] - padding),
        min(1.0, protected[2] + padding),
        min(1.0, protected[3] + padding),
    )
    return intersects(rect, expanded)


def _knowledge_bonus(
    position: str, spec: CompositionSpec, knowledge: dict[str, Any]
) -> tuple[float, str]:
    # Very small capped priors keep local reference correlations advisory, never decisive.
    values = {
        "top-center": "upper center",
        "center": "center",
        "bottom-center": "lower center",
        "top-left": "upper left",
        "top-right": "upper right",
        "bottom-left": "lower left",
        "bottom-right": "lower right",
    }
    wanted = values.get(position, position.replace("-", " "))
    terms = knowledge.get("relevant_terms", [])
    matches = [
        t
        for t in terms
        if t.get("attribute") == "text_placement" and t.get("value", "").replace("-", " ") == wanted
    ]
    if not matches:
        return 0.0, "No matching placement evidence; neutral prior used."
    support = max(int(t.get("support_count", 0)) for t in matches)
    bonus = min(0.025, math.log1p(support) * 0.006)
    return (
        round(bonus, 5),
        f"Soft prior from {support} aggregate observations; capped at 0.025.",
    )


def _apply_readability_scrim(
    overlay_path: Path,
    bounds: dict[str, float] | list[dict[str, float]],
    treatment: dict[str, Any],
    width: int,
    height: int,
) -> None:
    if isinstance(bounds, dict):
        bounds = [bounds]
    with Image.open(overlay_path) as image:
        text = image.convert("RGBA")
    mask = Image.new("L", text.size, 0)
    draw = ImageDraw.Draw(mask)
    color = treatment.get("scrim_color", "#101010").lstrip("#")
    rgb = tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))
    opacity = round(treatment["opacity"] * 255)
    padding = 24
    feather = int(treatment.get("feather_radius_px", 18))
    for rect in bounds:
        box = (
            max(0, int(rect["x"] - padding)),
            max(0, int(rect["y"] - padding)),
            min(width, int(rect["right"] + padding)),
            min(height, int(rect["bottom"] + padding)),
        )
        draw.rounded_rectangle(box, radius=18, fill=opacity)
    mask = mask.filter(ImageFilter.GaussianBlur(radius=feather))
    back = Image.new("RGBA", text.size, rgb + (0,))
    back.putalpha(mask)
    Image.alpha_composite(back, text).save(overlay_path)


def _adaptive_scrim_opacity(
    frames: list[Any],
    rect: tuple[float, float, float, float],
    foreground: str,
    scrim_color: str,
    max_opacity: float,
    target: float,
) -> tuple[float, float]:
    """Choose the least opaque bounded scrim that clears sampled contrast."""
    initial = contrast_for_color(frames, rect, foreground)
    if initial >= target:
        return 0.0, initial
    capped = max(0.0, min(0.6, max_opacity))
    high_contrast = contrast_for_color(
        frames, rect, foreground, scrim_color=scrim_color, scrim_opacity=capped
    )
    if high_contrast < target - 0.001:
        return capped, high_contrast
    low, high = 0.0, capped
    for _ in range(12):
        middle = (low + high) / 2
        contrast = contrast_for_color(
            frames, rect, foreground, scrim_color=scrim_color, scrim_opacity=middle
        )
        if contrast >= target - 0.001:
            high = middle
        else:
            low = middle
    opacity = round(high, 3)
    return opacity, contrast_for_color(
        frames, rect, foreground, scrim_color=scrim_color, scrim_opacity=opacity
    )


def _font_background_pairing(
    spec: CompositionSpec,
    family: str,
    negative_space: float,
    visual_interest: float,
) -> float:
    """Add a small, explainable serif/sans preference for automatic font choices."""
    if spec.font_family or spec.preferred_font_families:
        return 0.5
    serif = "serif" in family.lower() or "cormorant" in family.lower()
    calm_open_region = negative_space >= 0.62 and visual_interest < 0.22
    complex_region = visual_interest >= 0.3 or negative_space < 0.4
    preferred = (calm_open_region and serif) or (complex_region and not serif)
    return 1.0 if preferred else 0.0


def _pixel_rect(
    rect: tuple[float, float, float, float], size: tuple[int, int]
) -> tuple[int, int, int, int]:
    return (
        round(rect[0] * size[0]),
        round(rect[1] * size[1]),
        round(rect[2] * size[0]),
        round(rect[3] * size[1]),
    )


def _sample_output_times(duration: float, count: int) -> list[float]:
    if count == 1:
        return [duration / 2]
    return [duration * (i + 1) / (count + 1) for i in range(count)]


def _explicit_fields(spec: CompositionSpec) -> list[str]:
    result = []
    for field_name in (
        "typography",
        "font_family",
        "font_size",
        "alignment",
        "position",
        "anchor",
        "color",
        "focal_point",
        "protected_regions",
    ):
        value = getattr(spec, field_name)
        if value not in (None, (), ""):
            result.append(field_name)
    return result


def _automatic_fields(spec: CompositionSpec) -> list[str]:
    return [
        name
        for name in ("font_family", "font_size", "alignment", "position", "color")
        if name not in _explicit_fields(spec)
    ]
