"""Lightweight, output-coordinate background metrics for composition planning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from reelstudio.typography.spec import SafeArea

ANALYSIS_WIDTH = 270


@dataclass(frozen=True)
class FrameAnalysis:
    luminance: np.ndarray
    edge_strength: np.ndarray
    visual_interest: np.ndarray
    summary: dict[str, float | list[float] | int]


def analyze_background_frames(
    frames: list[Image.Image], width: int, height: int
) -> tuple[list[FrameAnalysis], dict[str, Any]]:
    """Analyze representative, already cropped and graded output-canvas frames."""
    if not frames:
        raise ValueError("At least one transformed background frame is required.")
    analysed: list[FrameAnalysis] = []
    for source in frames:
        if source.size != (width, height):
            raise ValueError("Background frames must already match the intended output canvas.")
        scaled_height = max(1, round(ANALYSIS_WIDTH * height / width))
        rgb = np.asarray(
            source.convert("RGB").resize(
                (ANALYSIS_WIDTH, scaled_height), Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        )
        lum = rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722
        gx, gy = np.gradient(lum)
        edge = np.hypot(gx, gy)
        local = np.asarray(
            Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8)).filter(
                ImageFilter.GaussianBlur(radius=9)
            ),
            dtype=np.float32,
        )
        detail = np.abs(lum - local)
        scale = max(float(np.percentile(edge + detail, 95)), 1.0)
        interest = np.clip((edge * 0.72 + detail * 0.28) / scale, 0, 1)
        analysed.append(
            FrameAnalysis(
                luminance=lum,
                edge_strength=edge,
                visual_interest=interest,
                summary={
                    "mean_luminance": round(float(lum.mean()), 2),
                    "luminance_stddev": round(float(lum.std()), 2),
                    "mean_saturation": round(float(np.std(rgb, axis=2).mean()), 2),
                    "edge_strength_mean": round(float(edge.mean()), 3),
                    "visual_interest_mean": round(float(interest.mean()), 3),
                    "analysis_width": ANALYSIS_WIDTH,
                    "analysis_height": scaled_height,
                },
            )
        )
    summaries = [frame.summary for frame in analysed]
    report: dict[str, Any] = {
        "canvas": {
            "width": width,
            "height": height,
            "coordinates": "normalized output-canvas coordinates",
        },
        "frame_count": len(analysed),
        "frames": summaries,
        "method": "downscaled luminance, gradient magnitude and local-detail proxy",
        "confidence": 0.38,
        "limitations": [
            "Brightness, edges and local detail are visual proxies, not object or semantic subject "
            "detection.",
            "Uniform regions may still contain important subjects; caller-protected areas "
            "are authoritative.",
        ],
    }
    return analysed, report


def region_metrics(
    frames: list[FrameAnalysis], rect: tuple[float, float, float, float]
) -> dict[str, float]:
    """Return conservative spatial and temporal metrics for a normalized rectangle."""
    left, top, right, bottom = rect
    contrasts: list[float] = []
    textures: list[float] = []
    interests: list[float] = []
    means: list[float] = []
    for frame in frames:
        h, w = frame.luminance.shape
        x0, x1 = max(0, int(left * w)), min(w, max(1, int(np.ceil(right * w))))
        y0, y1 = max(0, int(top * h)), min(h, max(1, int(np.ceil(bottom * h))))
        luminance = frame.luminance[y0:y1, x0:x1]
        edge = frame.edge_strength[y0:y1, x0:x1]
        interest = frame.visual_interest[y0:y1, x0:x1]
        if luminance.size == 0:
            contrasts.append(1.0)
            textures.append(1.0)
            interests.append(1.0)
            means.append(127.5)
            continue
        black_ratio = (np.percentile(luminance, 10) + 5) / 5
        white_ratio = 255 / (np.percentile(luminance, 90) + 5)
        contrasts.append(float(max(black_ratio, white_ratio)))
        textures.append(float(min(1.0, edge.mean() / 28 + luminance.std() / 190)))
        interests.append(float(np.mean(interest)))
        means.append(float(luminance.mean()))
    return {
        "contrast_ratio_10th_percentile": round(min(contrasts), 3),
        "negative_space": round(1 - float(np.mean(textures)), 4),
        "visual_interest": round(float(np.mean(interests)), 4),
        "temporal_contrast_stddev": round(float(np.std(contrasts)), 4),
        "temporal_luminance_range": round(max(means) - min(means), 3),
        "mean_luminance": round(float(np.mean(means)), 2),
    }


def intersects(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def inside_safe_area(
    rect: tuple[float, float, float, float], safe: SafeArea, padding: float = 0.0
) -> bool:
    return (
        rect[0] >= safe.left + padding
        and rect[1] >= safe.top + padding
        and rect[2] <= 1 - safe.right - padding
        and rect[3] <= 1 - safe.bottom - padding
    )


def contrast_ratio(luminance: float, foreground: str) -> float:
    red, green, blue = (int(foreground[i : i + 2], 16) for i in (1, 3, 5))
    rgb_lum = (0.2126 * red + 0.7152 * green + 0.0722 * blue) / 255
    bg = max(0.0, min(1.0, luminance / 255))
    fg = max(0.0, min(1.0, rgb_lum))
    return (max(bg, fg) + 0.05) / (min(bg, fg) + 0.05)


def contrast_for_color(
    frames: list[FrameAnalysis],
    rect: tuple[float, float, float, float],
    foreground: str,
    *,
    scrim_color: str | None = None,
    scrim_opacity: float = 0.0,
) -> float:
    """Estimate fixed-color contrast using the tenth percentile over all sampled pixels/frames."""
    red, green, blue = (_linear(int(foreground[i : i + 2], 16) / 255) for i in (1, 3, 5))
    fg = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    ratios = []
    for frame in frames:
        h, w = frame.luminance.shape
        x0, x1 = max(0, int(rect[0] * w)), min(w, max(1, int(np.ceil(rect[2] * w))))
        y0, y1 = max(0, int(rect[1] * h)), min(h, max(1, int(np.ceil(rect[3] * h))))
        sample = frame.luminance[y0:y1, x0:x1] / 255
        if sample.size:
            if scrim_color is not None and scrim_opacity:
                sr, sg, sb = (int(scrim_color[i : i + 2], 16) for i in (1, 3, 5))
                scrim_lum = (0.2126 * sr + 0.7152 * sg + 0.0722 * sb) / 255
                sample = sample * (1 - scrim_opacity) + scrim_lum * scrim_opacity
            bg = np.where(sample <= 0.04045, sample / 12.92, ((sample + 0.055) / 1.055) ** 2.4)
            ratios.append(
                float(np.percentile((np.maximum(bg, fg) + 0.05) / (np.minimum(bg, fg) + 0.05), 10))
            )
    return round(min(ratios), 3) if ratios else 1.0


def _linear(value: float) -> float:
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
