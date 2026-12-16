"""Photo inspection, orientation/color handling, cropping and optional grading."""

from __future__ import annotations

import io
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageCms, ImageEnhance, ImageFilter, ImageOps, UnidentifiedImageError

from reelstudio.rendering.spec import (
    ColorGradeSpec,
    CropSpec,
    EffectsSpec,
    MotionSpec,
    ReelRenderSpec,
)

SUPPORTED_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_INPUT_BYTES = 100 * 1024 * 1024
MAX_INPUT_PIXELS = 60_000_000


class ImagePreparationError(RuntimeError):
    """Raised when a source photograph cannot be safely prepared."""


@dataclass(frozen=True)
class PhotoMetadata:
    path: str
    format: str
    source_width: int
    source_height: int
    oriented_width: int
    oriented_height: int
    source_file_size: int
    source_mode: str
    had_transparency: bool
    had_icc_profile: bool
    exif_orientation: int | None
    mean_luminance: float
    mean_rgb: tuple[float, float, float]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class PreparedPhoto:
    image: Image.Image
    metadata: PhotoMetadata
    crop_rectangle: tuple[int, int, int, int]
    protected_regions_in_crop: tuple[tuple[float, float, float, float], ...]
    crop_resolution: tuple[int, int]
    source_pixels_per_output_pixel: tuple[float, float]
    effective_motion_resolution_ratio: float


def inspect_photo(path: Path) -> PhotoMetadata:
    """Validate an image and return orientation-corrected metadata and inexpensive stats."""
    image, original_size, original_mode, had_alpha, has_icc, orientation, warnings_list = (
        _open_photo(path)
    )
    rgb = np.asarray(image, dtype=np.uint8)
    luminance = rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722
    return PhotoMetadata(
        path=str(path),
        format=_detect_format(path),
        source_width=original_size[0],
        source_height=original_size[1],
        oriented_width=image.width,
        oriented_height=image.height,
        source_file_size=path.stat().st_size,
        source_mode=original_mode,
        had_transparency=had_alpha,
        had_icc_profile=has_icc,
        exif_orientation=orientation,
        mean_luminance=round(float(np.mean(luminance)), 2),
        mean_rgb=tuple(round(float(value), 2) for value in np.mean(rgb, axis=(0, 1))),
        warnings=tuple(warnings_list),
    )


def prepare_photo(spec: ReelRenderSpec) -> PreparedPhoto:
    """Load a source, apply orientation/color handling, crop without distortion and grade it."""
    photo, original_size, original_mode, had_alpha, has_icc, orientation, notices = _open_photo(
        spec.source, background_color=spec.background_color
    )
    source_width, source_height = photo.size
    roi, roi_origin = _roi(photo, spec.crop)
    roi_width, roi_height = roi.size
    crop_width, crop_height = _crop_dimensions(roi_width, roi_height, spec.width / spec.height)
    desired_x, desired_y = _desired_origin(
        spec.crop, roi_width, roi_height, crop_width, crop_height
    )
    protected_local = _protected_local(spec.crop, roi_origin, roi_width, roi_height)
    left_range, top_range = _allowed_origins(
        roi_width, roi_height, crop_width, crop_height, protected_local
    )
    left = _clamp(desired_x, *left_range)
    top = _clamp(desired_y, *top_range)
    crop_right, crop_bottom = left + crop_width, top + crop_height
    for index, (pl, pt, pr, pb) in enumerate(protected_local):
        if not (left <= pl and top <= pt and crop_right >= pr and crop_bottom >= pb):
            raise ImagePreparationError(
                f"Protected region {index} cannot fit inside the chosen crop."
            )
    cropped = roi.crop((left, top, crop_right, crop_bottom))
    global_rectangle = (
        roi_origin[0] + left,
        roi_origin[1] + top,
        roi_origin[0] + crop_right,
        roi_origin[1] + crop_bottom,
    )
    local_protected = tuple(
        (
            (pl - left) / crop_width,
            (pt - top) / crop_height,
            (pr - left) / crop_width,
            (pb - top) / crop_height,
        )
        for pl, pt, pr, pb in protected_local
    )
    ratio_x = crop_width / spec.width
    ratio_y = crop_height / spec.height
    motion_scale = max(spec.motion.start_scale, spec.motion.end_scale)
    effective_ratio = min(ratio_x, ratio_y) / motion_scale
    if effective_ratio < 1.0:
        notices.append(
            f"Effective crop resolution is {effective_ratio:.3f} source pixels per output pixel "
            f"at maximum motion scale {motion_scale:.3f}; upscaling may soften detail."
        )
    if (
        spec.minimum_crop_resolution_ratio is not None
        and effective_ratio < spec.minimum_crop_resolution_ratio
    ):
        raise ImagePreparationError(
            f"Effective crop resolution ratio {effective_ratio:.3f} is below the configured "
            f"minimum {spec.minimum_crop_resolution_ratio:.3f}."
        )
    photo = cropped.resize((spec.width, spec.height), Image.Resampling.LANCZOS)
    photo = apply_photo_processing(photo, spec.grade, spec.effects)
    rgb = np.asarray(photo, dtype=np.uint8)
    luminance = rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722
    metadata = PhotoMetadata(
        path=str(spec.source),
        format=_detect_format(spec.source),
        source_width=original_size[0],
        source_height=original_size[1],
        oriented_width=source_width,
        oriented_height=source_height,
        source_file_size=spec.source.stat().st_size,
        source_mode=original_mode,
        had_transparency=had_alpha,
        had_icc_profile=has_icc,
        exif_orientation=orientation,
        mean_luminance=round(float(np.mean(luminance)), 2),
        mean_rgb=tuple(round(float(value), 2) for value in np.mean(rgb, axis=(0, 1))),
        warnings=tuple(notices),
    )
    return PreparedPhoto(
        photo,
        metadata,
        global_rectangle,
        local_protected,
        (crop_width, crop_height),
        (ratio_x, ratio_y),
        effective_ratio,
    )


def prepare_background_frame(
    prepared: PreparedPhoto,
    motion: MotionSpec,
    frame_index: int,
    frame_count: int,
) -> Image.Image:
    """Create one background-only animation frame, preserving protected rectangles."""
    if motion.mode == "static" or frame_count <= 1:
        return prepared.image.copy()
    amount = frame_index / (frame_count - 1)
    if motion.easing == "ease_in_out":
        amount = 0.5 - 0.5 * math.cos(math.pi * amount)
    scale = motion.start_scale + (motion.end_scale - motion.start_scale) * amount
    focal_x = motion.start_focal[0] + (motion.end_focal[0] - motion.start_focal[0]) * amount
    focal_y = motion.start_focal[1] + (motion.end_focal[1] - motion.start_focal[1]) * amount
    width, height = prepared.image.size
    scaled_width, scaled_height = round(width * scale), round(height * scale)
    scaled = prepared.image.resize((scaled_width, scaled_height), Image.Resampling.LANCZOS)
    extra_x, extra_y = scaled_width - width, scaled_height - height
    left, top = round(extra_x * focal_x), round(extra_y * focal_y)
    for index, (pl, pt, pr, pb) in enumerate(prepared.protected_regions_in_crop):
        region_left = pl * scaled_width
        region_top = pt * scaled_height
        region_right = pr * scaled_width
        region_bottom = pb * scaled_height
        if not (
            left <= region_left
            and top <= region_top
            and left + width >= region_right
            and top + height >= region_bottom
        ):
            raise ImagePreparationError(
                f"Motion path would crop protected region {index} at frame {frame_index}."
            )
    return scaled.crop((left, top, left + width, top + height))


def apply_photo_processing(
    image: Image.Image,
    grade: ColorGradeSpec,
    effects: EffectsSpec,
) -> Image.Image:
    """Apply optional low-cost color treatment and effects before typography composition."""
    result = image.convert("RGB")
    if grade.brightness != 1.0:
        result = ImageEnhance.Brightness(result).enhance(grade.brightness)
    if grade.exposure:
        result = ImageEnhance.Brightness(result).enhance(2**grade.exposure)
    if grade.contrast != 1.0:
        result = ImageEnhance.Contrast(result).enhance(grade.contrast)
    if grade.saturation != 1.0:
        result = ImageEnhance.Color(result).enhance(grade.saturation)
    if grade.gamma != 1.0 or grade.warmth or grade.highlights or grade.shadows:
        pixels = np.asarray(result, dtype=np.float32) / 255.0
        if grade.gamma != 1.0:
            np.power(np.clip(pixels, 0, 1), 1.0 / grade.gamma, out=pixels)
        if grade.warmth:
            pixels[:, :, 0] += grade.warmth * 0.055
            pixels[:, :, 2] -= grade.warmth * 0.055
        luminance = np.mean(pixels, axis=2, keepdims=True)
        if grade.highlights:
            mask = np.clip((luminance - 0.45) / 0.55, 0, 1)
            pixels += grade.highlights * 0.12 * mask
        if grade.shadows:
            mask = np.clip((0.55 - luminance) / 0.55, 0, 1)
            pixels += grade.shadows * 0.12 * mask
        result = Image.fromarray(np.uint8(np.clip(pixels * 255, 0, 255)), "RGB")
    if effects.softening:
        softened = result.filter(ImageFilter.GaussianBlur(effects.softening))
        result = Image.blend(result, softened, min(0.5, effects.softening / 4))
    if effects.overlay_color and effects.overlay_opacity:
        tint = Image.new("RGB", result.size, effects.overlay_color)
        result = Image.blend(result, tint, effects.overlay_opacity)
    if effects.vignette:
        result = _vignette(result, effects.vignette)
    if effects.grain:
        result = _grain(result, effects.grain, seed=11)
    return result


def _open_photo(
    path: Path,
    *,
    background_color: str = "#101820",
) -> tuple[Image.Image, tuple[int, int], str, bool, bool, int | None, list[str]]:
    notices: list[str] = []
    if not path.is_file():
        raise ImagePreparationError(f"Source photograph does not exist: {path}")
    try:
        file_size = path.stat().st_size
        if file_size <= 0 or file_size > MAX_INPUT_BYTES:
            raise ImagePreparationError(
                f"Source file must be non-empty and at most {MAX_INPUT_BYTES // (1024 * 1024)} MiB."
            )
        with Image.open(path) as probe:
            image_format = probe.format
            if image_format not in SUPPORTED_FORMATS:
                raise ImagePreparationError(
                    f"Unsupported image format {image_format!r}; use JPEG, PNG or WebP."
                )
            original_size = probe.size
            original_mode = probe.mode
            if min(original_size) < 1 or original_size[0] * original_size[1] > MAX_INPUT_PIXELS:
                raise ImagePreparationError(
                    f"Image dimensions exceed the {MAX_INPUT_PIXELS:,}-pixel safety limit."
                )
            has_icc = bool(probe.info.get("icc_profile"))
            has_alpha = "A" in probe.getbands() or "transparency" in probe.info
            probe.verify()
        with Image.open(path) as probe:
            orientation = probe.getexif().get(274)
        with Image.open(path) as source:
            source.load()
            oriented = ImageOps.exif_transpose(source)
            if has_alpha:
                rgba = oriented.convert("RGBA")
                base = Image.new("RGBA", rgba.size, background_color)
                oriented = Image.alpha_composite(base, rgba).convert("RGB")
            else:
                oriented = oriented.convert("RGB")
            icc_profile = source.info.get("icc_profile")
            if icc_profile:
                try:
                    input_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_profile))
                    output_profile = ImageCms.createProfile("sRGB")
                    oriented = ImageCms.profileToProfile(
                        oriented,
                        input_profile,
                        output_profile,
                        outputMode="RGB",
                        renderingIntent=ImageCms.Intent.PERCEPTUAL,
                    )
                except (ImageCms.PyCMSError, OSError):
                    notices.append(
                        "Embedded color profile could not be converted; "
                        "Pillow RGB conversion was used."
                    )
            return oriented, original_size, original_mode, has_alpha, has_icc, orientation, notices
    except ImagePreparationError:
        raise
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ImagePreparationError(f"Could not decode source photograph: {exc}") from exc


def _detect_format(path: Path) -> str:
    try:
        with Image.open(path) as image:
            return image.format or path.suffix.lstrip(".").upper()
    except OSError:
        return path.suffix.lstrip(".").upper()


def _roi(image: Image.Image, spec: CropSpec) -> tuple[Image.Image, tuple[int, int]]:
    if spec.crop_box is None:
        return image, (0, 0)
    width, height = image.size
    left, top, right, bottom = spec.crop_box
    rectangle = (
        round(left * width),
        round(top * height),
        round(right * width),
        round(bottom * height),
    )
    roi = image.crop(rectangle)
    return roi, (rectangle[0], rectangle[1])


def _crop_dimensions(width: int, height: int, target_ratio: float) -> tuple[int, int]:
    if width / height > target_ratio:
        return round(height * target_ratio), height
    return width, round(width / target_ratio)


def _desired_origin(
    crop: CropSpec,
    width: int,
    height: int,
    crop_width: int,
    crop_height: int,
) -> tuple[float, float]:
    max_x, max_y = width - crop_width, height - crop_height
    if crop.focal_point is not None and crop.strategy == "focal":
        return (
            crop.focal_point[0] * width - crop_width / 2,
            crop.focal_point[1] * height - crop_height / 2,
        )
    anchors = {
        "center": (0.5, 0.5),
        "top": (0.5, 0.0),
        "bottom": (0.5, 1.0),
        "left": (0.0, 0.5),
        "right": (1.0, 0.5),
        "top_left": (0.0, 0.0),
        "top_right": (1.0, 0.0),
        "bottom_left": (0.0, 1.0),
        "bottom_right": (1.0, 1.0),
    }
    ax, ay = anchors[crop.anchor]
    return max_x * ax, max_y * ay


def _protected_local(
    crop: CropSpec,
    roi_origin: tuple[int, int],
    roi_width: int,
    roi_height: int,
) -> tuple[tuple[float, float, float, float], ...]:
    if not crop.protected_regions:
        return ()
    source_width = roi_width / (crop.crop_box[2] - crop.crop_box[0]) if crop.crop_box else roi_width
    source_height = (
        roi_height / (crop.crop_box[3] - crop.crop_box[1]) if crop.crop_box else roi_height
    )
    regions = []
    for region in crop.protected_regions:
        left, top, right, bottom = region
        absolute = (
            left * source_width,
            top * source_height,
            right * source_width,
            bottom * source_height,
        )
        local = (
            absolute[0] - roi_origin[0],
            absolute[1] - roi_origin[1],
            absolute[2] - roi_origin[0],
            absolute[3] - roi_origin[1],
        )
        if local[0] < 0 or local[1] < 0 or local[2] > roi_width or local[3] > roi_height:
            raise ImagePreparationError("A protected region lies outside the explicit crop box.")
        regions.append(local)
    return tuple(regions)


def _allowed_origins(
    width: int,
    height: int,
    crop_width: int,
    crop_height: int,
    protected: tuple[tuple[float, float, float, float], ...],
) -> tuple[tuple[float, float], tuple[float, float]]:
    min_x, min_y, max_x, max_y = 0.0, 0.0, float(width - crop_width), float(height - crop_height)
    for left, top, right, bottom in protected:
        min_x = max(min_x, right - crop_width)
        max_x = min(max_x, left)
        min_y = max(min_y, bottom - crop_height)
        max_y = min(max_y, top)
    if min_x > max_x or min_y > max_y:
        raise ImagePreparationError("Crop dimensions cannot retain every protected region.")
    return (min_x, max_x), (min_y, max_y)


def _clamp(value: float, low: float, high: float) -> int:
    return round(min(high, max(low, value)))


def _vignette(image: Image.Image, strength: float) -> Image.Image:
    width, height = image.size
    x = np.linspace(-1, 1, width, dtype=np.float32)[None, :]
    y = np.linspace(-1, 1, height, dtype=np.float32)[:, None]
    radius = np.sqrt(x * x + y * y)
    mask = np.clip(1.0 - strength * np.maximum(radius - 0.25, 0) ** 1.5, 0.45, 1.0)
    pixels = np.asarray(image, dtype=np.float32)
    return Image.fromarray(np.uint8(np.clip(pixels * mask[:, :, None], 0, 255)), "RGB")


def _grain(image: Image.Image, strength: float, *, seed: int) -> Image.Image:
    pixels = np.asarray(image, dtype=np.float32)
    noise = np.random.default_rng(seed).normal(0, 255 * strength, pixels.shape[:2])
    pixels += noise[:, :, None]
    return Image.fromarray(np.uint8(np.clip(pixels, 0, 255)), "RGB")


def spec_summary(spec: ReelRenderSpec) -> dict[str, object]:
    """Return the serializable, privacy-conscious portion useful for local diagnostics."""
    return asdict(spec)
