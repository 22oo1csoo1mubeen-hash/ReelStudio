import warnings
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps

_ANALYSIS_SIZE = (320, 320)
_MAX_SOURCE_PIXELS = 100_000_000


class ImageAnalysisError(RuntimeError):
    """Raised when a local image cannot be measured safely."""


def analyze_image(path: Path) -> dict[str, Any]:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(path) as source:
                source_format = source.format
                source_mode = source.mode
                has_transparency = "A" in source.getbands() or "transparency" in source.info
                oriented = ImageOps.exif_transpose(source)
                width, height = oriented.size
                if width <= 0 or height <= 0:
                    raise ImageAnalysisError("Image has invalid dimensions")
                if width * height > _MAX_SOURCE_PIXELS:
                    raise ImageAnalysisError(
                        f"Image exceeds the {_MAX_SOURCE_PIXELS:,}-pixel analysis limit"
                    )
                rgb = oriented.convert("RGB")
                rgb.thumbnail(_ANALYSIS_SIZE, Image.Resampling.LANCZOS)
                pixels = np.asarray(rgb, dtype=np.uint8)
    except ImageAnalysisError:
        raise
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageAnalysisError(f"Could not decode image: {exc}") from exc

    return {
        "width": width,
        "height": height,
        "aspect_ratio": round(width / height, 6),
        "orientation": (
            "portrait" if height > width else "landscape" if width > height else "square"
        ),
        "format": source_format,
        "colour_mode": source_mode,
        "has_transparency": has_transparency,
        "sample_size": {"width": int(pixels.shape[1]), "height": int(pixels.shape[0])},
        "measurements": _measure_pixels(pixels),
        "measurement_method": {
            "library": "Pillow and NumPy",
            "analysis_size_limit": list(_ANALYSIS_SIZE),
            "palette_quantization_levels_per_channel": 8,
            "region_grid": "3x3",
        },
        "interpretation_limits": [
            "Measurements do not identify subjects, emotion, nostalgia, romance or cinematic "
            "quality.",
            "Text-safe regions are low-detail heuristics, not semantic or OCR results.",
        ],
    }


def analyze_frame_sequence(frame_paths: tuple[Path, ...]) -> dict[str, Any]:
    if len(frame_paths) < 2:
        return {
            "classification": "unknown",
            "confidence": "low",
            "sampled_frame_count": len(frame_paths),
            "mean_frame_difference": None,
            "interpretation": "At least two valid frames are required for temporal comparison.",
            "limitations": [
                "Sparse samples cannot distinguish camera motion, scene changes and animated text."
            ],
        }

    grayscale_frames = [_small_grayscale(path) for path in frame_paths]
    differences = [
        float(np.mean(np.abs(current - previous)))
        for previous, current in zip(grayscale_frames[:-1], grayscale_frames[1:], strict=True)
    ]
    mean_difference = float(np.mean(differences))
    if mean_difference < 0.02:
        classification = "near_static_visual_change"
    elif mean_difference < 0.08:
        classification = "subtle_visual_change"
    else:
        classification = "substantial_visual_change_or_scene_change"
    return {
        "classification": classification,
        "confidence": "low",
        "sampled_frame_count": len(frame_paths),
        "mean_frame_difference": round(mean_difference, 6),
        "pairwise_differences": [round(value, 6) for value in differences],
        "method": "Mean absolute grayscale pixel difference after 64x64 normalization.",
        "limitations": [
            "Sparse frame differences do not prove continuous motion.",
            "Camera movement, scene cuts, animated text and background motion are not separated.",
            "A screenshot is recorded as an image and does not imply a static original Reel.",
        ],
    }


def _small_grayscale(path: Path) -> np.ndarray:
    try:
        with Image.open(path) as source:
            image = ImageOps.exif_transpose(source).convert("L")
            image = image.resize((64, 64), Image.Resampling.BILINEAR)
            return np.asarray(image, dtype=np.float32) / 255.0
    except (OSError, Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageAnalysisError(f"Could not decode sampled frame: {exc}") from exc


def _measure_pixels(pixels: np.ndarray) -> dict[str, Any]:
    rgb = pixels.astype(np.float32) / 255.0
    red, green, blue = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    max_channel = np.max(rgb, axis=2)
    min_channel = np.min(rgb, axis=2)
    saturation = np.divide(
        max_channel - min_channel,
        max_channel,
        out=np.zeros_like(max_channel),
        where=max_channel > 0,
    )
    red_blue_delta = float(np.mean(red - blue))
    colour_tendency = (
        "warm" if red_blue_delta > 0.08 else "cool" if red_blue_delta < -0.08 else "balanced"
    )

    horizontal_edges = np.abs(np.diff(luminance, axis=1))
    vertical_edges = np.abs(np.diff(luminance, axis=0))
    edge_total = horizontal_edges.size + vertical_edges.size
    edge_density = (
        float(np.count_nonzero(horizontal_edges > 0.12) + np.count_nonzero(vertical_edges > 0.12))
        / edge_total
        if edge_total
        else 0.0
    )

    regions = _analyse_regions(luminance)
    quantized = np.minimum((pixels // 32) * 32 + 16, 255).astype(np.uint8)
    colours, counts = np.unique(quantized.reshape(-1, 3), axis=0, return_counts=True)
    dominant_colours = [
        {
            "hex": "#{:02x}{:02x}{:02x}".format(*colour.tolist()),
            "share": round(int(count) / int(counts.sum()), 4),
        }
        for colour, count in sorted(
            zip(colours, counts, strict=True), key=lambda item: int(item[1]), reverse=True
        )[:5]
    ]
    brightness = float(np.mean(luminance))
    return {
        "mean_luminance": round(brightness, 4),
        "luminance_percentiles": [
            round(float(value), 4) for value in np.percentile(luminance, [10, 50, 90])
        ],
        "luminance_contrast_stddev": round(float(np.std(luminance)), 4),
        "brightness_band": (
            "dark" if brightness < 0.35 else "light" if brightness >= 0.65 else "midrange"
        ),
        "mean_saturation": round(float(np.mean(saturation)), 4),
        "colour_tendency": colour_tendency,
        "red_blue_mean_delta": round(red_blue_delta, 4),
        "dominant_colours": dominant_colours,
        "edge_density": round(edge_density, 4),
        "visual_complexity_proxy": (
            "low" if edge_density < 0.04 else "high" if edge_density >= 0.12 else "moderate"
        ),
        "regions": regions,
        "candidate_text_regions": [
            region["id"] for region in regions if region["low_detail_candidate"]
        ],
    }


def _analyse_regions(luminance: np.ndarray) -> list[dict[str, Any]]:
    height, width = luminance.shape
    x_edges = np.linspace(0, width, 4, dtype=int)
    y_edges = np.linspace(0, height, 4, dtype=int)
    regions: list[dict[str, Any]] = []
    for row in range(3):
        for column in range(3):
            region = luminance[
                y_edges[row] : y_edges[row + 1], x_edges[column] : x_edges[column + 1]
            ]
            if not region.size:
                regions.append(
                    {
                        "id": f"r{row + 1}c{column + 1}",
                        "bounds_normalized": {
                            "left": round(column / 3, 4),
                            "top": round(row / 3, 4),
                            "right": round((column + 1) / 3, 4),
                            "bottom": round((row + 1) / 3, 4),
                        },
                        "mean_luminance": None,
                        "contrast_stddev": None,
                        "edge_density": None,
                        "low_detail_candidate": False,
                    }
                )
                continue
            contrast = float(np.std(region))
            edge_x = np.abs(np.diff(region, axis=1))
            edge_y = np.abs(np.diff(region, axis=0))
            total = edge_x.size + edge_y.size
            edge_density = (
                float(np.count_nonzero(edge_x > 0.12) + np.count_nonzero(edge_y > 0.12)) / total
                if total
                else 0.0
            )
            regions.append(
                {
                    "id": f"r{row + 1}c{column + 1}",
                    "bounds_normalized": {
                        "left": round(column / 3, 4),
                        "top": round(row / 3, 4),
                        "right": round((column + 1) / 3, 4),
                        "bottom": round((row + 1) / 3, 4),
                    },
                    "mean_luminance": round(float(np.mean(region)), 4),
                    "contrast_stddev": round(contrast, 4),
                    "edge_density": round(edge_density, 4),
                    "low_detail_candidate": edge_density < 0.06 and contrast < 0.17,
                }
            )
    return regions
