"""Private source-to-MP4 quality comparison gallery for Phase 5."""

from __future__ import annotations

import html
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from reelstudio.rendering.engine import PhotoReelRenderer
from reelstudio.rendering.images import prepare_photo
from reelstudio.rendering.spec import MotionSpec, ReelRenderSpec
from reelstudio.rendering.tools import resolve_media_tools

_SOURCES = (
    ("city-rain", "Rainy city street"),
    ("cafe-window", "Café window still life"),
    ("cat-portrait", "Cat portrait"),
    ("forest-sunlight", "Forest sunlight"),
    ("wildflowers", "Wildflowers"),
    ("mountain-lake", "Mountain lake"),
    ("moon-clouds", "Moon through clouds"),
    ("beach-sunset", "Sunset beach"),
)


def run_quality_refinement(project_root: Path, output_dir: Path | None = None) -> dict[str, Any]:
    """Render 8 photo examples, 4 CRF alternatives and one motion example sequentially."""
    destination = output_dir or (
        project_root / "references" / "reports" / "static-renderer-gallery" / "quality-refinement"
    )
    source_dir = destination / "sources"
    if not (source_dir / "provenance.json").is_file():
        raise FileNotFoundError(f"Licensed source manifest is missing: {source_dir}")
    if (destination / "index.html").exists():
        raise FileExistsError(f"Quality gallery already exists: {destination}")
    video_dir, stage_dir, crop_dir = (
        destination / "videos",
        destination / "stages",
        destination / "detail-crops",
    )
    for folder in (video_dir, stage_dir, crop_dir):
        folder.mkdir(parents=True, exist_ok=True)

    tools = resolve_media_tools()
    results: list[dict[str, Any]] = []
    started = time.perf_counter()
    for index, (asset_id, label) in enumerate(_SOURCES, start=1):
        source = source_dir / f"{asset_id}.jpg"
        if not source.is_file():
            raise FileNotFoundError(f"Source photo missing: {source}")
        spec = _spec(source, video_dir / f"P{index:02d}-{asset_id}.mp4")
        prepared = prepare_photo(spec)
        result = PhotoReelRenderer(tools).render(spec)
        result["source_metadata"] = json.loads(Path(result["metadata"]).read_text(encoding="utf-8"))
        stages = _save_stages(
            source, prepared.image, result["video"], stage_dir, crop_dir, asset_id, tools.ffmpeg
        )
        result.update(
            {
                "id": f"P{index:02d}",
                "label": label,
                "crf": 19,
                "motion": "static",
                "stages": stages,
            }
        )
        results.append(result)

    # The four CRF settings encode the same prepared photograph and otherwise identical spec.
    city_source = source_dir / "city-rain.jpg"
    for crf in (16, 18, 20, 23):
        spec = _spec(city_source, video_dir / f"CRF-{crf}.mp4")
        render = PhotoReelRenderer(tools, crf=crf).render(spec)
        render["source_metadata"] = json.loads(Path(render["metadata"]).read_text(encoding="utf-8"))
        reference = Image.open(stage_dir / "city-rain-prepared.png").convert("RGB")
        decoded = _decode_frame(tools.ffmpeg, Path(render["video"]), spec.width, spec.height)
        render.update(
            {
                "id": f"CRF-{crf}",
                "label": f"Rainy city · x264 CRF {crf}",
                "crf": crf,
                "motion": "static",
                "psnr_db": _psnr(np.asarray(reference), np.asarray(decoded)),
                "stages": {"prepared": "stages/city-rain-prepared.png", "decoded": None},
            }
        )
        decoded_path = stage_dir / f"city-rain-crf-{crf}-decoded.png"
        decoded.save(decoded_path)
        render["stages"]["decoded"] = str(decoded_path.relative_to(destination))
        results.append(render)

    motion_spec = _spec(
        city_source,
        video_dir / "MOTION-city-rain.mp4",
        motion=MotionSpec(mode="zoom_in", end_scale=1.08),
    )
    motion_render = PhotoReelRenderer(tools, crf=19).render(motion_spec)
    motion_render["source_metadata"] = json.loads(
        Path(motion_render["metadata"]).read_text(encoding="utf-8")
    )
    motion_render.update(
        {
            "id": "MOTION",
            "label": "Rainy city · slow 1.08× zoom",
            "crf": 19,
            "motion": "zoom_in",
            "stages": {"prepared": "stages/city-rain-prepared.png"},
        }
    )
    results.append(motion_render)

    provenance = json.loads((source_dir / "provenance.json").read_text(encoding="utf-8-sig"))
    report = {
        "gallery_version": 1,
        "sample_count": len(results),
        "photo_count": len(_SOURCES),
        "crf_comparison_values": [16, 18, 19, 20, 23],
        "source_resolution": "4000x6000",
        "encoder": "libx264",
        "encoder_preset": "veryfast",
        "pixel_format": "yuv420p",
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "source_provenance": provenance,
        "samples": results,
    }
    report_path = destination / "quality-report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    _write_html(destination, results, provenance)
    return {
        "output": str(destination),
        "gallery_html": str(destination / "index.html"),
        "report": str(report_path),
        "sample_count": len(results),
        "valid_count": sum(item["validation"]["valid"] for item in results),
        "elapsed_seconds": report["elapsed_seconds"],
    }


def _spec(source: Path, output: Path, *, motion: MotionSpec | None = None) -> ReelRenderSpec:
    return ReelRenderSpec(
        source=source,
        output=output,
        duration_seconds=4,
        frame_rate=24,
        source_use="user_asset",
        source_provenance=(
            "Pexels free-use evaluation photo; provenance.json records source and author."
        ),
        motion=motion or MotionSpec(),
    )


def _decode_frame(ffmpeg: Path, video: Path, width: int, height: int) -> Image.Image:
    command = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        "1",
        "-i",
        str(video),
        "-frames:v",
        "1",
        "-f",
        "image2pipe",
        "-vcodec",
        "png",
        "pipe:1",
    ]
    completed = subprocess.run(command, capture_output=True, timeout=45, check=True)
    from io import BytesIO

    image = Image.open(BytesIO(completed.stdout)).convert("RGB")
    if image.size != (width, height):
        raise RuntimeError(f"Decoded comparison frame is {image.size}, expected {(width, height)}.")
    return image


def _save_stages(
    source: Path,
    prepared: Image.Image,
    video: str,
    stage_dir: Path,
    crop_dir: Path,
    asset_id: str,
    ffmpeg: Path,
) -> dict[str, str | None]:
    with Image.open(source) as original:
        original.load()
        oriented = original.convert("RGB")
        original_path = stage_dir / f"{asset_id}-original.jpg"
        oriented.save(original_path, quality=96, subsampling=0)
        crop_width, crop_height = _center_crop_for_ratio(oriented.width, oriented.height, 9 / 16)
        left, top = (oriented.width - crop_width) // 2, (oriented.height - crop_height) // 2
        crop = oriented.crop((left, top, left + crop_width, top + crop_height))
        crop_path = stage_dir / f"{asset_id}-crop.png"
        crop.save(crop_path)
        detail_width = max(1, round(crop_width * 0.1))
        detail_height = max(1, round(crop_height * 0.1))
        detail_left = (crop_width - detail_width) // 2
        detail_top = (crop_height - detail_height) // 2
        detail_region = crop.crop(
            (
                detail_left,
                detail_top,
                detail_left + detail_width,
                detail_top + detail_height,
            )
        )
        detail_source = detail_region.resize((108, 192), Image.Resampling.LANCZOS)
        detail_final = prepared.crop((486, 864, 594, 1056))
        detail_canvas = Image.new("RGB", (216, 192), "#24272b")
        detail_canvas.paste(detail_source, (0, 0))
        detail_canvas.paste(detail_final, (108, 0))
        detail_path = crop_dir / f"{asset_id}-matched-output-scale.png"
        detail_canvas.save(detail_path)
    prepared_path = stage_dir / f"{asset_id}-prepared.png"
    prepared.save(prepared_path)
    processed_path = stage_dir / f"{asset_id}-processed.png"
    prepared.save(processed_path)
    composed_path = stage_dir / f"{asset_id}-composed.png"
    prepared.save(composed_path)
    decoded = _decode_frame(ffmpeg, Path(video), prepared.width, prepared.height)
    decoded_path = stage_dir / f"{asset_id}-decoded.png"
    decoded.save(decoded_path)
    return {
        "original": str(original_path.relative_to(stage_dir.parent)),
        "effective_crop": str(crop_path.relative_to(stage_dir.parent)),
        "resized": str(prepared_path.relative_to(stage_dir.parent)),
        "processed": str(processed_path.relative_to(stage_dir.parent)),
        "composited": str(composed_path.relative_to(stage_dir.parent)),
        "decoded": str(decoded_path.relative_to(stage_dir.parent)),
        "matched_detail": str(detail_path.relative_to(stage_dir.parent)),
        "psnr_db": _psnr(np.asarray(prepared), np.asarray(decoded)),
        "crop_size": [crop_width, crop_height],
    }


def _center_crop_for_ratio(width: int, height: int, ratio: float) -> tuple[int, int]:
    if width / height > ratio:
        return round(height * ratio), height
    return width, round(width / ratio)


def _psnr(reference: np.ndarray, decoded: np.ndarray) -> float:
    difference = reference.astype(np.float32) - decoded.astype(np.float32)
    mse = float(np.mean(difference**2))
    return 99.0 if mse == 0 else round(10 * np.log10(255**2 / mse), 3)


def _write_html(directory: Path, results: list[dict[str, Any]], provenance: dict[str, Any]) -> None:
    cards = []
    for sample in results:
        video = Path(sample["video"]).relative_to(directory).as_posix()
        poster = sample.get("stages", {}).get("decoded")
        poster = poster or "stages/city-rain-decoded.png"
        psnr = sample.get("psnr_db", sample.get("stages", {}).get("psnr_db", "n/a"))
        cards.append(
            f"<article><video controls preload='metadata' poster='{html.escape(poster)}' "
            f"src='{html.escape(video)}'></video><h2>{html.escape(sample['id'])} · "
            f"{html.escape(sample['label'])}</h2><p>CRF {sample['crf']} · "
            f"{sample['validation']['file_size_bytes']:,} bytes · "
            f"encode {sample['measurements']['encode_seconds']:.3f}s · "
            f"decoded-frame PSNR {psnr} dB</p></article>"
        )
    comparisons = []
    for sample in results[:8]:
        paths = sample["stages"]
        metadata = sample["source_metadata"]
        figures = []
        stage_labels = (
            ("original", "original source"),
            ("effective_crop", "crop before resize"),
            ("resized", "resized"),
            ("processed", "processed"),
            ("composited", "composited"),
            ("decoded", "decoded MP4"),
        )
        for key, label in stage_labels:
            escaped_path = html.escape(paths[key])
            figures.append(
                f"<figure><a href='{escaped_path}'><img src='{escaped_path}'></a>"
                f"<figcaption>{label}</figcaption></figure>"
            )
        detail_link = html.escape(paths["matched_detail"])
        original_width = metadata["source_metadata"]["oriented_width"]
        original_height = metadata["source_metadata"]["oriented_height"]
        crop_width, crop_height = paths["crop_size"]
        effective_ratio = metadata["effective_motion_resolution_ratio"]
        comparisons.append(
            f"<section><h2>{html.escape(sample['label'])}</h2><p>Source "
            f"{original_width}×{original_height} · crop {crop_width}×{crop_height} · "
            f"effective source pixels/output pixel {effective_ratio:.3f}</p>"
            f"<div class='stages'>{''.join(figures)}</div><p><a href='{detail_link}'>"
            f"Matched center detail at output scale (source crop | renderer "
            f"output)</a> · prepared-to-decoded PSNR {paths['psnr_db']} dB</p></section>"
        )
    license_url = provenance["license_url"]
    stylesheet = """<style>
body{font:16px system-ui;background:#12161b;color:#f4f2ed;margin:24px}
a{color:#9acbff}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:18px}
article,section{background:#222831;padding:14px;border-radius:9px;margin:18px 0}
video{width:100%;aspect-ratio:9/16;background:black}
.stages{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
figure{margin:0}
figure img{width:100%;height:230px;object-fit:contain;background:#090b0e}
figcaption{font-size:13px;color:#cbd1d9}
</style>"""
    page = (
        "<!doctype html><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ReelStudio Phase 5 photo quality refinement</title>"
        + stylesheet
        + "<h1>Photo source-to-MP4 quality review</h1>"
        "<p>13 sequential, locally rendered samples: eight licensed photos, four x264 CRF "
        "variants and one slow-zoom motion sample. Text is omitted so background detail "
        "remains visible. CRF file size and PSNR are reported per sample.</p>"
        "<h2>MP4 samples</h2><main>"
        + "".join(cards)
        + "</main><h2>Pipeline stages</h2>"
        + "".join(comparisons)
        + f"<p>Source images are from Pexels. <a href='{html.escape(license_url)}'>"
        "Pexels License</a>; author and page-level provenance is in "
        "sources/provenance.json. Private evaluation files.</p>"
    )
    (directory / "index.html").write_text(page, encoding="utf-8")
