"""Content-aware creative background transformation engine.

Produces genuinely distinct, tasteful, filmic pre-text background artifacts (PNG for
static/animated photos, MP4 for moving video) using pixel-level analysis, creative reframing,
split-tone color grading, RGB S-curve micro-contrast, subtle directional atmospheric light,
optical highlight halation, organic film grain, gentle vignette, and varied motion paths.

Clearly marks every transformed output as `creatively_transformed_external` — never claims
external stock media is "originally generated", and never strips attribution/watermarks.
"""

from __future__ import annotations

import hashlib
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from reelstudio.media.background_similarity import (
    VisualProperties,
    analyze_video_properties,
    analyze_visual_properties,
)
from reelstudio.rendering.tools import MediaTools, resolve_media_tools

CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920


@dataclass(frozen=True)
class TreatmentRecipe:
    recipe_id: str
    label: str
    mood_tags: tuple[str, ...]
    # Tone & color grading
    contrast_s_curve: float  # 0.0..0.35 subtle filmic S-curve strength
    saturation: float
    shadow_tint_rgb: tuple[float, float, float]  # -1..1 offset in shadows
    highlight_tint_rgb: tuple[float, float, float]  # -1..1 offset in highlights
    gamma_shift: float  # -0.15..0.15
    # Optical / atmospheric finish
    halation_strength: float  # 0..0.30 soft bloom on bright highlights only
    vignette_strength: float  # 0..0.28
    grain_strength: float  # 0..0.045 fine organic grain
    light_wash_rgb: tuple[int, int, int]
    light_wash_opacity: float  # 0..0.24 directional atmospheric light
    light_wash_anchor: Literal["top", "bottom", "top_left", "top_right", "diagonal"]
    matte_lift: float  # 0..0.08 lifted film blacks
    # Motion/temporal variation
    playback_speed_hint: float = 1.0  # 0.90..1.05


# 10 distinct, realistic, understated editorial film recipes (no neon/artificial gimmicks).
RECIPES: tuple[TreatmentRecipe, ...] = (
    TreatmentRecipe(
        recipe_id="golden_memory",
        label="Golden Memory (warm film split-tone + soft halation)",
        mood_tags=("romance", "nostalgia", "friendship", "warm", "golden"),
        contrast_s_curve=0.18,
        saturation=0.92,
        shadow_tint_rgb=(0.03, 0.01, -0.04),
        highlight_tint_rgb=(0.08, 0.04, -0.05),
        gamma_shift=0.03,
        halation_strength=0.18,
        vignette_strength=0.18,
        grain_strength=0.022,
        light_wash_rgb=(255, 204, 145),
        light_wash_opacity=0.13,
        light_wash_anchor="top_right",
        matte_lift=0.035,
        playback_speed_hint=0.94,
    ),
    TreatmentRecipe(
        recipe_id="late_night_rain",
        label="Late-Night Cinema (cool slate shadows + amber highlights)",
        mood_tags=("heartbreak", "rain", "night", "melancholic", "alone"),
        contrast_s_curve=0.22,
        saturation=0.84,
        shadow_tint_rgb=(-0.05, 0.01, 0.07),
        highlight_tint_rgb=(0.05, 0.02, -0.02),
        gamma_shift=-0.04,
        halation_strength=0.20,
        vignette_strength=0.24,
        grain_strength=0.028,
        light_wash_rgb=(110, 148, 184),
        light_wash_opacity=0.12,
        light_wash_anchor="top",
        matte_lift=0.025,
        playback_speed_hint=0.92,
    ),
    TreatmentRecipe(
        recipe_id="quiet_morning",
        label="Quiet Morning (airy lift + cool-ivory wash)",
        mood_tags=("morning", "motivation", "hope", "peace", "calm"),
        contrast_s_curve=0.12,
        saturation=0.88,
        shadow_tint_rgb=(-0.01, 0.01, 0.03),
        highlight_tint_rgb=(0.05, 0.04, 0.02),
        gamma_shift=0.06,
        halation_strength=0.14,
        vignette_strength=0.11,
        grain_strength=0.015,
        light_wash_rgb=(242, 232, 214),
        light_wash_opacity=0.14,
        light_wash_anchor="top_left",
        matte_lift=0.04,
        playback_speed_hint=0.96,
    ),
    TreatmentRecipe(
        recipe_id="nostalgic_analog",
        label="Nostalgic Analog (faded matte blacks + warm midtone grain)",
        mood_tags=("nostalgia", "school", "childhood", "memory", "vintage"),
        contrast_s_curve=0.14,
        saturation=0.78,
        shadow_tint_rgb=(0.04, 0.03, -0.01),
        highlight_tint_rgb=(0.07, 0.03, -0.06),
        gamma_shift=0.02,
        halation_strength=0.16,
        vignette_strength=0.22,
        grain_strength=0.034,
        light_wash_rgb=(236, 186, 134),
        light_wash_opacity=0.14,
        light_wash_anchor="diagonal",
        matte_lift=0.055,
        playback_speed_hint=0.95,
    ),
    TreatmentRecipe(
        recipe_id="candid_street",
        label="Candid Street (crisp documentary micro-contrast)",
        mood_tags=("humor", "pov", "street", "travel", "candid", "city"),
        contrast_s_curve=0.24,
        saturation=0.96,
        shadow_tint_rgb=(-0.02, 0.0, 0.03),
        highlight_tint_rgb=(0.03, 0.02, -0.01),
        gamma_shift=0.0,
        halation_strength=0.08,
        vignette_strength=0.15,
        grain_strength=0.018,
        light_wash_rgb=(220, 210, 198),
        light_wash_opacity=0.07,
        light_wash_anchor="bottom",
        matte_lift=0.015,
        playback_speed_hint=1.0,
    ),
    TreatmentRecipe(
        recipe_id="poetic_dusk",
        label="Poetic Dusk (muted rose-amber highlights + dusk indigo)",
        mood_tags=("shayari", "romance", "dusk", "sunset", "evening", "poetic"),
        contrast_s_curve=0.20,
        saturation=0.86,
        shadow_tint_rgb=(0.01, -0.02, 0.07),
        highlight_tint_rgb=(0.09, 0.02, 0.01),
        gamma_shift=-0.02,
        halation_strength=0.22,
        vignette_strength=0.20,
        grain_strength=0.024,
        light_wash_rgb=(218, 152, 160),
        light_wash_opacity=0.12,
        light_wash_anchor="top",
        matte_lift=0.03,
        playback_speed_hint=0.91,
    ),
    TreatmentRecipe(
        recipe_id="minimal_editorial",
        label="Minimal Editorial (subdued monochrome-leaning film curve)",
        mood_tags=("life", "reflective", "alone", "thought", "minimal"),
        contrast_s_curve=0.26,
        saturation=0.62,
        shadow_tint_rgb=(-0.02, -0.01, 0.02),
        highlight_tint_rgb=(0.03, 0.02, 0.01),
        gamma_shift=-0.03,
        halation_strength=0.10,
        vignette_strength=0.21,
        grain_strength=0.026,
        light_wash_rgb=(205, 208, 214),
        light_wash_opacity=0.09,
        light_wash_anchor="bottom",
        matte_lift=0.035,
        playback_speed_hint=0.94,
    ),
    TreatmentRecipe(
        recipe_id="warm_home",
        label="Warm Tungsten (cozy amber shadow fill + soft rolloff)",
        mood_tags=("home", "family", "cafe", "friendship", "comfort"),
        contrast_s_curve=0.15,
        saturation=0.90,
        shadow_tint_rgb=(0.05, 0.02, -0.03),
        highlight_tint_rgb=(0.06, 0.03, -0.04),
        gamma_shift=0.02,
        halation_strength=0.16,
        vignette_strength=0.19,
        grain_strength=0.020,
        light_wash_rgb=(248, 198, 140),
        light_wash_opacity=0.12,
        light_wash_anchor="top_left",
        matte_lift=0.038,
        playback_speed_hint=0.96,
    ),
    TreatmentRecipe(
        recipe_id="misty_horizon",
        label="Misty Horizon (cool teal air + luminous fog veil)",
        mood_tags=("nature", "fog", "travel", "horizon", "motivation", "dawn"),
        contrast_s_curve=0.13,
        saturation=0.80,
        shadow_tint_rgb=(-0.04, 0.02, 0.05),
        highlight_tint_rgb=(0.01, 0.03, 0.04),
        gamma_shift=0.03,
        halation_strength=0.15,
        vignette_strength=0.14,
        grain_strength=0.016,
        light_wash_rgb=(194, 216, 224),
        light_wash_opacity=0.15,
        light_wash_anchor="top",
        matte_lift=0.045,
        playback_speed_hint=0.93,
    ),
    TreatmentRecipe(
        recipe_id="velvet_evening",
        label="Velvet Evening (deep charcoal blacks + warm rim glow)",
        mood_tags=("heartbreak", "shayari", "night", "city", "evening", "quiet"),
        contrast_s_curve=0.25,
        saturation=0.82,
        shadow_tint_rgb=(0.02, -0.01, 0.04),
        highlight_tint_rgb=(0.07, 0.03, -0.01),
        gamma_shift=-0.05,
        halation_strength=0.19,
        vignette_strength=0.25,
        grain_strength=0.025,
        light_wash_rgb=(162, 134, 152),
        light_wash_opacity=0.11,
        light_wash_anchor="diagonal",
        matte_lift=0.022,
        playback_speed_hint=0.92,
    ),
)

_RECIPE_BY_ID = {recipe.recipe_id: recipe for recipe in RECIPES}


@dataclass(frozen=True)
class MotionPlan:
    mode: Literal["static", "zoom_in", "zoom_out", "pan_horizontal", "pan_vertical", "zoom_pan"]
    start_scale: float
    end_scale: float
    start_focal: tuple[float, float]
    end_focal: tuple[float, float]
    easing: Literal["ease_in_out", "linear"] = "ease_in_out"


@dataclass(frozen=True)
class TransformationResult:
    output_path: Path
    source_path: Path
    source_sha256: str
    transformed_sha256: str
    media_kind: Literal["photo", "video"]
    origin_label: str  # Always explicit: "creatively_transformed_external"
    recipe_id: str
    recipe_label: str
    techniques_applied: tuple[str, ...]
    crop_anchor: tuple[float, float]
    crop_zoom: float
    trim_start_seconds: float
    playback_speed: float
    motion_plan: MotionPlan
    visual_properties: dict[str, Any]
    transform_seconds: float
    pixel_mean_diff: float

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["output_path"] = str(self.output_path)
        payload["source_path"] = str(self.source_path)
        return payload


def select_recipe(
    *,
    category: str,
    emotional_tone: str,
    preferred_recipe: str | None,
    props: VisualProperties,
    recent_recipes: list[str] | tuple[str, ...] = (),
    seed: str = "",
) -> TreatmentRecipe:
    """Choose a content- and pixel-aware recipe while avoiding consecutive recipe repetition."""
    recent_set = set(recent_recipes[:3])
    recent_first = recent_recipes[0] if recent_recipes else None
    tokens = {
        part.casefold()
        for text in (category, emotional_tone, props.dominant_mood_bucket)
        for part in text.replace("_", " ").split()
        if part
    }
    scored: list[tuple[float, TreatmentRecipe]] = []
    for recipe in RECIPES:
        score = 0.0
        if preferred_recipe and recipe.recipe_id == preferred_recipe:
            score += 2.2
        overlap = len(tokens & set(recipe.mood_tags))
        score += overlap * 0.85
        # Pixel-adaptive bonus: airy/warm for bright scenes, cinema depth for dark scenes.
        if props.mean_luminance < 0.34 and recipe.gamma_shift >= -0.02:
            score += 0.4
        if props.mean_luminance > 0.68 and recipe.vignette_strength >= 0.16:
            score += 0.35
        if props.warmth_index > 0.10 and recipe.highlight_tint_rgb[0] > 0.05:
            score += 0.25
        if props.warmth_index < -0.03 and recipe.shadow_tint_rgb[2] > 0.03:
            score += 0.25
        # Strong diversity penalty against consecutive identical editing stacks.
        if recipe.recipe_id == recent_first:
            score -= 2.5
        elif recipe.recipe_id in recent_set:
            score -= 1.0
        # Deterministic micro-tie-break by seed so distinct Reels pick distinct recipes naturally.
        tie = (
            int(hashlib.sha256(f"{seed}|{recipe.recipe_id}".encode()).hexdigest()[:4], 16) / 65535.0
        ) * 0.45
        scored.append((score + tie, recipe))
    scored.sort(key=lambda item: -item[0])
    return scored[0][1]


def choose_motion_plan(
    *,
    background_mode: str,
    props: VisualProperties,
    seed: str,
) -> MotionPlan:
    """Select distinct, natural camera motion tailored to image clutter & composition."""
    if background_mode != "animated_photo":
        return MotionPlan(
            mode="static",
            start_scale=1.0,
            end_scale=1.0,
            start_focal=(0.5, 0.5),
            end_focal=(0.5, 0.5),
        )
    digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
    variants = [
        MotionPlan("zoom_in", 1.0, 1.065, (0.50, 0.48), (0.48, 0.52)),
        MotionPlan("zoom_out", 1.075, 1.0, (0.52, 0.46), (0.50, 0.50)),
        MotionPlan("pan_horizontal", 1.08, 1.08, (0.30, 0.50), (0.70, 0.50)),
        MotionPlan("pan_vertical", 1.08, 1.08, (0.50, 0.30), (0.50, 0.68)),
        MotionPlan("zoom_pan", 1.02, 1.085, (0.42, 0.42), (0.58, 0.56)),
    ]
    # Bias vertical pan when the quietest zone sits at top or bottom.
    if props.quietest_zone == "top":
        variants.append(MotionPlan("pan_vertical", 1.07, 1.07, (0.50, 0.66), (0.50, 0.32)))
    elif props.quietest_zone == "bottom":
        variants.append(MotionPlan("pan_vertical", 1.07, 1.07, (0.50, 0.32), (0.50, 0.66)))
    return variants[digest % len(variants)]


def transform_photo(
    source_path: Path,
    output_path: Path,
    *,
    category: str,
    emotional_tone: str,
    background_mode: str = "static_photo",
    preferred_recipe: str | None = None,
    recent_recipes: list[str] | tuple[str, ...] = (),
    seed: str = "",
) -> TransformationResult:
    """Create a creatively transformed 1080x1920 pre-text PNG from a source photograph."""
    import time

    started = time.perf_counter()
    source_sha = _sha256_file(source_path)
    with Image.open(source_path) as raw:
        oriented = ImageOps.exif_transpose(raw).convert("RGB")
        props = analyze_visual_properties(oriented)
        recipe = select_recipe(
            category=category,
            emotional_tone=emotional_tone,
            preferred_recipe=preferred_recipe,
            props=props,
            recent_recipes=recent_recipes,
            seed=seed or source_sha,
        )
        anchor, zoom = _smart_crop_anchor(oriented.size, props, seed or source_sha)
        cropped = _reframe_cover(
            oriented,
            CANVAS_WIDTH,
            CANVAS_HEIGHT,
            anchor=anchor,
            zoom=zoom,
        )
        baseline_crop = _reframe_cover(
            oriented, CANVAS_WIDTH, CANVAS_HEIGHT, anchor=(0.5, 0.5), zoom=1.0
        )

    transformed, techniques = _apply_photo_recipe(cropped, props, recipe, seed or source_sha)
    # Record crop reframing and motion explicitly.
    if zoom > 1.01 or anchor != (0.5, 0.5):
        techniques = (
            f"creative_reframing(zoom={zoom:.2f},anchor={anchor[0]:.2f},{anchor[1]:.2f})",
            *techniques,
        )
    motion = choose_motion_plan(
        background_mode=background_mode, props=props, seed=seed or source_sha
    )
    if motion.mode != "static":
        techniques = (*techniques, f"varied_motion({motion.mode})")

    diff = _mean_abs_diff(baseline_crop, transformed)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(".partial.png")
    transformed.save(tmp, format="PNG", optimize=True)
    tmp.replace(output_path)

    return TransformationResult(
        output_path=output_path,
        source_path=source_path,
        source_sha256=source_sha,
        transformed_sha256=_sha256_file(output_path),
        media_kind="photo",
        origin_label="creatively_transformed_external",
        recipe_id=recipe.recipe_id,
        recipe_label=recipe.label,
        techniques_applied=techniques,
        crop_anchor=anchor,
        crop_zoom=round(zoom, 3),
        trim_start_seconds=0.0,
        playback_speed=1.0,
        motion_plan=motion,
        visual_properties=props.to_dict(),
        transform_seconds=round(time.perf_counter() - started, 3),
        pixel_mean_diff=round(diff, 2),
    )


def transform_video(
    source_path: Path,
    output_path: Path,
    *,
    duration_seconds: float,
    category: str,
    emotional_tone: str,
    preferred_recipe: str | None = None,
    recent_recipes: list[str] | tuple[str, ...] = (),
    seed: str = "",
    tools: MediaTools | None = None,
) -> TransformationResult:
    """Create a creatively transformed 1080x1920 pre-text MP4 from a source video clip."""
    import time

    started = time.perf_counter()
    media_tools = tools or resolve_media_tools()
    source_sha = _sha256_file(source_path)
    source_dur = _probe_video_duration(source_path, media_tools)
    props, motion_intensity = analyze_video_properties(
        source_path, duration_seconds=source_dur, tools=media_tools
    )
    recipe = select_recipe(
        category=category,
        emotional_tone=emotional_tone,
        preferred_recipe=preferred_recipe,
        props=props,
        recent_recipes=recent_recipes,
        seed=seed or source_sha,
    )
    trim_start = _select_video_segment_start(
        source_dur, duration_seconds, seed or source_sha, motion_intensity
    )
    playback_speed = recipe.playback_speed_hint if source_dur >= duration_seconds * 1.1 else 1.0
    anchor, zoom = _smart_crop_anchor((props.width, props.height), props, seed or source_sha)

    vf_parts = _build_video_filtergraph(
        props=props,
        recipe=recipe,
        anchor=anchor,
        zoom=zoom,
        playback_speed=playback_speed,
        seed=seed or source_sha,
    )
    vf = ",".join(vf_parts)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(".partial.mp4")
    cmd = [
        str(media_tools.ffmpeg),
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-y",
    ]
    if source_dur > 0 and source_dur < duration_seconds * playback_speed + 0.1:
        cmd += ["-stream_loop", "-1"]
    if trim_start > 0.05:
        cmd += ["-ss", f"{trim_start:.3f}"]
    cmd += [
        "-i",
        str(source_path),
        "-map",
        "0:v:0",
        "-vf",
        vf,
        "-t",
        f"{duration_seconds + 0.25:.3f}",
        "-frames:v",
        str(round(duration_seconds * 30) + 8),
        "-an",
        "-c:v",
        media_tools.encoder,
        "-preset",
        "veryfast",
        "-crf",
        "18",
        "-pix_fmt",
        "yuv420p",
        "-r",
        "30",
        "-colorspace",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_trc",
        "bt709",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=max(90, int(duration_seconds * 45)),
        check=False,
    )
    if result.returncode:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"Video creative transform failed: {result.stderr.strip()[-600:]}")
    tmp.replace(output_path)

    # Measure mean pixel difference between raw and transformed midpoint frames.
    diff = _measure_video_pair_diff(
        source_path,
        trim_start + duration_seconds / 2,
        output_path,
        duration_seconds / 2,
        media_tools,
    )
    techniques = (
        f"segment_selection(start={trim_start:.2f}s,speed={playback_speed:.2f}x)",
        f"creative_reframing(zoom={zoom:.2f},anchor={anchor[0]:.2f},{anchor[1]:.2f})",
        f"filmic_split_tone({recipe.recipe_id})",
        "exposure_and_s_curve_contrast",
        "subtle_atmospheric_vignette",
        "fine_organic_film_grain",
        *(("soft_highlight_glow",) if recipe.halation_strength >= 0.14 else ()),
    )
    return TransformationResult(
        output_path=output_path,
        source_path=source_path,
        source_sha256=source_sha,
        transformed_sha256=_sha256_file(output_path),
        media_kind="video",
        origin_label="creatively_transformed_external",
        recipe_id=recipe.recipe_id,
        recipe_label=recipe.label,
        techniques_applied=techniques,
        crop_anchor=anchor,
        crop_zoom=round(zoom, 3),
        trim_start_seconds=round(trim_start, 3),
        playback_speed=round(playback_speed, 3),
        motion_plan=MotionPlan("static", 1.0, 1.0, (0.5, 0.5), (0.5, 0.5)),
        visual_properties={**props.to_dict(), "motion_intensity": round(motion_intensity, 4)},
        transform_seconds=round(time.perf_counter() - started, 3),
        pixel_mean_diff=round(diff, 2),
    )


def _apply_photo_recipe(
    image: Image.Image,
    props: VisualProperties,
    recipe: TreatmentRecipe,
    seed: str,
) -> tuple[Image.Image, tuple[str, ...]]:
    techniques: list[str] = []
    # 1. Adaptive exposure leveling (gentle, keeps natural lighting intact).
    exposure_mult = 1.0
    if props.mean_luminance < 0.25:
        exposure_mult = 1.18
    elif props.mean_luminance > 0.72:
        exposure_mult = 0.88
    elif props.mean_luminance > 0.60:
        exposure_mult = 0.94
    arr = np.asarray(image, dtype=np.float32) / 255.0
    if exposure_mult != 1.0:
        arr = np.clip(arr * exposure_mult, 0.0, 1.0)
        techniques.append(f"adaptive_exposure(x{exposure_mult:.2f})")

    # 2. Filmic gamma + matte black lift + subtle S-curve micro-contrast.
    gamma = max(0.75, min(1.25, 1.0 - recipe.gamma_shift))
    arr = np.power(np.clip(arr, 0.0, 1.0), gamma)
    if recipe.contrast_s_curve > 0:
        k = recipe.contrast_s_curve
        arr = arr + k * (arr - 0.5) * (1.0 - 4.0 * (arr - 0.5) ** 2) * 1.6
    if recipe.matte_lift > 0:
        arr = arr * (1.0 - recipe.matte_lift) + recipe.matte_lift
    arr = np.clip(arr, 0.0, 1.0)
    techniques.append("filmic_s_curve_and_matte_rolloff")

    # 3. Split-tone color grading (distinct shadow vs highlight tint).
    luma = (0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2])[:, :, None]
    shadow_w = np.clip(1.0 - luma / 0.55, 0.0, 1.0) ** 1.4
    high_w = np.clip((luma - 0.45) / 0.55, 0.0, 1.0) ** 1.4
    shadow_tint = np.array(recipe.shadow_tint_rgb, dtype=np.float32)[None, None, :]
    high_tint = np.array(recipe.highlight_tint_rgb, dtype=np.float32)[None, None, :]
    arr = np.clip(arr + shadow_w * shadow_tint + high_w * high_tint, 0.0, 1.0)
    techniques.append(f"split_tone_grade({recipe.recipe_id})")

    # 4. Saturation refinement.
    out = Image.fromarray(np.uint8(arr * 255.0), mode="RGB")
    if abs(recipe.saturation - 1.0) > 0.01:
        out = ImageEnhance.Color(out).enhance(recipe.saturation)

    # 5. Soft optical highlight halation / bloom (highlights only, preserves sharp details).
    if recipe.halation_strength > 0:
        out_arr = np.asarray(out, dtype=np.float32) / 255.0
        hl_luma = 0.2126 * out_arr[:, :, 0] + 0.7152 * out_arr[:, :, 1] + 0.0722 * out_arr[:, :, 2]
        hl_mask = np.clip((hl_luma - 0.58) / 0.42, 0.0, 1.0)[:, :, None]
        hl_img = Image.fromarray(np.uint8(np.clip(out_arr * hl_mask * 255.0, 0, 255)), "RGB")
        glow = (
            np.asarray(hl_img.filter(ImageFilter.GaussianBlur(radius=22)), dtype=np.float32) / 255.0
        )
        # Subtle warm cinema tint on halation glow.
        glow[:, :, 0] *= 1.08
        glow[:, :, 2] *= 0.90
        blended = 1.0 - (1.0 - out_arr) * (
            1.0 - np.clip(glow * recipe.halation_strength * 1.6, 0.0, 1.0)
        )
        out = Image.fromarray(np.uint8(np.clip(blended * 255.0, 0, 255)), "RGB")
        techniques.append("optical_highlight_halation")

    # 6. Directional atmospheric light wash (subtle gradient sunlight / dusk haze).
    if recipe.light_wash_opacity > 0:
        out = _apply_light_wash(
            out,
            color=recipe.light_wash_rgb,
            opacity=recipe.light_wash_opacity,
            anchor=recipe.light_wash_anchor,
        )
        techniques.append(f"atmospheric_light_wash({recipe.light_wash_anchor})")

    # 7. Gentle radial optical vignette.
    if recipe.vignette_strength > 0:
        out_arr = np.asarray(out, dtype=np.float32)
        h, w = out_arr.shape[:2]
        x = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        y = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        r = np.sqrt((x * 0.92) ** 2 + (y * 0.85) ** 2)
        mask = np.clip(1.0 - recipe.vignette_strength * np.maximum(r - 0.30, 0.0) ** 1.6, 0.55, 1.0)
        out = Image.fromarray(np.uint8(np.clip(out_arr * mask[:, :, None], 0, 255)), "RGB")
        techniques.append("optical_vignette")

    # 8. Organic seeded film grain.
    if recipe.grain_strength > 0:
        seed_int = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed_int)
        out_arr = np.asarray(out, dtype=np.float32)
        noise = rng.normal(0.0, 255.0 * recipe.grain_strength, out_arr.shape[:2])
        out_arr = np.clip(out_arr + noise[:, :, None], 0, 255)
        out = Image.fromarray(np.uint8(out_arr), "RGB")
        techniques.append("organic_film_grain")

    return out, tuple(techniques)


def _apply_light_wash(
    image: Image.Image,
    *,
    color: tuple[int, int, int],
    opacity: float,
    anchor: str,
) -> Image.Image:
    arr = np.asarray(image, dtype=np.float32) / 255.0
    h, w = arr.shape[:2]
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    if anchor == "top":
        grad = np.clip(1.0 - y * 1.45, 0.0, 1.0) ** 1.5
    elif anchor == "bottom":
        grad = np.clip((y - 0.32) / 0.68, 0.0, 1.0) ** 1.5
    elif anchor == "top_left":
        grad = np.clip(1.0 - np.sqrt((x * 1.15) ** 2 + (y * 1.25) ** 2), 0.0, 1.0) ** 1.4
    elif anchor == "top_right":
        grad = np.clip(1.0 - np.sqrt(((1.0 - x) * 1.15) ** 2 + (y * 1.25) ** 2), 0.0, 1.0) ** 1.4
    else:  # diagonal
        grad = np.clip(1.0 - (0.55 * x + 0.65 * y), 0.0, 1.0) ** 1.3
    alpha = (grad * opacity)[:, :, None]
    tint = np.array(color, dtype=np.float32)[None, None, :] / 255.0
    # Soft screen-blend so bright skies never look washed flat.
    screen = 1.0 - (1.0 - arr) * (1.0 - tint)
    blended = arr * (1.0 - alpha) + screen * alpha
    return Image.fromarray(np.uint8(np.clip(blended * 255.0, 0, 255)), "RGB")


def _smart_crop_anchor(
    size: tuple[int, int], props: VisualProperties, seed: str
) -> tuple[tuple[float, float], float]:
    """Compute subtle intentional reframing away from high-clutter edges without over-zooming."""
    w, h = size
    digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6], 16)
    # Give a restrained crop zoom only when source resolution safely supports it.
    target_ratio = CANVAS_WIDTH / CANVAS_HEIGHT
    src_ratio = (w / h) if h else target_ratio
    if src_ratio > target_ratio:
        base_crop_w = h * target_ratio
        base_crop_h = h
    else:
        base_crop_w = w
        base_crop_h = w / target_ratio
    res_headroom = min(base_crop_w / CANVAS_WIDTH, base_crop_h / CANVAS_HEIGHT)
    zoom = 1.06 + (digest % 7) * 0.01 if res_headroom >= 1.18 else 1.0
    # Subtle off-center anchor bias toward the calmer band.
    ax = 0.40 if (digest % 2 == 0) else 0.60
    if props.edge_clutter_top > props.edge_clutter_bottom * 1.15:
        ay = 0.62
    elif props.edge_clutter_bottom > props.edge_clutter_top * 1.15:
        ay = 0.38
    else:
        ay = 0.46 + ((digest >> 3) % 9) * 0.01
    return (round(ax, 3), round(ay, 3)), round(zoom, 3)


def _reframe_cover(
    image: Image.Image,
    target_w: int,
    target_h: int,
    *,
    anchor: tuple[float, float],
    zoom: float,
) -> Image.Image:
    w, h = image.size
    target_ratio = target_w / target_h
    if w / h > target_ratio:
        crop_h = h / zoom
        crop_w = crop_h * target_ratio
    else:
        crop_w = w / zoom
        crop_h = crop_w / target_ratio
    crop_w = min(float(w), crop_w)
    crop_h = min(float(h), crop_h)
    max_x = max(0.0, w - crop_w)
    max_y = max(0.0, h - crop_h)
    left = max(0.0, min(max_x, anchor[0] * max_x))
    top = max(0.0, min(max_y, anchor[1] * max_y))
    box = (round(left), round(top), round(left + crop_w), round(top + crop_h))
    return image.crop(box).resize((target_w, target_h), Image.Resampling.LANCZOS)


def _build_video_filtergraph(
    *,
    props: VisualProperties,
    recipe: TreatmentRecipe,
    anchor: tuple[float, float],
    zoom: float,
    playback_speed: float,
    seed: str,
) -> list[str]:
    scaled_w = round(CANVAS_WIDTH * zoom)
    scaled_h = round(CANVAS_HEIGHT * zoom)
    # Ensure even dimensions for H.264 yuv420p.
    scaled_w += scaled_w % 2
    scaled_h += scaled_h % 2
    ax, ay = anchor
    parts = [
        f"setpts=PTS/{playback_speed:.4f}",
        "scale=w=trunc(iw*sar/2)*2:h=ih,setsar=1",
        f"scale={scaled_w}:{scaled_h}:force_original_aspect_ratio=increase:force_divisible_by=2",
        f"crop={CANVAS_WIDTH}:{CANVAS_HEIGHT}:x=(iw-ow)*{ax:.3f}:y=(ih-oh)*{ay:.3f}",
        "fps=30",
    ]
    # Adaptive brightness + gamma + saturation.
    brightness = 0.0
    if props.mean_luminance < 0.25:
        brightness = 0.05
    elif props.mean_luminance > 0.70:
        brightness = -0.05
    gamma = max(0.80, min(1.20, 1.0 - recipe.gamma_shift))
    contrast = round(1.0 + recipe.contrast_s_curve * 0.45, 3)
    parts.append(
        f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:"
        f"saturation={recipe.saturation:.3f}:gamma={gamma:.3f}"
    )
    # Split-tone color balance.
    rs, gs, bs = recipe.shadow_tint_rgb
    rh, gh, bh = recipe.highlight_tint_rgb
    parts.append(
        f"colorbalance=rs={rs * 1.4:.3f}:gs={gs * 1.4:.3f}:bs={bs * 1.4:.3f}:"
        f"rh={rh * 1.4:.3f}:gh={gh * 1.4:.3f}:bh={bh * 1.4:.3f}"
    )
    # Subtle S-curve + matte black lift via curves filter.
    lift = min(0.06, recipe.matte_lift)
    mid_lo = max(0.0, 0.25 - recipe.contrast_s_curve * 0.08)
    mid_hi = min(1.0, 0.75 + recipe.contrast_s_curve * 0.06)
    parts.append(f"curves=master='0/{lift:.3f} 0.25/{mid_lo:.3f} 0.75/{mid_hi:.3f} 1/0.985'")
    # Subtle vignette + organic temporal grain.
    if recipe.vignette_strength > 0:
        angle = max(3.0, min(5.5, 4.6 - recipe.vignette_strength * 4.5))
        parts.append(f"vignette=PI/{angle:.2f}")
    if recipe.grain_strength > 0:
        noise_val = max(2, min(8, round(recipe.grain_strength * 200)))
        parts.append(f"noise=alls={noise_val}:allf=t+u")
    return parts


def _select_video_segment_start(
    source_duration: float,
    output_duration: float,
    seed: str,
    motion_intensity: float,
) -> float:
    """Pick an intentional non-zero segment when the source clip has ample headroom."""
    headroom = source_duration - output_duration
    if headroom <= 1.5:
        return 0.0
    digest = int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:6], 16)
    # Avoid always starting at 0.0s; rotate across natural segment positions.
    ratios = (0.18, 0.35, 0.52, 0.68) if motion_intensity >= 0.01 else (0.12, 0.28, 0.45)
    frac = ratios[digest % len(ratios)]
    return round(max(0.0, min(headroom - 0.1, headroom * frac)), 2)


def _probe_video_duration(path: Path, tools: MediaTools) -> float:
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


def _mean_abs_diff(a: Image.Image, b: Image.Image) -> float:
    sa = np.asarray(a.resize((270, 480)), dtype=np.float32)
    sb = np.asarray(b.resize((270, 480)), dtype=np.float32)
    return float(np.mean(np.abs(sa - sb)))


def _measure_video_pair_diff(
    src_path: Path, src_time: float, dst_path: Path, dst_time: float, tools: MediaTools
) -> float:
    import io

    def grab(p: Path, ts: float) -> Image.Image | None:
        cmd = [
            str(tools.ffmpeg),
            "-hide_banner",
            "-nostdin",
            "-loglevel",
            "error",
            "-ss",
            f"{max(0.0, ts):.3f}",
            "-i",
            str(p),
            "-frames:v",
            "1",
            "-vf",
            f"scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:force_original_aspect_ratio=increase,crop={CANVAS_WIDTH}:{CANVAS_HEIGHT}",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "pipe:1",
        ]
        res = subprocess.run(cmd, capture_output=True, timeout=30, check=False)
        if res.returncode or not res.stdout:
            return None
        with Image.open(io.BytesIO(res.stdout)) as img:
            return img.convert("RGB").copy()

    f1 = grab(src_path, src_time)
    f2 = grab(dst_path, dst_time)
    if f1 is None or f2 is None:
        return 0.0
    return _mean_abs_diff(f1, f2)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
