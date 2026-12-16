"""Private gallery of actual MP4 outputs from clean local Phase 4 photo crops."""

from __future__ import annotations

import html
import json
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from reelstudio.rendering.engine import PhotoReelRenderer
from reelstudio.rendering.spec import ColorGradeSpec, MotionSpec, ReelRenderSpec

_SAMPLES: tuple[dict[str, Any], ...] = (
    {
        "id": "S01",
        "photo": "F01",
        "overlay": "F01",
        "direction": "static / natural",
        "mode": "static",
        "grade": {},
        "motion": {},
    },
    {
        "id": "S02",
        "photo": "F01",
        "overlay": "F01",
        "direction": "same photo / slow zoom-in",
        "mode": "zoom_in",
        "grade": {},
        "motion": {"start_scale": 1.0, "end_scale": 1.08},
    },
    {
        "id": "S03",
        "photo": "F05",
        "overlay": "F08",
        "direction": "static / large Hindi word",
        "mode": "static",
        "grade": {},
        "motion": {},
    },
    {
        "id": "S04",
        "photo": "F05",
        "overlay": "F08",
        "direction": "same photo / large Hindi word / slow zoom-out",
        "mode": "zoom_out",
        "grade": {},
        "motion": {"start_scale": 1.09, "end_scale": 1.02},
    },
    {
        "id": "S05",
        "photo": "F07",
        "overlay": "F12",
        "direction": "natural / mixed English and Hindi blocks",
        "mode": "static",
        "grade": {"contrast": 1.03},
        "motion": {},
    },
    {
        "id": "S06",
        "photo": "F09",
        "overlay": "F09",
        "direction": "small sans / gentle horizontal pan",
        "mode": "pan_horizontal",
        "grade": {},
        "motion": {
            "start_scale": 1.08,
            "end_scale": 1.08,
            "start_focal": (0.0, 0.5),
            "end_focal": (1.0, 0.5),
        },
    },
    {
        "id": "S07",
        "photo": "F13",
        "overlay": "F04",
        "direction": "two-line Hindi / vertical pan",
        "mode": "pan_vertical",
        "grade": {},
        "motion": {
            "start_scale": 1.08,
            "end_scale": 1.08,
            "start_focal": (0.5, 0.0),
            "end_focal": (0.5, 1.0),
        },
    },
    {
        "id": "S08",
        "photo": "F15",
        "overlay": "F12",
        "direction": "unmodified / mixed-script composition",
        "mode": "static",
        "grade": {},
        "motion": {},
    },
    {
        "id": "S09",
        "photo": "F07",
        "overlay": "F11",
        "direction": "medium serif / restrained zoom-pan",
        "mode": "zoom_pan",
        "grade": {"saturation": 0.95},
        "motion": {
            "start_scale": 1.02,
            "end_scale": 1.09,
            "start_focal": (0.55, 0.55),
            "end_focal": (0.62, 0.48),
        },
    },
    {
        "id": "S10",
        "photo": "F09",
        "overlay": "F05",
        "direction": "small Hinglish / muted natural",
        "mode": "static",
        "grade": {"saturation": 0.91, "contrast": 1.04},
        "motion": {},
    },
    {
        "id": "S11",
        "photo": "F13",
        "overlay": "F06",
        "direction": "two-line sans / slow zoom-in",
        "mode": "zoom_in",
        "grade": {"warmth": 0.12, "saturation": 0.98},
        "motion": {"start_scale": 1.0, "end_scale": 1.07},
    },
    {
        "id": "S12",
        "photo": "F15",
        "overlay": "F03",
        "direction": "large single-word serif / effect-free static",
        "mode": "static",
        "grade": {},
        "motion": {},
    },
)


def run_gallery(project_root: Path, output_dir: Path | None = None) -> dict[str, Any]:
    """Encode and report 12 real, private-evaluation MP4 examples sequentially."""
    destination = output_dir or project_root / "references" / "reports" / "static-renderer-gallery"
    if (destination / "index.html").exists():
        raise FileExistsError(
            f"A gallery already exists at {destination}; choose a new --output path."
        )
    videos = destination / "videos"
    covers = destination / "covers"
    specs_dir = destination / "specifications"
    for directory in (videos, covers, specs_dir):
        directory.mkdir(parents=True, exist_ok=True)
    photo_root = project_root / "references" / "reports" / "typography-gallery" / "final-review"
    renderer = PhotoReelRenderer()
    results: list[dict[str, Any]] = []
    started = time.perf_counter()
    for sample in _SAMPLES:
        photo_id = sample["photo"]
        overlay_id = sample["overlay"]
        source = photo_root / f"{photo_id}-background.jpg"
        overlay = photo_root / f"{overlay_id}-overlay.png"
        if not source.is_file() or not overlay.is_file():
            raise FileNotFoundError(
                "The approved local final-review photo crop/overlay is unavailable for "
                f"{sample['id']}: {source.name}. These reference crops are evaluation-only."
            )
        motion_values = {"mode": sample["mode"], **sample["motion"]}
        spec = ReelRenderSpec(
            source=source,
            output=videos / f"{sample['id']}.mp4",
            overlay=overlay,
            duration_seconds=4.0,
            frame_rate=24,
            source_use="internal_reference_evaluation",
            source_provenance=(
                "Private text-free crop from an existing local reference frame; internal renderer "
                "evaluation only, not a production background asset."
            ),
            grade=ColorGradeSpec(**sample["grade"]),
            motion=MotionSpec(**motion_values),
        )
        spec_path = specs_dir / f"{sample['id']}.json"
        spec_path.write_text(
            json.dumps(_spec_json(spec), ensure_ascii=False, indent=2), encoding="utf-8"
        )
        result = renderer.render(spec)
        result.update(
            {
                "id": sample["id"],
                "creative_direction": sample["direction"],
                "photo_sample": photo_id,
                "typography_sample": overlay_id,
                "video_relative_path": f"videos/{sample['id']}.mp4",
                "cover_relative_path": f"covers/{sample['id']}-cover.jpg",
                "spec_relative_path": f"specifications/{sample['id']}.json",
            }
        )
        cover_target = covers / f"{sample['id']}-cover.jpg"
        Path(result["cover"]).replace(cover_target)
        Path(result["metadata"]).replace(destination / f"{sample['id']}.render.json")
        result["cover"] = str(cover_target)
        result["metadata"] = str(destination / f"{sample['id']}.render.json")
        results.append(result)
    _write_contact_sheet(destination, results)
    summary = {
        "gallery_version": 1,
        "sample_count": len(results),
        "source_use": "internal_reference_evaluation",
        "private_reference_media_uploaded": False,
        "new_external_assets_downloaded": False,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "samples": results,
    }
    (destination / "gallery.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_gallery_html(destination, results)
    return {
        "output": str(destination),
        "sample_count": len(results),
        "valid_count": sum(item["validation"]["valid"] for item in results),
        "modes": {
            mode: sum(item["validation"]["visual_motion"]["mode"] == mode for item in results)
            for mode in sorted({item["validation"]["visual_motion"]["mode"] for item in results})
        },
        "total_elapsed_seconds": summary["elapsed_seconds"],
        "gallery_html": str(destination / "index.html"),
        "contact_sheet": str(destination / "contact-sheet.jpg"),
    }


def _spec_json(spec: ReelRenderSpec) -> dict[str, Any]:
    return spec.to_dict()


def _write_contact_sheet(directory: Path, results: list[dict[str, Any]]) -> None:
    tile_width, cover_height, label_height, columns = 270, 480, 64, 4
    rows = (len(results) + columns - 1) // columns
    canvas = Image.new(
        "RGB", (tile_width * columns, (cover_height + label_height) * rows), "#15171b"
    )
    draw = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(size=18)
    for index, item in enumerate(results):
        x = (index % columns) * tile_width
        y = (index // columns) * (cover_height + label_height)
        draw.rectangle((x, y, x + tile_width, y + label_height), fill="#20232a")
        draw.text(
            (x + 8, y + 8),
            f"{item['id']} · {item['validation']['visual_motion']['mode']}",
            font=font,
            fill="#f3f1ec",
        )
        draw.text((x + 8, y + 34), str(item["creative_direction"])[:34], font=font, fill="#c3c8d2")
        with Image.open(item["cover"]) as cover:
            canvas.paste(
                cover.convert("RGB").resize((tile_width, cover_height), Image.Resampling.LANCZOS),
                (x, y + label_height),
            )
    canvas.save(directory / "contact-sheet.jpg", quality=94, optimize=True)


def _write_gallery_html(directory: Path, results: list[dict[str, Any]]) -> None:
    cards = []
    for item in results:
        video = html.escape(item["video_relative_path"], quote=True)
        cover = html.escape(item["cover_relative_path"], quote=True)
        mode = html.escape(item["validation"]["visual_motion"]["mode"])
        label = html.escape(item["creative_direction"])
        size = item["validation"]["file_size_bytes"]
        duration = item["validation"]["duration_seconds"]
        cards.append(
            f'<article><video controls preload="metadata" poster="{cover}" src="{video}"></video>'
            f"<h2>{item['id']} · {label}</h2>"
            f"<p>{mode} · {duration:.2f}s · {size:,} bytes</p></article>"
        )
    document = (
        "<!doctype html><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ReelStudio Phase 5 local Reel review</title>"
    )
    document += "<style>body{font:16px system-ui;background:#14171b;color:#f4f1ea;margin:24px}"
    document += (
        "main{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:20px}"
    )
    document += "article{background:#252a31;padding:12px;border-radius:10px}"
    document += "video{width:100%;aspect-ratio:9/16;background:#000}p{color:#bec3cc}</style>"
    document += (
        f"<h1>Phase 5 photo renderer · {len(results)} actual MP4 samples</h1>"
        "<p>Private local evaluation using text-free reference-frame crops. "
        "These are not licensed production assets. "
        "Static and animated samples include the same-photo pairs for direct comparison.</p><main>"
    )
    document += "".join(cards) + "</main>"
    (directory / "index.html").write_text(document, encoding="utf-8")
