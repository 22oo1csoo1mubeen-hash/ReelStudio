"""Synthetic, private visual samples and reproducible local benchmark helpers."""

from __future__ import annotations

import html
import json
import sqlite3
import time
import tracemalloc
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from reelstudio.typography.presets import make_spec
from reelstudio.typography.renderer import TypographyRenderer
from reelstudio.typography.spec import TextBlock, TextSpan, TypographySpec

EXAMPLES = [
    ("en", "romance", "Somewhere between hello and home, I found you.", "editorial"),
    ("en", "heartbreak", "I miss who I was before goodbye.", "editorial"),
    ("en", "friendship", "The best plans begin with ‘are you free?’", "clear"),
    ("en", "humour", "My five-year plan is currently buffering.", "clear"),
    ("en", "motivation", "Small steps still move the whole story.", "clear"),
    ("en", "nostalgia", "Summer evenings felt like they would never end.", "editorial"),
    ("hi", "shayari", "कुछ बातें ख़ामोशी में भी पूरी होती हैं।", "hindi-serif"),
    ("hi", "romance", "तुम साथ हो, तो रास्ते भी घर लगते हैं।", "hindi-sans"),
    ("hi", "motivation", "धीरे चलो, लेकिन अपने रास्ते पर।", "hindi-sans"),
    ("hinglish", "relatable", "Dil ko samjha liya, yaad ko nahi.", "editorial"),
    ("hinglish", "humour", "Kal se pakka. Aaj ka kal nahi.", "clear"),
    ("mixed", "romance", "You feel like घर after a long day.", "editorial"),
    ("mixed", "heartbreak", "Some goodbyes stay थोड़ी देर longer.", "clear"),
    ("en", "minimal", "Breathe. Begin again.", "handwritten-accent"),
    ("en", "emphasis", "Keep the soft parts.", "editorial"),
    ("hi", "long-copy", "कभी-कभी मंज़िल से ज़्यादा, रास्ते में मिले लोग याद रह जाते हैं।", "hindi-serif"),
    ("en", "top-placement", "A softer kind of brave.", "clear"),
    ("en", "bottom-placement", "Make room for what matters.", "editorial"),
]


def run_gallery(project_root: Path, output_dir: Path | None = None) -> dict[str, Any]:
    destination = output_dir or project_root / "references" / "reports" / "typography-gallery"
    destination.mkdir(parents=True, exist_ok=True)
    records: list[dict[str, Any]] = []
    started = time.perf_counter()
    with TypographyRenderer(project_root) as renderer:
        for index, (language, category, text, preset) in enumerate(EXAMPLES, 1):
            spec = make_spec(text, preset)
            if index == 15:
                block = spec.blocks[0]
                spec = TypographySpec(
                    (
                        TextBlock(
                            **{
                                **block.__dict__,
                                "text": "",
                                "spans": (
                                    TextSpan("Keep the "),
                                    TextSpan("soft parts.", emphasis=True),
                                ),
                            }
                        ),
                    )
                )
            if index == 17:
                block = spec.blocks[0]
                spec = TypographySpec(
                    (TextBlock(**{**block.__dict__, "anchor": "top-center", "y": 0.19}),)
                )
            if index == 18:
                block = spec.blocks[0]
                spec = TypographySpec(
                    (TextBlock(**{**block.__dict__, "anchor": "bottom-center", "y": 0.76}),)
                )
            slug = f"{index:02}-{category}"
            overlay = destination / f"{slug}.png"
            details = renderer.render(spec, overlay)
            background_path = destination / f"{slug}-background.png"
            preview_path = destination / f"{slug}-preview.jpg"
            _make_background(background_path, 1080, 1920, index)
            with (
                Image.open(background_path).convert("RGBA") as background,
                Image.open(overlay).convert("RGBA") as overlay_image,
            ):
                preview = Image.alpha_composite(background, overlay_image).convert("RGB")
                preview.thumbnail((540, 960), Image.Resampling.LANCZOS)
                preview.save(preview_path, quality=91, optimize=True)
            records.append(
                {
                    "index": index,
                    "language": language,
                    "category": category,
                    "preset": preset,
                    "text": text,
                    "spec": spec.to_dict(),
                    "render": details,
                    "overlay": overlay.name,
                    "preview": preview_path.name,
                }
            )
    summary = {
        "gallery_version": 1,
        "sample_count": len(records),
        "synthetic_original_copy": True,
        "network_used": False,
        "elapsed_seconds": round(time.perf_counter() - started, 4),
        "records": records,
    }
    (destination / "gallery.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _write_html(destination, records)
    return {
        "output": str(destination),
        "sample_count": len(records),
        "all_rendered": all(item["render"]["valid"] for item in records),
        "elapsed_seconds": summary["elapsed_seconds"],
    }


_REFINEMENT_EXAMPLES: list[dict[str, Any]] = [
    {
        "language": "en",
        "category": "minimal",
        "background": "photo",
        "blocks": [
            {
                "text": "breathe",
                "font_family": "Inter",
                "font_size": 36,
                "min_font_size": 32,
                "weight": 350,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "center-left",
                "x": 0.12,
                "y": 0.39,
                "width": 0.7,
                "height": 0.12,
            }
        ],
    },
    {
        "language": "en",
        "category": "italic",
        "background": "photo",
        "blocks": [
            {
                "text": "stay\nawhile",
                "font_family": "Cormorant Garamond",
                "font_size": 52,
                "min_font_size": 46,
                "italic": True,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "top-left",
                "x": 0.12,
                "y": 0.17,
                "width": 0.7,
                "height": 0.2,
            }
        ],
    },
    {
        "language": "en",
        "category": "single-word",
        "background": "photo",
        "blocks": [
            {
                "text": "home",
                "font_family": "Cormorant Garamond",
                "font_size": 128,
                "min_font_size": 96,
                "fit_mode": "fixed",
                "align": "center",
                "anchor": "center",
                "x": 0.5,
                "y": 0.55,
                "width": 0.8,
                "height": 0.22,
            }
        ],
    },
    {
        "language": "hi",
        "category": "minimal",
        "background": "photo",
        "blocks": [
            {
                "text": "आज बस साँस लो",
                "font_family": "Noto Sans Devanagari",
                "font_size": 42,
                "min_font_size": 38,
                "weight": 400,
                "fit_mode": "fixed",
                "align": "right",
                "anchor": "top-right",
                "x": 0.88,
                "y": 0.2,
                "width": 0.68,
                "height": 0.15,
            }
        ],
    },
    {
        "language": "hinglish",
        "category": "relatable",
        "background": "photo",
        "blocks": [
            {
                "text": "Dil ko waqt do",
                "font_family": "Caveat",
                "font_size": 58,
                "min_font_size": 46,
                "fit_mode": "fixed",
                "align": "right",
                "anchor": "center-right",
                "x": 0.88,
                "y": 0.4,
                "width": 0.68,
                "height": 0.15,
            }
        ],
    },
    {
        "language": "en",
        "category": "poetry",
        "background": "photo",
        "blocks": [
            {
                "text": "somewhere quiet",
                "font_family": "Cormorant Garamond",
                "font_size": 64,
                "min_font_size": 46,
                "weight": 400,
                "fit_mode": "fixed",
                "align": "center",
                "anchor": "top-center",
                "x": 0.5,
                "y": 0.19,
                "width": 0.84,
                "height": 0.15,
            }
        ],
    },
    {
        "language": "en",
        "category": "long-copy",
        "background": "synthetic",
        "blocks": [
            {
                "text": "You are allowed to\nbegin again, gently.",
                "font_family": "Inter",
                "font_size": 62,
                "min_font_size": 38,
                "weight": 400,
                "fit_mode": "shrink",
                "align": "left",
                "anchor": "center-left",
                "x": 0.13,
                "y": 0.52,
                "width": 0.66,
                "height": 0.22,
            }
        ],
    },
    {
        "language": "hi",
        "category": "shayari",
        "background": "photo",
        "blocks": [
            {
                "text": "दिल की बात\nआँखें कह देती हैं",
                "font_family": "Noto Serif Devanagari",
                "font_size": 58,
                "min_font_size": 42,
                "fit_mode": "shrink",
                "align": "center",
                "anchor": "bottom-center",
                "x": 0.5,
                "y": 0.79,
                "width": 0.82,
                "height": 0.2,
            }
        ],
    },
    {
        "language": "en",
        "category": "one-line",
        "background": "photo",
        "blocks": [
            {
                "text": "not everything needs a name",
                "font_family": "Inter",
                "font_size": 34,
                "min_font_size": 30,
                "weight": 350,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "custom",
                "x": 0.08,
                "y": 0.28,
                "width": 0.84,
                "height": 0.1,
            }
        ],
    },
    {
        "language": "hinglish",
        "category": "single-word",
        "background": "synthetic",
        "blocks": [
            {
                "text": "enough",
                "font_family": "Caveat",
                "font_size": 68,
                "min_font_size": 40,
                "max_font_size": 116,
                "fit_mode": "grow",
                "align": "center",
                "anchor": "top-right",
                "x": 0.86,
                "y": 0.2,
                "width": 0.7,
                "height": 0.17,
            }
        ],
    },
    {
        "language": "hi",
        "category": "long-shayari",
        "background": "synthetic",
        "blocks": [
            {
                "text": "कभी रास्ते\nधीमे पड़ जाएँ,\nतो याद रखना—\nतुम फिर चल सकते हो।",
                "font_family": "Noto Serif Devanagari",
                "font_size": 52,
                "min_font_size": 38,
                "fit_mode": "shrink",
                "align": "left",
                "anchor": "custom",
                "x": 0.12,
                "y": 0.55,
                "width": 0.75,
                "height": 0.28,
            }
        ],
    },
    {
        "language": "en",
        "category": "two-block-hierarchy",
        "background": "synthetic",
        "blocks": [
            {
                "text": "the light",
                "font_family": "Cormorant Garamond",
                "font_size": 46,
                "min_font_size": 46,
                "fit_mode": "fixed",
                "italic": True,
                "align": "left",
                "anchor": "top-left",
                "x": 0.12,
                "y": 0.22,
                "width": 0.62,
                "height": 0.12,
            },
            {
                "text": "stays.",
                "font_family": "Inter",
                "font_size": 88,
                "min_font_size": 80,
                "weight": 600,
                "fit_mode": "fixed",
                "align": "right",
                "anchor": "bottom-right",
                "x": 0.9,
                "y": 0.78,
                "width": 0.65,
                "height": 0.16,
            },
        ],
    },
    {
        "language": "hi",
        "category": "single-word",
        "background": "synthetic",
        "blocks": [
            {
                "text": "सुकून",
                "font_family": "Noto Serif Devanagari",
                "font_size": 112,
                "min_font_size": 88,
                "fit_mode": "fixed",
                "align": "right",
                "anchor": "center-right",
                "x": 0.9,
                "y": 0.53,
                "width": 0.7,
                "height": 0.2,
            }
        ],
    },
    {
        "language": "en",
        "category": "lowercase",
        "background": "synthetic",
        "blocks": [
            {
                "text": "maybe later",
                "font_family": "Inter",
                "font_size": 44,
                "min_font_size": 36,
                "weight": 300,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "bottom-left",
                "x": 0.13,
                "y": 0.8,
                "width": 0.65,
                "height": 0.13,
            }
        ],
    },
    {
        "language": "en",
        "category": "asymmetric",
        "background": "synthetic",
        "blocks": [
            {
                "text": "you make ordinary\nfeel like home",
                "font_family": "Cormorant Garamond",
                "font_size": 68,
                "min_font_size": 52,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "custom",
                "x": 0.35,
                "y": 0.48,
                "width": 0.55,
                "height": 0.2,
            }
        ],
    },
    {
        "language": "mixed",
        "category": "relatable",
        "background": "synthetic",
        "blocks": [
            {
                "text": "आज a little softer",
                "font_family": "Inter",
                "font_size": 46,
                "min_font_size": 40,
                "weight": 400,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "top-left",
                "x": 0.12,
                "y": 0.16,
                "width": 0.78,
                "height": 0.14,
            }
        ],
    },
    {
        "language": "en",
        "category": "lower-middle",
        "background": "synthetic",
        "blocks": [
            {
                "text": "life, lately",
                "font_family": "Cormorant Garamond",
                "font_size": 60,
                "min_font_size": 46,
                "fit_mode": "fixed",
                "align": "center",
                "anchor": "bottom-center",
                "x": 0.5,
                "y": 0.78,
                "width": 0.75,
                "height": 0.15,
            }
        ],
    },
    {
        "language": "en",
        "category": "three-block-hierarchy",
        "background": "synthetic",
        "blocks": [
            {
                "text": "still",
                "font_family": "Cormorant Garamond",
                "font_size": 104,
                "min_font_size": 88,
                "fit_mode": "fixed",
                "italic": True,
                "align": "right",
                "anchor": "top-right",
                "x": 0.86,
                "y": 0.25,
                "width": 0.62,
                "height": 0.18,
            },
            {
                "text": "learning to let go",
                "font_family": "Inter",
                "font_size": 34,
                "min_font_size": 32,
                "weight": 350,
                "fit_mode": "fixed",
                "align": "left",
                "anchor": "bottom-left",
                "x": 0.14,
                "y": 0.78,
                "width": 0.72,
                "height": 0.1,
            },
        ],
    },
]


def _final_block(
    text: str,
    font_family: str,
    font_size: int,
    anchor: str,
    align: str,
    x: float,
    y: float,
    width: float,
    height: float,
    *,
    weight: int = 400,
    italic: bool = False,
    line_height: float = 1.18,
    spans: tuple[TextSpan, ...] = (),
) -> dict[str, Any]:
    return {
        "text": text if not spans else "",
        "spans": spans,
        "font_family": font_family,
        "font_size": font_size,
        "min_font_size": font_size,
        "max_font_size": font_size,
        "fit_mode": "fixed",
        "weight": weight,
        "italic": italic,
        "line_height": line_height,
        "align": align,
        "anchor": anchor,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
    }


_FINAL_REVIEW_EXAMPLES: list[dict[str, Any]] = [
    {
        "language": "en",
        "direction": "small, quiet serif",
        "photo_frame": 0,
        "blocks": [
            _final_block(
                "leave a little room",
                "Cormorant Garamond",
                48,
                "center-left",
                "left",
                0.13,
                0.48,
                0.72,
                0.12,
                italic=True,
            )
        ],
    },
    {
        "language": "en",
        "direction": "medium, centered two-line",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "Some days need a\nsofter beginning.",
                "Cormorant Garamond",
                68,
                "top-center",
                "center",
                0.5,
                0.29,
                0.78,
                0.22,
            )
        ],
    },
    {
        "language": "en",
        "direction": "large, single word",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "home", "Cormorant Garamond", 104, "center", "center", 0.5, 0.55, 0.78, 0.2
            )
        ],
    },
    {
        "language": "hi",
        "direction": "medium Hindi, two-line",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "आज अपने लिए\nथोड़ा ठहरो",
                "Noto Serif Devanagari",
                58,
                "bottom-center",
                "center",
                0.5,
                0.76,
                0.78,
                0.22,
                line_height=1.38,
            )
        ],
    },
    {
        "language": "hinglish",
        "direction": "handwritten, center-right",
        "photo_frame": 4,
        "blocks": [
            _final_block(
                "Dil ko waqt do",
                "Caveat",
                66,
                "center-right",
                "right",
                0.87,
                0.5,
                0.72,
                0.15,
                weight=500,
            )
        ],
    },
    {
        "language": "en",
        "direction": "medium sans, left aligned",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "Nothing changes\nall at once.",
                "Inter",
                76,
                "center-left",
                "left",
                0.14,
                0.52,
                0.72,
                0.22,
                weight=450,
            )
        ],
    },
    {
        "language": "mixed",
        "direction": "mixed script, restrained",
        "photo_frame": 3,
        "blocks": [
            _final_block(
                "आज feels lighter", "Inter", 60, "top-right", "right", 0.88, 0.25, 0.72, 0.14
            )
        ],
    },
    {
        "language": "hi",
        "direction": "large Hindi serif, centered",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "सुकून",
                "Noto Serif Devanagari",
                98,
                "center",
                "center",
                0.5,
                0.52,
                0.7,
                0.2,
                line_height=1.38,
            )
        ],
    },
    {
        "language": "en",
        "direction": "small, natural single line",
        "photo_frame": 1,
        "blocks": [
            _final_block(
                "slow mornings, softer thoughts",
                "Inter",
                46,
                "top-left",
                "left",
                0.13,
                0.24,
                0.78,
                0.12,
                weight=350,
            )
        ],
    },
    {
        "language": "hinglish",
        "direction": "medium handwritten, lower-left",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "Kal phir koshish karenge",
                "Caveat",
                68,
                "bottom-left",
                "left",
                0.14,
                0.77,
                0.78,
                0.16,
                weight=500,
            )
        ],
    },
    {
        "language": "en",
        "direction": "medium serif, two-line photo caption",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "The quiet parts\nstill matter.",
                "Cormorant Garamond",
                72,
                "center-left",
                "left",
                0.14,
                0.54,
                0.7,
                0.22,
            )
        ],
    },
    {
        "language": "mixed",
        "direction": "two-block, shared hierarchy",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "a little",
                "Cormorant Garamond",
                72,
                "top-left",
                "left",
                0.14,
                0.32,
                0.72,
                0.14,
                italic=True,
            ),
            _final_block(
                "घर जैसा",
                "Noto Serif Devanagari",
                54,
                "top-left",
                "left",
                0.14,
                0.41,
                0.72,
                0.15,
                line_height=1.38,
            ),
        ],
    },
    {
        "language": "hi",
        "direction": "medium Hindi, asymmetric poetry",
        "photo_frame": 7,
        "blocks": [
            _final_block(
                "धीरे चलो,\nअपने मन से।",
                "Noto Serif Devanagari",
                62,
                "bottom-left",
                "left",
                0.14,
                0.75,
                0.72,
                0.22,
                line_height=1.38,
            )
        ],
    },
    {
        "language": "en",
        "direction": "expressive sans, centered",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "Make space for\nwhat feels true.",
                "Inter",
                88,
                "center",
                "center",
                0.5,
                0.52,
                0.82,
                0.24,
                weight=550,
            )
        ],
    },
    {
        "language": "hinglish",
        "direction": "restrained handwritten, lower-center",
        "photo_frame": 8,
        "blocks": [
            _final_block(
                "thoda sa sukoon",
                "Caveat",
                58,
                "bottom-center",
                "center",
                0.5,
                0.79,
                0.74,
                0.15,
                italic=True,
            )
        ],
    },
    {
        "language": "en",
        "direction": "small italic, upper-right",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "maybe, for now",
                "Cormorant Garamond",
                48,
                "top-right",
                "right",
                0.87,
                0.24,
                0.72,
                0.12,
                italic=True,
            )
        ],
    },
    {
        "language": "en",
        "direction": "large handwritten, open composition",
        "photo_frame": 0,
        "blocks": [
            _final_block(
                "begin again",
                "Caveat",
                96,
                "center-right",
                "right",
                0.86,
                0.52,
                0.72,
                0.18,
                weight=500,
            )
        ],
    },
    {
        "language": "hi",
        "direction": "medium Hindi, right aligned",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "हर मौसम\nएक जैसा नहीं",
                "Noto Serif Devanagari",
                64,
                "center-right",
                "right",
                0.87,
                0.51,
                0.72,
                0.22,
                line_height=1.38,
            )
        ],
    },
    {
        "language": "mixed",
        "direction": "mixed language, photo caption",
        "photo_frame": 7,
        "blocks": [
            _final_block(
                "Some days बस चलते रहो.",
                "Inter",
                62,
                "bottom-center",
                "center",
                0.5,
                0.77,
                0.82,
                0.15,
            )
        ],
    },
    {
        "language": "en",
        "direction": "selective emphasis, medium serif",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "",
                "Cormorant Garamond",
                76,
                "center",
                "center",
                0.5,
                0.52,
                0.82,
                0.18,
                spans=(TextSpan("Keep the "), TextSpan("soft parts.", emphasis=True, italic=True)),
            )
        ],
    },
    {
        "language": "hinglish",
        "direction": "medium handwritten, left of center",
        "photo_frame": 4,
        "blocks": [
            _final_block(
                "Aaj kaafi hai.",
                "Caveat",
                70,
                "center-left",
                "left",
                0.14,
                0.52,
                0.72,
                0.15,
                weight=500,
            )
        ],
    },
    {
        "language": "en",
        "direction": "two-block, aligned caption hierarchy",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "The smaller things",
                "Cormorant Garamond",
                68,
                "center-left",
                "left",
                0.14,
                0.47,
                0.78,
                0.14,
            ),
            _final_block(
                "are the ones we keep.",
                "Inter",
                44,
                "center-left",
                "left",
                0.14,
                0.55,
                0.78,
                0.12,
                weight=350,
            ),
        ],
    },
    {
        "language": "hi",
        "direction": "large Hindi, single word",
        "photo_frame": 8,
        "blocks": [
            _final_block(
                "उम्मीद",
                "Noto Serif Devanagari",
                92,
                "center-right",
                "right",
                0.87,
                0.52,
                0.7,
                0.2,
                line_height=1.38,
            )
        ],
    },
    {
        "language": "hinglish",
        "direction": "medium sans, lower-center",
        "photo_frame": None,
        "blocks": [
            _final_block(
                "Hum theek ho rahe hain.",
                "Inter",
                70,
                "bottom-center",
                "center",
                0.5,
                0.77,
                0.82,
                0.15,
                weight=500,
            )
        ],
    },
]


def run_refinement_gallery(project_root: Path, output_dir: Path | None = None) -> dict[str, Any]:
    """Build a private, annotated gallery for explicit sizing and composition review."""
    destination = (
        output_dir or project_root / "references" / "reports" / "typography-gallery" / "refinement"
    )
    destination.mkdir(parents=True, exist_ok=True)
    photo_frames = _reference_frame_samples(project_root, 9)
    metadata: list[dict[str, Any]] = []
    with TypographyRenderer(project_root) as renderer:
        for index, example in enumerate(_REFINEMENT_EXAMPLES, start=1):
            example_id = f"R{index:02d}"
            blocks = []
            for block_data in example["blocks"]:
                block_values = {
                    "color": "#F4F0E8",
                    "shadow": True,
                    **block_data,
                }
                blocks.append(TextBlock(**block_values))
            spec = TypographySpec(tuple(blocks))
            overlay_path = destination / f"{example_id}-overlay.png"
            render = renderer.render(spec, overlay_path)
            background_path = destination / f"{example_id}-background.jpg"
            preview_path = destination / f"{example_id}-preview-full.jpg"
            mobile_path = destination / f"{example_id}-preview-mobile.jpg"
            source_kind = "synthetic"
            if example["background"] == "photo" and index <= len(photo_frames):
                _make_reference_crop(photo_frames[index - 1], background_path, index - 1)
                source_kind = "private reference crop, local evaluation only"
            else:
                _make_background(background_path, 1080, 1920, index + 31)
            with (
                Image.open(background_path).convert("RGBA") as background,
                Image.open(overlay_path).convert("RGBA") as text_layer,
            ):
                composite = Image.alpha_composite(background, text_layer).convert("RGB")
                composite.save(preview_path, quality=94, optimize=True)
                composite.resize((360, 640), Image.Resampling.LANCZOS).save(
                    mobile_path, quality=91, optimize=True
                )
            rows = render["blocks"]
            metadata_item = {
                "id": example_id,
                "language": example["language"],
                "category": example["category"],
                "background_source": source_kind,
                "spec": spec.to_dict(),
                "render": render,
                "actual_font_families": [row["font_family"] for row in rows],
                "actual_font_sizes_px": [row["font_size"] for row in rows],
                "positions": [
                    row["anchor"]
                    if row["anchor"] != "custom"
                    else (
                        f"custom x={row['normalized_position']['x']:.2f}, "
                        f"y={row['normalized_position']['y']:.2f}"
                    )
                    for row in rows
                ],
                "alignments": [row["alignment"] for row in rows],
                "line_counts": [row["lines"] for row in rows],
                "full_preview": preview_path.name,
                "mobile_preview": mobile_path.name,
                "overlay": overlay_path.name,
            }
            metadata.append(metadata_item)
            (destination / f"{example_id}-spec.json").write_text(spec.to_json(), encoding="utf-8")
    (destination / "gallery.json").write_text(
        json.dumps(
            {"gallery_version": 1, "sample_count": len(metadata), "examples": metadata},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_refinement_html(destination, metadata)
    sheets = _write_contact_sheets(destination, metadata)
    return {
        "output": str(destination),
        "sample_count": len(metadata),
        "valid_count": sum(item["render"]["valid"] for item in metadata),
        "photo_background_count": sum(
            "private reference" in item["background_source"] for item in metadata
        ),
        "synthetic_background_count": sum(
            item["background_source"] == "synthetic" for item in metadata
        ),
        "contact_sheets": [str(path) for path in sheets],
    }


def run_final_gallery(project_root: Path, output_dir: Path | None = None) -> dict[str, Any]:
    """Build a balanced, local-only 24-composition final review gallery."""
    destination = (
        output_dir
        or project_root / "references" / "reports" / "typography-gallery" / "final-review"
    )
    destination.mkdir(parents=True, exist_ok=True)
    photo_frames = _reference_frame_samples(project_root, 9)
    metadata: list[dict[str, Any]] = []
    with TypographyRenderer(project_root) as renderer:
        for index, example in enumerate(_FINAL_REVIEW_EXAMPLES, start=1):
            example_id = f"F{index:02d}"
            blocks = [
                TextBlock(
                    color="#F4F0E8",
                    shadow=True,
                    **block_data,
                )
                for block_data in example["blocks"]
            ]
            spec = TypographySpec(tuple(blocks))
            overlay_path = destination / f"{example_id}-overlay.png"
            render = renderer.render(spec, overlay_path)
            background_path = destination / f"{example_id}-background.jpg"
            preview_path = destination / f"{example_id}-preview-full.jpg"
            mobile_path = destination / f"{example_id}-preview-mobile.jpg"
            photo_index = example["photo_frame"]
            if photo_index is not None and photo_index < len(photo_frames):
                _make_reference_crop(photo_frames[photo_index], background_path, photo_index)
                background_source = "private reference crop, local evaluation only"
            else:
                _make_background(background_path, 1080, 1920, index + 43)
                background_source = "synthetic"
            with (
                Image.open(background_path).convert("RGBA") as background,
                Image.open(overlay_path).convert("RGBA") as text_layer,
            ):
                composite = Image.alpha_composite(background, text_layer).convert("RGB")
                composite.save(preview_path, quality=94, optimize=True)
                composite.resize((360, 640), Image.Resampling.LANCZOS).save(
                    mobile_path, quality=92, optimize=True
                )
            rows = render["blocks"]
            metadata.append(
                {
                    "id": example_id,
                    "language": example["language"],
                    "creative_direction": example["direction"],
                    "background_source": background_source,
                    "spec": spec.to_dict(),
                    "render": render,
                    "actual_font_families": [row["font_family"] for row in rows],
                    "actual_font_sizes_px": [row["font_size"] for row in rows],
                    "positions": [
                        row["anchor"]
                        if row["anchor"] != "custom"
                        else (
                            f"custom x={row['normalized_position']['x']:.2f}, "
                            f"y={row['normalized_position']['y']:.2f}"
                        )
                        for row in rows
                    ],
                    "alignments": [row["alignment"] for row in rows],
                    "line_counts": [row["lines"] for row in rows],
                    "full_preview": preview_path.name,
                    "mobile_preview": mobile_path.name,
                    "overlay": overlay_path.name,
                }
            )
            (destination / f"{example_id}-spec.json").write_text(spec.to_json(), encoding="utf-8")
    (destination / "gallery.json").write_text(
        json.dumps(
            {"gallery_version": 1, "sample_count": len(metadata), "examples": metadata},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    _write_final_html(destination, metadata)
    sheets = _write_contact_sheets(destination, metadata)
    return {
        "output": str(destination),
        "sample_count": len(metadata),
        "valid_count": sum(item["render"]["valid"] for item in metadata),
        "photo_background_count": sum(
            "private reference" in item["background_source"] for item in metadata
        ),
        "synthetic_background_count": sum(
            item["background_source"] == "synthetic" for item in metadata
        ),
        "contact_sheets": [str(path) for path in sheets],
    }


def _reference_frame_samples(project_root: Path, count: int) -> list[Path]:
    database = project_root / "data" / "references.sqlite3"
    if not database.is_file():
        return []
    uri = database.resolve().as_uri() + "?mode=ro"
    try:
        with sqlite3.connect(uri, uri=True) as connection:
            rows = connection.execute(
                "SELECT relative_path FROM reference_frames ORDER BY reference_id,timestamp_ms"
            ).fetchall()
    except sqlite3.Error:
        return []
    paths = [project_root / row[0] for row in rows]
    paths = [path for path in paths if path.is_file()]
    if not paths:
        return []
    base_indices = [round(i * (len(paths) - 1) / 11) for i in range(12)]
    selected_slots = (0, 1, 3, 4, 5, 7, 8, 10, 11)
    return [paths[base_indices[index]] for index in selected_slots[:count]]


def _make_reference_crop(source: Path, destination: Path, variation: int) -> None:
    """Crop a private frame to a photo-only region; source text remains outside the crop."""
    crops = (
        (0.0, 0.55, 1.0, 1.0),
        (0.0, 0.03, 1.0, 0.42),
        (0.02, 0.0, 0.34, 1.0),
        (0.0, 0.0, 1.0, 0.36),
        (0.16, 0.0, 0.84, 0.42),
        (0.16, 0.62, 0.84, 1.0),
        (0.0, 0.32, 1.0, 0.68),
        (0.0, 0.0, 1.0, 0.26),
        (0.0, 0.63, 1.0, 1.0),
    )
    with Image.open(source) as image:
        image = image.convert("RGB")
        width, height = image.size
        x0, y0, x1, y1 = crops[variation % len(crops)]
        left, top = round(width * x0), round(height * y0)
        right, bottom = round(width * x1), round(height * y1)
        region = image.crop((left, top, right, bottom))
        target_ratio = 9 / 16
        region_ratio = region.width / region.height
        if region_ratio > target_ratio:
            new_width = round(region.height * target_ratio)
            left = (region.width - new_width) // 2
            region = region.crop((left, 0, left + new_width, region.height))
        elif region_ratio < target_ratio:
            new_height = round(region.width / target_ratio)
            top = (region.height - new_height) // 2
            region = region.crop((0, top, region.width, top + new_height))
        region.resize((1080, 1920), Image.Resampling.LANCZOS).save(
            destination, quality=94, optimize=True
        )


def _write_refinement_html(directory: Path, metadata: list[dict[str, Any]]) -> None:
    cards = []
    for item in metadata:
        families = " + ".join(item["actual_font_families"])
        sizes = " + ".join(f"{value}px" for value in item["actual_font_sizes_px"])
        positions = "; ".join(item["positions"])
        aligns = "; ".join(item["alignments"])
        lines = " + ".join(str(value) for value in item["line_counts"])
        cards.append(
            f'<article><img src="{item["full_preview"]}" alt="Typography example {item["id"]}">'
            f"<h2>{item['id']} · {item['language']} · {html.escape(families)}</h2>"
            f"<p>{html.escape(sizes)} · {html.escape(positions)} · "
            f"{html.escape(aligns)} · {lines} lines</p>"
            f'<a href="{item["mobile_preview"]}">360 × 640 mobile preview</a></article>'
        )
    page = "<!doctype html><meta charset='utf-8'><title>Phase 4 typography refinement</title>"
    page += "<style>body{font:16px system-ui;background:#15171b;color:#f3f1ec;margin:28px}"
    page += "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:22px}"
    page += "article{background:#24272e;padding:12px;border-radius:10px}"
    page += "img{width:100%;aspect-ratio:9/16;object-fit:cover}"
    page += "h2{font-size:16px}p{line-height:1.5}</style>"
    page += "<h1>Typography refinement · 18 varied compositions</h1><main>"
    page += "".join(cards) + "</main>"
    (directory / "index.html").write_text(page, encoding="utf-8")


def _write_final_html(directory: Path, metadata: list[dict[str, Any]]) -> None:
    cards = []
    for item in metadata:
        families = " + ".join(item["actual_font_families"])
        sizes = " + ".join(f"{value}px" for value in item["actual_font_sizes_px"])
        positions = "; ".join(item["positions"])
        alignments = "; ".join(item["alignments"])
        lines = " + ".join(str(value) for value in item["line_counts"])
        cards.append(
            f'<article><img src="{item["full_preview"]}" alt="Typography composition {item["id"]}">'
            f"<h2>{item['id']} · {html.escape(item['creative_direction'])}</h2>"
            f"<p>{html.escape(item['language'])} · {html.escape(families)} · "
            f"{html.escape(sizes)} · {html.escape(positions)} · "
            f"{html.escape(alignments)} · {lines} lines</p>"
            f'<a href="{item["mobile_preview"]}">View 360 × 640 mobile preview</a></article>'
        )
    page = "<!doctype html><meta charset='utf-8'><title>Phase 4 final typography review</title>"
    page += "<style>body{font:16px system-ui;background:#15171b;color:#f3f1ec;margin:28px}"
    page += "main{display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:22px}"
    page += "article{background:#24272e;padding:12px;border-radius:10px}"
    page += "img{width:100%;aspect-ratio:9/16;object-fit:cover}"
    page += "h2{font-size:16px}p{line-height:1.5;color:#c3c8d2}</style>"
    page += (
        f"<h1>Phase 4 final review · {len(metadata)} balanced compositions</h1>"
        "<p>Local-only evaluation samples. Photo crops come from the private reference cache; "
        "no source typography or reference text is included.</p><main>"
    )
    page += "".join(cards) + "</main>"
    (directory / "index.html").write_text(page, encoding="utf-8")


def _write_contact_sheets(directory: Path, metadata: list[dict[str, Any]]) -> list[Path]:
    contact_dir = directory / "contact-sheets"
    contact_dir.mkdir(parents=True, exist_ok=True)
    label_height = 150
    tile_width, preview_height = 1080, 1920
    sheet_width = tile_width * 3
    row_height = label_height + preview_height
    paths = []
    font = ImageFont.load_default(size=26)
    for sheet_index in range((len(metadata) + 5) // 6):
        start = sheet_index * 6
        canvas = Image.new("RGB", (sheet_width, row_height * 2), "#15171b")
        draw = ImageDraw.Draw(canvas)
        for offset, item in enumerate(metadata[start : start + 6]):
            column, row = offset % 3, offset // 3
            x, y = column * tile_width, row * row_height
            families = " + ".join(item["actual_font_families"])
            sizes = " + ".join(f"{value}px" for value in item["actual_font_sizes_px"])
            positions = "; ".join(item["positions"])
            alignments = "; ".join(item["alignments"])
            line_counts = " + ".join(str(value) for value in item["line_counts"])
            labels = (
                f"{item['id']} · {item['language']} · {families}",
                f"Size: {sizes} · Position: {positions}",
                f"Align: {alignments} · Lines: {line_counts}",
            )
            draw.rectangle((x, y, x + tile_width, y + label_height), fill="#20232a")
            draw.text((x + 22, y + 10), labels[0], font=font, fill="#f3f1ec")
            draw.text((x + 22, y + 57), labels[1], font=font, fill="#c3c8d2")
            draw.text((x + 22, y + 104), labels[2], font=font, fill="#c3c8d2")
            with Image.open(directory / item["full_preview"]) as preview:
                canvas.paste(preview.convert("RGB"), (x, y + label_height))
        output = contact_dir / f"contact-sheet-{sheet_index + 1:02}.jpg"
        canvas.save(output, quality=94, optimize=True)
        paths.append(output)
    return paths


def run_benchmark(project_root: Path, repetitions: int = 18) -> dict[str, Any]:
    spec = make_spec("A new line, shaped with care.", "editorial")
    destination = project_root / "references" / "reports" / "typography-benchmark.png"
    tracemalloc.start()
    with TypographyRenderer(project_root) as renderer:
        cold_started = time.perf_counter()
        cold = renderer.render(spec, destination)
        cold_seconds = time.perf_counter() - cold_started
        warm_samples = []
        for index in range(repetitions):
            started = time.perf_counter()
            renderer.render(spec, destination.with_name(f"typography-benchmark-{index}.png"))
            warm_samples.append(time.perf_counter() - started)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return {
        "cold_render_seconds": round(cold_seconds, 4),
        "warm_render_count": repetitions,
        "warm_mean_seconds": round(sum(warm_samples) / repetitions, 4),
        "warm_min_seconds": round(min(warm_samples), 4),
        "warm_max_seconds": round(max(warm_samples), 4),
        "python_peak_traced_bytes": peak,
        "output_bytes": cold["bytes"],
        "valid": cold["valid"],
    }


def _make_background(path: Path, width: int, height: int, seed: int) -> None:
    palette = [(20, 32, 57), (74, 42, 67), (32, 73, 76), (93, 53, 38), (42, 43, 76), (24, 67, 60)]
    top = palette[(seed - 1) % len(palette)]
    bottom = palette[(seed + 2) % len(palette)]
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)
    # Geometric soft-light shapes make contrast cases without using reference media.
    draw.ellipse(
        (width * 0.58, height * 0.08, width * 1.22, height * 0.48),
        fill=tuple(min(255, v + 19) for v in top),
    )
    draw.polygon(
        [(0, height * 0.67), (width * 0.34, height * 0.54), (width * 0.57, height), (0, height)],
        fill=tuple(max(0, v - 12) for v in bottom),
    )
    image.save(path, optimize=True)


def _write_html(directory: Path, records: list[dict[str, Any]]) -> None:
    cards = []
    for item in records:
        result = item["render"]["blocks"][0]
        status = "valid" if item["render"]["valid"] else "needs review"
        cards.append(
            f'<article><img src="{item["preview"]}" '
            'alt="Synthetic background with typography sample">'
            f"<h2>{item['index']:02} · {item['category']} · "
            f"{item['language']} · {item['preset']}</h2>"
            f"<p>{item['text']}</p><small>{result['font_size']} px · "
            f"{result['lines']} lines · {status}</small></article>"
        )
    card_markup = "".join(cards)
    page = f"""<!doctype html>
        <meta charset="utf-8">
        <title>ReelStudio typography samples</title>
        <style>
        body{{font:16px system-ui;background:#15171b;color:#f3f1ec;margin:32px}}
        main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:24px}}
        article{{background:#24272e;padding:12px;border-radius:10px}}
        img{{width:100%;aspect-ratio:9/16;object-fit:cover}}
        h2{{font-size:16px}} p{{min-height:3em}} small{{color:#c3c8d2}}
        </style>
        <h1>Typography visual review · {len(records)} synthetic examples</h1>
        <p>Local-only generated samples; no reference media or network content.</p>
        <main>{card_markup}</main>"""
    (directory / "index.html").write_text(page, encoding="utf-8")
