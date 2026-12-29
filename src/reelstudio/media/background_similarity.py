"""Lightweight multi-signal visual fingerprinting, duplicate detection and pixel analysis.

Uses only Pillow, NumPy and existing local FFmpeg/FFprobe. Zero extra dependencies.
Distinguishes exact duplicates, near-duplicates (cropped/mirrored/resized/re-graded/
re-encoded/animated variants), similar environments (soft diversity penalty), and distinct scenes.
Pixel statistics describe measured brightness/color/edge properties, NOT semantic vision.
"""

from __future__ import annotations

import io
import math
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageOps

from reelstudio.rendering.tools import MediaToolError, MediaTools, resolve_media_tools

MatchClassification = Literal[
    "exact_duplicate",
    "near_duplicate",
    "similar_environment",
    "distinct",
]

# Calibrated conservative thresholds (documented in docs/engines/background-discovery.md).
DHASH_NEAR_DUP_MAX = 8  # out of 64 bits (<= 12.5% bit difference)
CROP_DHASH_NEAR_DUP_MAX = 7  # center-crop dHash tolerance
AHASH_NEAR_DUP_MAX = 6  # average-hash backup check
STRUCT_CORR_NEAR_DUP_MIN = 0.90  # 16x16 zero-mean normalized grayscale correlation
COLOR_COSINE_NEAR_DUP_MIN = 0.95  # 24-bin RGB histogram cosine similarity
VIDEO_FRAME_MATCH_MIN = 2  # >=2 sampled frames matching flags a video near-duplicate
VIDEO_SINGLE_FRAME_STRICT_DHASH = 4  # single nearly identical frame also triggers review
ENV_COLOR_COSINE_MIN = 0.92  # similar palette/environment (soft diversity penalty)
ENV_LUMA_DELTA_MAX = 22.0  # out of 255


@dataclass(frozen=True)
class ImageDescriptor:
    dhash: str
    dhash_mirror: str
    ahash: str
    crop_dhash_80: str
    crop_dhash_70: str
    struct_grid: tuple[float, ...]  # 16x16 normalized grayscale vector (256 floats, rounded)
    color_hist: tuple[float, ...]  # 3x8 = 24 normalized RGB histogram bins
    mean_luminance: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ImageDescriptor:
        return cls(
            dhash=str(data["dhash"]),
            dhash_mirror=str(data["dhash_mirror"]),
            ahash=str(data["ahash"]),
            crop_dhash_80=str(data["crop_dhash_80"]),
            crop_dhash_70=str(data["crop_dhash_70"]),
            struct_grid=tuple(float(v) for v in data["struct_grid"]),
            color_hist=tuple(float(v) for v in data["color_hist"]),
            mean_luminance=float(data["mean_luminance"]),
        )


@dataclass(frozen=True)
class VisualFingerprint:
    media_kind: Literal["photo", "video"]
    primary: ImageDescriptor
    frame_descriptors: tuple[ImageDescriptor, ...] = ()
    frame_timestamps: tuple[float, ...] = ()
    motion_intensity: float = 0.0
    aspect_ratio: float = 0.0
    version: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "media_kind": self.media_kind,
            "primary": self.primary.to_dict(),
            "frame_descriptors": [item.to_dict() for item in self.frame_descriptors],
            "frame_timestamps": list(self.frame_timestamps),
            "motion_intensity": round(self.motion_intensity, 4),
            "aspect_ratio": round(self.aspect_ratio, 4),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VisualFingerprint:
        return cls(
            media_kind="video" if data.get("media_kind") == "video" else "photo",
            primary=ImageDescriptor.from_dict(data["primary"]),
            frame_descriptors=tuple(
                ImageDescriptor.from_dict(item) for item in data.get("frame_descriptors", ())
            ),
            frame_timestamps=tuple(float(t) for t in data.get("frame_timestamps", ())),
            motion_intensity=float(data.get("motion_intensity", 0.0)),
            aspect_ratio=float(data.get("aspect_ratio", 0.0)),
            version=int(data.get("version", 1)),
        )


@dataclass(frozen=True)
class SimilarityResult:
    classification: MatchClassification
    confidence: float
    min_dhash_distance: int
    structural_correlation: float
    color_cosine: float
    matched_method: str
    matched_frames: int = 0
    diversity_penalty: float = 0.0
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class VisualProperties:
    """Pixel-level image/frame measurements (NOT semantic object/scene recognition)."""

    width: int
    height: int
    mean_luminance: float
    luminance_std: float
    shadow_fraction: float
    highlight_fraction: float
    mean_saturation: float
    warmth_index: float  # >0 warm (R>B), <0 cool (B>R)
    edge_clutter_overall: float
    edge_clutter_top: float
    edge_clutter_middle: float
    edge_clutter_bottom: float
    quietest_zone: Literal["top", "middle", "bottom"]
    vertical_luma_gradient: float  # bottom - top luminance
    dominant_mood_bucket: str
    analysis_method: str = "pixel_level_heuristic"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_image_descriptor(image: Image.Image) -> ImageDescriptor:
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    gray = rgb.convert("L")
    arr_gray = np.asarray(gray, dtype=np.float32)
    mean_luma = float(np.mean(arr_gray))
    dhash = _dhash(gray)
    dhash_mirror = _dhash(ImageOps.mirror(gray))
    ahash = _ahash(gray)
    crop_80 = _center_crop_fraction(gray, 0.80)
    crop_70 = _center_crop_fraction(gray, 0.70)
    crop_dhash_80 = _dhash(crop_80)
    crop_dhash_70 = _dhash(crop_70)
    grid = _normalized_struct_grid(gray, size=16)
    hist = _rgb_histogram(rgb, bins=8)
    return ImageDescriptor(
        dhash=dhash,
        dhash_mirror=dhash_mirror,
        ahash=ahash,
        crop_dhash_80=crop_dhash_80,
        crop_dhash_70=crop_dhash_70,
        struct_grid=grid,
        color_hist=hist,
        mean_luminance=round(mean_luma, 2),
    )


def fingerprint_photo(path: Path) -> VisualFingerprint:
    with Image.open(path) as source:
        oriented = ImageOps.exif_transpose(source).convert("RGB")
        w, h = oriented.size
        descriptor = compute_image_descriptor(oriented)
    return VisualFingerprint(
        media_kind="photo",
        primary=descriptor,
        aspect_ratio=w / h if h else 0.0,
    )


def fingerprint_video(
    path: Path,
    *,
    duration_seconds: float | None = None,
    tools: MediaTools | None = None,
    sample_count: int = 5,
) -> VisualFingerprint:
    media_tools = tools or resolve_media_tools()
    duration = duration_seconds
    if duration is None or duration <= 0:
        duration = _probe_duration(path, media_tools)
    sample_count = max(1, min(7, sample_count))
    if sample_count == 1 or duration <= 0.5:
        fractions = (0.5,)
    else:
        fractions = tuple(0.10 + (0.80 * i / (sample_count - 1)) for i in range(sample_count))
    timestamps: list[float] = []
    frames: list[Image.Image] = []
    descriptors: list[ImageDescriptor] = []
    aspect = 0.0
    for frac in fractions:
        ts = round(max(0.0, min(max(0.0, duration - 0.1), duration * frac)), 3)
        frame = _extract_frame(path, ts, media_tools)
        if frame is None:
            continue
        if aspect == 0.0 and frame.height:
            aspect = frame.width / frame.height
        frames.append(frame)
        descriptors.append(compute_image_descriptor(frame))
        timestamps.append(ts)
    if not descriptors:
        raise MediaToolError(f"Could not extract any representative frames from {path.name}.")
    motion = _measure_motion(frames)
    primary = descriptors[len(descriptors) // 2]
    return VisualFingerprint(
        media_kind="video",
        primary=primary,
        frame_descriptors=tuple(descriptors),
        frame_timestamps=tuple(timestamps),
        motion_intensity=motion,
        aspect_ratio=aspect,
    )


def fingerprint_media(
    path: Path,
    media_kind: str,
    *,
    duration_seconds: float | None = None,
    tools: MediaTools | None = None,
) -> VisualFingerprint:
    if media_kind == "video":
        return fingerprint_video(path, duration_seconds=duration_seconds, tools=tools)
    return fingerprint_photo(path)


def compare_descriptors(a: ImageDescriptor, b: ImageDescriptor) -> SimilarityResult:
    d_direct = _hamming(a.dhash, b.dhash)
    d_mirror = min(_hamming(a.dhash, b.dhash_mirror), _hamming(a.dhash_mirror, b.dhash))
    d_crop = min(
        _hamming(a.dhash, b.crop_dhash_80),
        _hamming(a.crop_dhash_80, b.dhash),
        _hamming(a.crop_dhash_80, b.crop_dhash_80),
        _hamming(a.dhash, b.crop_dhash_70),
        _hamming(a.crop_dhash_70, b.dhash),
    )
    d_ahash = _hamming(a.ahash, b.ahash)
    min_d = min(d_direct, d_mirror, d_crop)
    corr = _dot_clamped(a.struct_grid, b.struct_grid)
    color_cos = _cosine(a.color_hist, b.color_hist)
    luma_delta = abs(a.mean_luminance - b.mean_luminance)

    if d_direct == 0 and d_ahash == 0 and corr >= 0.995:
        return SimilarityResult(
            classification="exact_duplicate",
            confidence=0.99,
            min_dhash_distance=0,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="identical_perceptual_structure",
            reason="Perceptual hashes and 16x16 structure are virtually identical.",
        )
    if d_direct <= DHASH_NEAR_DUP_MAX and (corr >= 0.78 or d_ahash <= AHASH_NEAR_DUP_MAX):
        return SimilarityResult(
            classification="near_duplicate",
            confidence=0.94,
            min_dhash_distance=d_direct,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="dhash_and_structure",
            reason=f"Direct dHash distance {d_direct}/64 with structural correlation {corr:.2f}.",
        )
    if d_mirror <= DHASH_NEAR_DUP_MAX:
        return SimilarityResult(
            classification="near_duplicate",
            confidence=0.91,
            min_dhash_distance=d_mirror,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="mirrored_dhash",
            reason=f"Horizontally mirrored dHash distance {d_mirror}/64.",
        )
    if d_crop <= CROP_DHASH_NEAR_DUP_MAX and color_cos >= 0.85:
        return SimilarityResult(
            classification="near_duplicate",
            confidence=0.87,
            min_dhash_distance=d_crop,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="crop_resistant_dhash",
            reason=(
                f"Crop-resistant dHash distance {d_crop}/64 with color similarity {color_cos:.2f}."
            ),
        )
    if corr >= STRUCT_CORR_NEAR_DUP_MIN and color_cos >= COLOR_COSINE_NEAR_DUP_MIN:
        return SimilarityResult(
            classification="near_duplicate",
            confidence=0.85,
            min_dhash_distance=min_d,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="normalized_structural_color",
            reason=(
                f"Structural correlation {corr:.2f} and color cosine {color_cos:.2f} "
                "indicate a re-graded or resized copy."
            ),
        )
    if color_cos >= ENV_COLOR_COSINE_MIN and luma_delta <= ENV_LUMA_DELTA_MAX and corr >= 0.45:
        penalty = round(min(0.22, 0.10 + 0.12 * max(0.0, corr - 0.45)), 3)
        return SimilarityResult(
            classification="similar_environment",
            confidence=0.62,
            min_dhash_distance=min_d,
            structural_correlation=round(corr, 4),
            color_cosine=round(color_cos, 4),
            matched_method="palette_and_tone_cluster",
            diversity_penalty=penalty,
            reason=(
                f"Different composition, similar color palette ({color_cos:.2f}) and "
                f"brightness (Δ{luma_delta:.1f}); applying soft diversity penalty {penalty:.2f}."
            ),
        )
    return SimilarityResult(
        classification="distinct",
        confidence=0.80,
        min_dhash_distance=min_d,
        structural_correlation=round(corr, 4),
        color_cosine=round(color_cos, 4),
        matched_method="multi_signal_comparison",
        reason="Distinct visual structure and palette.",
    )


def compare_fingerprints(a: VisualFingerprint, b: VisualFingerprint) -> SimilarityResult:
    """Compare two photos, two videos, or a photo against sampled frames of a video."""
    descs_a = a.frame_descriptors or (a.primary,)
    descs_b = b.frame_descriptors or (b.primary,)
    if len(descs_a) == 1 and len(descs_b) == 1:
        return compare_descriptors(descs_a[0], descs_b[0])

    best: SimilarityResult | None = None
    strong_matches = 0
    strict_single = False
    for da in descs_a:
        frame_best: SimilarityResult | None = None
        for db in descs_b:
            res = compare_descriptors(da, db)
            if frame_best is None or _rank_match(res) > _rank_match(frame_best):
                frame_best = res
        if frame_best is not None:
            if frame_best.classification in {"exact_duplicate", "near_duplicate"}:
                strong_matches += 1
                if frame_best.min_dhash_distance <= VIDEO_SINGLE_FRAME_STRICT_DHASH:
                    strict_single = True
            if best is None or _rank_match(frame_best) > _rank_match(best):
                best = frame_best
    assert best is not None
    # Photo vs video (e.g. photo animated or frame grabbed from video): single strong match blocks.
    if a.media_kind != b.media_kind:
        if strong_matches >= 1 and best.classification in {"exact_duplicate", "near_duplicate"}:
            return SimilarityResult(
                classification="near_duplicate",
                confidence=best.confidence,
                min_dhash_distance=best.min_dhash_distance,
                structural_correlation=best.structural_correlation,
                color_cosine=best.color_cosine,
                matched_method=f"cross_media_{best.matched_method}",
                matched_frames=strong_matches,
                reason=f"Cross-media frame match ({best.reason})",
            )
    elif strong_matches >= VIDEO_FRAME_MATCH_MIN or strict_single:
        classification: MatchClassification = (
            "exact_duplicate"
            if strong_matches >= max(2, min(len(descs_a), len(descs_b)) - 1)
            and best.classification == "exact_duplicate"
            else "near_duplicate"
        )
        return SimilarityResult(
            classification=classification,
            confidence=min(0.99, best.confidence + 0.02 * max(0, strong_matches - 1)),
            min_dhash_distance=best.min_dhash_distance,
            structural_correlation=best.structural_correlation,
            color_cosine=best.color_cosine,
            matched_method=f"video_{best.matched_method}",
            matched_frames=strong_matches,
            reason=(f"{strong_matches} sampled frame(s) matched closely ({best.reason})"),
        )
    if best.classification in {"exact_duplicate", "near_duplicate"}:
        # Single weak video-vs-video frame match -> soft environment similarity, not hard block.
        return SimilarityResult(
            classification="similar_environment",
            confidence=0.55,
            min_dhash_distance=best.min_dhash_distance,
            structural_correlation=best.structural_correlation,
            color_cosine=best.color_cosine,
            matched_method="single_frame_weak_overlap",
            matched_frames=strong_matches,
            diversity_penalty=0.18,
            reason="One sampled frame overlapped loosely; treated as similar environment.",
        )
    return SimilarityResult(
        classification=best.classification,
        confidence=best.confidence,
        min_dhash_distance=best.min_dhash_distance,
        structural_correlation=best.structural_correlation,
        color_cosine=best.color_cosine,
        matched_method=best.matched_method,
        matched_frames=strong_matches,
        diversity_penalty=best.diversity_penalty,
        reason=best.reason,
    )


def analyze_visual_properties(image: Image.Image) -> VisualProperties:
    """Measure pixel-level brightness, warmth, clutter and quiet zones for treatment planning."""
    rgb_img = ImageOps.exif_transpose(image).convert("RGB")
    orig_w, orig_h = rgb_img.size
    sample = rgb_img.copy()
    sample.thumbnail((270, 480), Image.Resampling.BILINEAR)
    arr = np.asarray(sample, dtype=np.float32) / 255.0
    luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
    mean_luma = float(np.mean(luma))
    std_luma = float(np.std(luma))
    shadow_frac = float(np.mean(luma < 0.22))
    highlight_frac = float(np.mean(luma > 0.80))

    max_c = np.max(arr, axis=2)
    min_c = np.min(arr, axis=2)
    sat = np.where(max_c > 1e-4, (max_c - min_c) / np.maximum(max_c, 1e-4), 0.0)
    mean_sat = float(np.mean(sat))
    warmth = float(np.mean(arr[:, :, 0] - arr[:, :, 2]))

    # Simple gradient-magnitude edge energy per horizontal band.
    gx = np.abs(np.diff(luma, axis=1, prepend=luma[:, :1]))
    gy = np.abs(np.diff(luma, axis=0, prepend=luma[:1, :]))
    edges = gx + gy
    h = edges.shape[0]
    t_end = max(1, h // 3)
    m_end = max(t_end + 1, (2 * h) // 3)
    e_top = float(np.mean(edges[:t_end]))
    e_mid = float(np.mean(edges[t_end:m_end]))
    e_bot = float(np.mean(edges[m_end:]))
    e_all = float(np.mean(edges))
    zone_map: dict[Literal["top", "middle", "bottom"], float] = {
        "top": e_top,
        "middle": e_mid,
        "bottom": e_bot,
    }
    quietest: Literal["top", "middle", "bottom"] = min(zone_map, key=lambda k: zone_map[k])
    v_grad = float(np.mean(luma[m_end:]) - np.mean(luma[:t_end]))

    if mean_luma < 0.30:
        bucket = "dark_moody"
    elif warmth > 0.10 and mean_luma >= 0.45:
        bucket = "warm_golden"
    elif warmth < -0.04:
        bucket = "cool_atmospheric"
    elif mean_luma > 0.65:
        bucket = "bright_airy"
    else:
        bucket = "balanced_natural"

    return VisualProperties(
        width=orig_w,
        height=orig_h,
        mean_luminance=round(mean_luma, 4),
        luminance_std=round(std_luma, 4),
        shadow_fraction=round(shadow_frac, 4),
        highlight_fraction=round(highlight_frac, 4),
        mean_saturation=round(mean_sat, 4),
        warmth_index=round(warmth, 4),
        edge_clutter_overall=round(e_all, 4),
        edge_clutter_top=round(e_top, 4),
        edge_clutter_middle=round(e_mid, 4),
        edge_clutter_bottom=round(e_bot, 4),
        quietest_zone=quietest,
        vertical_luma_gradient=round(v_grad, 4),
        dominant_mood_bucket=bucket,
    )


def analyze_video_properties(
    path: Path, *, duration_seconds: float | None = None, tools: MediaTools | None = None
) -> tuple[VisualProperties, float]:
    """Analyze a representative mid-frame plus measured temporal motion intensity."""
    media_tools = tools or resolve_media_tools()
    dur = (
        duration_seconds
        if duration_seconds and duration_seconds > 0
        else _probe_duration(path, media_tools)
    )
    frames: list[Image.Image] = []
    for frac in (0.25, 0.5, 0.75):
        frame = _extract_frame(path, max(0.0, dur * frac), media_tools)
        if frame is not None:
            frames.append(frame)
    if not frames:
        raise MediaToolError(f"Could not extract frame from video {path.name}.")
    mid = frames[len(frames) // 2]
    return analyze_visual_properties(mid), _measure_motion(frames)


def _dhash(gray: Image.Image) -> str:
    small = gray.resize((9, 8), Image.Resampling.LANCZOS)
    pixels = np.asarray(small, dtype=np.int16)
    diff = pixels[:, 1:] > pixels[:, :-1]
    bits = 0
    for index, bit in enumerate(diff.flatten()):
        if bit:
            bits |= 1 << index
    return f"{bits:016x}"


def _ahash(gray: Image.Image) -> str:
    small = gray.resize((8, 8), Image.Resampling.LANCZOS)
    pixels = np.asarray(small, dtype=np.float32).flatten()
    avg = float(np.mean(pixels))
    bits = 0
    for index, px in enumerate(pixels):
        if px >= avg:
            bits |= 1 << index
    return f"{bits:016x}"


def _center_crop_fraction(gray: Image.Image, fraction: float) -> Image.Image:
    w, h = gray.size
    nw = max(8, round(w * fraction))
    nh = max(8, round(h * fraction))
    left = (w - nw) // 2
    top = (h - nh) // 2
    return gray.crop((left, top, left + nw, top + nh))


def _normalized_struct_grid(gray: Image.Image, size: int = 16) -> tuple[float, ...]:
    small = gray.resize((size, size), Image.Resampling.BOX)
    vec = np.asarray(small, dtype=np.float32).flatten()
    vec = vec - float(np.mean(vec))
    norm = float(np.linalg.norm(vec))
    if norm > 1e-6:
        vec = vec / norm
    return tuple(round(float(v), 4) for v in vec)


def _rgb_histogram(rgb: Image.Image, bins: int = 8) -> tuple[float, ...]:
    small = rgb.resize((128, 128), Image.Resampling.BILINEAR)
    arr = np.asarray(small, dtype=np.uint8)
    parts: list[np.ndarray] = []
    for ch in range(3):
        hist, _ = np.histogram(arr[:, :, ch], bins=bins, range=(0, 256))
        parts.append(hist.astype(np.float32))
    full = np.concatenate(parts)
    norm = float(np.linalg.norm(full))
    if norm > 1e-6:
        full = full / norm
    return tuple(round(float(v), 4) for v in full)


def _hamming(h1: str, h2: str) -> int:
    try:
        return (int(h1, 16) ^ int(h2, 16)).bit_count()
    except (TypeError, ValueError):
        return 64


def _dot_clamped(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    val = sum(x * y for x, y in zip(a, b, strict=True))
    return max(-1.0, min(1.0, val))


def _cosine(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return max(0.0, min(1.0, dot / (na * nb)))


def _rank_match(result: SimilarityResult) -> tuple[int, float, int]:
    order = {
        "distinct": 0,
        "similar_environment": 1,
        "near_duplicate": 2,
        "exact_duplicate": 3,
    }[result.classification]
    return (order, result.confidence, -result.min_dhash_distance)


def _probe_duration(path: Path, tools: MediaTools) -> float:
    cmd = [
        str(tools.ffprobe),
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(path),
    ]
    res = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20
    )
    if res.returncode:
        return 0.0
    try:
        return max(0.0, float(res.stdout.strip()))
    except ValueError:
        return 0.0


def _extract_frame(path: Path, timestamp: float, tools: MediaTools) -> Image.Image | None:
    cmd = [
        str(tools.ffmpeg),
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-ss",
        f"{timestamp:.3f}",
        "-i",
        str(path),
        "-frames:v",
        "1",
        "-vf",
        "scale=360:-2",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode or not res.stdout:
        return None
    try:
        with Image.open(io.BytesIO(res.stdout)) as img:
            return img.convert("RGB").copy()
    except OSError:
        return None


def _measure_motion(frames: list[Image.Image]) -> float:
    if len(frames) < 2:
        return 0.0
    diffs: list[float] = []
    for prev, curr in zip(frames, frames[1:], strict=False):
        a = np.asarray(prev.convert("L").resize((160, 90)), dtype=np.float32)
        b = np.asarray(curr.convert("L").resize((160, 90)), dtype=np.float32)
        diffs.append(float(np.mean(np.abs(a - b))) / 255.0)
    return sum(diffs) / len(diffs)
