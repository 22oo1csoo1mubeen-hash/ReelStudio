"""Reproducible local timing of synthetic moving-background render workloads."""

from __future__ import annotations

import json
import subprocess
import time
import tracemalloc
from pathlib import Path
from typing import Any

from reelstudio.rendering.spec import ColorGradeSpec, EffectsSpec
from reelstudio.rendering.tools import MediaTools, resolve_media_tools
from reelstudio.rendering.video import MovingBackgroundRenderer, inspect_video
from reelstudio.rendering.video_spec import VideoRenderSpec
from reelstudio.typography.presets import make_spec
from reelstudio.typography.renderer import TypographyRenderer


def run_video_benchmark(
    project_root: Path,
    output_dir: Path | None = None,
    tools: MediaTools | None = None,
) -> dict[str, Any]:
    """Generate local synthetic sources and measure representative 9:16 work paths."""
    media_tools = tools or resolve_media_tools()
    destination = output_dir or (
        project_root / "references" / "reports" / "moving-renderer" / "benchmark"
    )
    if (destination / "benchmark.json").exists():
        raise FileExistsError(
            f"Benchmark report already exists at {destination / 'benchmark.json'}."
        )
    sources, output, overlays = (
        destination / "synthetic-sources",
        destination / "videos",
        destination / "overlays",
    )
    for directory in (sources, output, overlays):
        directory.mkdir(parents=True, exist_ok=True)
    source_specs = {
        "portrait": (1080, 1920, 10),
        "landscape": (1920, 1080, 10),
    }
    source_times: dict[str, float] = {}
    for name, (width, height, duration) in source_specs.items():
        path = sources / f"{name}-test-pattern.mp4"
        started = time.perf_counter()
        command = [
            str(media_tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size={width}x{height}:rate=30:duration={duration}",
            "-c:v",
            media_tools.encoder,
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=240)
        if result.returncode:
            raise RuntimeError(
                f"Could not generate synthetic {name} benchmark input: {result.stderr[-1000:]}"
            )
        source_times[name] = round(time.perf_counter() - started, 4)
    overlay_path = overlays / "original-placeholder-overlay.png"
    typography_started = time.perf_counter()
    with TypographyRenderer(project_root) as typography:
        typography_result = typography.render(
            make_spec("A quiet moment", "editorial"), overlay_path
        )
    typography_seconds = time.perf_counter() - typography_started

    cases = [
        ("landscape-normal", "landscape", 8, 1.0, {}, {}, "none"),
        ("portrait-normal", "portrait", 8, 1.0, {}, {}, "none"),
        ("portrait-speedup", "portrait", 8, 1.25, {}, {}, "none"),
        (
            "portrait-colour-grade",
            "portrait",
            8,
            1.0,
            {"warmth": 0.12, "saturation": 0.92},
            {"vignette": 0.12},
            "none",
        ),
        ("portrait-repeat-loop", "portrait", 12, 1.0, {}, {}, "repeat"),
    ]
    renderer = MovingBackgroundRenderer(media_tools)
    reports = []
    tracemalloc.start()
    for case, source_name, duration, speed, grade, effects, loop in cases:
        source = sources / f"{source_name}-test-pattern.mp4"
        ffprobe_started = time.perf_counter()
        source_metadata = inspect_video(source, media_tools)
        ffprobe_seconds = time.perf_counter() - ffprobe_started
        spec = VideoRenderSpec(
            source=source,
            output=output / f"{case}.mp4",
            overlay=overlay_path,
            duration_seconds=duration,
            frame_rate=30,
            playback_speed=speed,
            grade=ColorGradeSpec(**grade),
            effects=EffectsSpec(**effects),
            short_source_policy="loop" if loop == "repeat" else "reject",
            loop_mode=loop,
        )
        rendered = renderer.render(spec)
        reports.append(
            {
                "case": case,
                "source": {
                    "width": source_metadata["streams"][0]["display_width"],
                    "height": source_metadata["streams"][0]["display_height"],
                    "frame_rate": source_metadata["streams"][0]["average_frame_rate"],
                    "duration_seconds": source_metadata["duration_seconds"],
                    "bytes": source_metadata["file_size_bytes"],
                },
                "output": rendered["validation"],
                "settings": {
                    "speed": speed,
                    "grade": grade,
                    "effects": effects,
                    "loop_mode": loop or "none",
                    "encoder": media_tools.encoder,
                    "preset": spec.preset,
                    "crf": spec.crf,
                },
                "quality_assessment": rendered["source_quality"],
                "timings": {
                    "separate_ffprobe_inspection_seconds": round(ffprobe_seconds, 4),
                    **json.loads(Path(rendered["metadata"]).read_text(encoding="utf-8"))[
                        "measurements"
                    ],
                },
            }
        )
    _, python_peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    summary = {
        "benchmark_version": 1,
        "input_kind": (
            "Synthetic FFmpeg testsrc2 patterns; timing only, not visual-quality evidence."
        ),
        "hardware": (
            "Windows 11 ARM64, Qualcomm Snapdragon X1, about 16 GB RAM; "
            "FFmpeg 9.1 x64 binary under Windows emulation."
        ),
        "software": media_tools.inspect(),
        "source_generation_seconds": source_times,
        "typography_overlay_seconds": round(typography_seconds, 4),
        "typography_overlay_measurements": typography_result,
        "python_tracemalloc_peak_bytes": python_peak,
        "memory_scope": (
            "Python traced allocations only. Excludes process working set, FFmpeg native memory, "
            "and Edge browser process memory."
        ),
        "cases": reports,
        "financial_expenditure": 0,
    }
    (destination / "benchmark.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "output": str(destination),
        "report": str(destination / "benchmark.json"),
        "case_count": len(reports),
        "cases": [
            {
                "case": item["case"],
                "seconds": item["timings"]["total_seconds"],
                "output_bytes": item["output"]["file_size_bytes"],
            }
            for item in reports
        ],
    }
