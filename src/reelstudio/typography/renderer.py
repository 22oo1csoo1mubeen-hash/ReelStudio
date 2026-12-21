"""Edge-backed text shaping, true browser measurement and transparent PNG rendering."""

from __future__ import annotations

import html
import time
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from PIL import Image

from reelstudio.typography.fonts import FontCatalog, FontLibraryError
from reelstudio.typography.spec import TextBlock, TypographySpec, script_for


class TypographyRenderError(RuntimeError):
    """Raised for browser startup, shaping, layout or output errors."""


class TypographyRenderer:
    """Reuse a local Microsoft Edge process while isolating every render page."""

    def __init__(
        self, project_root: Path, *, channel: str = "msedge", headless: bool = True
    ) -> None:
        self.catalog = FontCatalog(project_root)
        try:
            from playwright.sync_api import Error, sync_playwright
        except ImportError as exc:
            raise TypographyRenderError(
                "Install the project environment with Playwright first."
            ) from exc
        self._playwright_factory = sync_playwright
        self._playwright = None
        self._browser = None
        self._error_type = Error
        self.channel = channel
        self.headless = headless

    def __enter__(self) -> TypographyRenderer:
        try:
            self._playwright = self._playwright_factory().start()
            self._browser = self._playwright.chromium.launch(
                channel=self.channel, headless=self.headless
            )
            return self
        except self._error_type as exc:
            self.close()
            raise TypographyRenderError(
                f"Could not launch local Edge ({self.channel}): {exc}"
            ) from exc

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        if self._browser is not None:
            self._browser.close()
            self._browser = None
        if self._playwright is not None:
            self._playwright.stop()
            self._playwright = None

    def render(self, spec: TypographySpec, output: Path) -> dict[str, Any]:
        if self._browser is None:
            raise TypographyRenderError("Use TypographyRenderer as a context manager.")
        started = time.perf_counter()
        families: set[str] = set()
        for block in spec.blocks:
            families.add(block.font_family)
            if script_for(block.content) in {"devanagari", "mixed"}:
                families.add(self.catalog.devanagari_fallback(block.font_family))
        page = None
        try:
            font_css = self.catalog.css(families)
            page = self._browser.new_page(
                viewport={"width": spec.width, "height": spec.height}, device_scale_factor=1
            )
            page.set_content(self._document(spec, font_css), wait_until="load")
            font_status = page.evaluate(
                "document.fonts.ready.then(() => ({status: document.fonts.status, "
                "faces: [...document.fonts].map(f => ({family:f.family,status:f.status}))}))"
            )
            measurements = page.evaluate(_MEASURE_SCRIPT)
            output.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(output), omit_background=True, animations="disabled")
        except (self._error_type, OSError, FontLibraryError) as exc:
            raise TypographyRenderError(f"Typography rendering failed: {exc}") from exc
        finally:
            if page is not None:
                try:
                    page.close()
                except self._error_type:
                    pass
        try:
            with Image.open(output) as image:
                image.load()
                if image.size != (spec.width, spec.height) or image.mode != "RGBA":
                    raise TypographyRenderError(
                        f"Expected {spec.width}x{spec.height} RGBA PNG; "
                        f"got {image.size} {image.mode}."
                    )
        except OSError as exc:
            raise TypographyRenderError(f"Rendered file is not a valid PNG: {exc}") from exc
        safe = asdict(spec.safe_area)
        subpixel_tolerance = 1.0
        for measurement in measurements:
            block = spec.blocks[measurement["index"]]
            measurement["requested_font_size"] = block.font_size
            measurement["fit_mode"] = block.fit_mode
            measurement["font_family"] = block.font_family
            measurement["alignment"] = block.align
            measurement["anchor"] = block.anchor
            measurement["normalized_position"] = {"x": block.x, "y": block.y}
            measurement["outside_safe_area"] = (
                measurement["bounds"]["x"] < spec.width * safe["left"] - subpixel_tolerance
                or measurement["bounds"]["y"] < spec.height * safe["top"] - subpixel_tolerance
                or measurement["bounds"]["right"]
                > spec.width * (1 - safe["right"]) + subpixel_tolerance
                or measurement["bounds"]["bottom"]
                > spec.height * (1 - safe["bottom"]) + subpixel_tolerance
            )
            measurement["script"] = script_for(block.content)
            measurement["coverage"] = self.catalog.coverage(
                block.font_family,
                block.content,
            )
        return {
            "output": str(output),
            "width": spec.width,
            "height": spec.height,
            "mode": "RGBA",
            "format": "PNG",
            "bytes": output.stat().st_size,
            "render_seconds": round(time.perf_counter() - started, 4),
            "channel": self.channel,
            "font_status": font_status,
            "blocks": measurements,
            "valid": all(
                not block["overflow"]
                and not block["outside_safe_area"]
                and block["coverage"]["supported"]
                for block in measurements
            ),
        }

    def measure_many(self, specs: Sequence[TypographySpec]) -> list[dict[str, Any]]:
        """Measure independent candidate layouts in one isolated browser page."""
        if self._browser is None:
            raise TypographyRenderError("Use TypographyRenderer as a context manager.")
        if not specs:
            return []
        width, height, safe_area = specs[0].width, specs[0].height, specs[0].safe_area
        if any(
            (item.width, item.height, item.safe_area) != (width, height, safe_area)
            for item in specs
        ):
            raise TypographyRenderError(
                "Batched typography candidates must share one canvas and safe area."
            )
        blocks = tuple(block for item in specs for block in item.blocks)
        families: set[str] = set()
        for block in blocks:
            families.add(block.font_family)
            if script_for(block.content) in {"devanagari", "mixed"}:
                families.add(self.catalog.devanagari_fallback(block.font_family))
        page = None
        started = time.perf_counter()
        safe = asdict(safe_area)
        enriched: list[dict[str, Any]] = []
        try:
            font_css = self.catalog.css(families)
            page = self._browser.new_page(
                viewport={"width": width, "height": height}, device_scale_factor=1
            )
            for start_index in range(0, len(blocks), 12):
                block_chunk = blocks[start_index : start_index + 12]
                combined = TypographySpec(
                    block_chunk, width=width, height=height, safe_area=safe_area
                )
                page.set_content(self._document(combined, font_css), wait_until="load")
                font_status = page.evaluate(
                    "document.fonts.ready.then(() => ({status: document.fonts.status, "
                    "faces: [...document.fonts].map(f => ({family:f.family,status:f.status}))}))"
                )
                measurements = page.evaluate(_MEASURE_SCRIPT)
                for block, measurement in zip(block_chunk, measurements, strict=True):
                    measurement["requested_font_size"] = block.font_size
                    measurement["fit_mode"] = block.fit_mode
                    measurement["font_family"] = block.font_family
                    measurement["alignment"] = block.align
                    measurement["anchor"] = block.anchor
                    measurement["normalized_position"] = {"x": block.x, "y": block.y}
                    measurement["outside_safe_area"] = (
                        measurement["bounds"]["x"] < width * safe["left"] - 1.0
                        or measurement["bounds"]["y"] < height * safe["top"] - 1.0
                        or measurement["bounds"]["right"] > width * (1 - safe["right"]) + 1.0
                        or measurement["bounds"]["bottom"] > height * (1 - safe["bottom"]) + 1.0
                    )
                    measurement["script"] = script_for(block.content)
                    measurement["coverage"] = self.catalog.coverage(
                        block.font_family, block.content
                    )
                    measurement["batch_font_status"] = font_status
                    enriched.append(measurement)
        except (self._error_type, OSError, FontLibraryError) as exc:
            raise TypographyRenderError(f"Typography candidate measurement failed: {exc}") from exc
        finally:
            if page is not None:
                try:
                    page.close()
                except self._error_type:
                    pass
        result: list[dict[str, Any]] = []
        offset = 0
        elapsed = round(time.perf_counter() - started, 4)
        for spec in specs:
            candidate_blocks = enriched[offset : offset + len(spec.blocks)]
            offset += len(spec.blocks)
            result.append(
                {
                    "width": width,
                    "height": height,
                    "mode": "measured",
                    "format": None,
                    "render_seconds": elapsed,
                    "blocks": candidate_blocks,
                    "valid": all(
                        not block["overflow"]
                        and not block["outside_safe_area"]
                        and block["coverage"]["supported"]
                        for block in candidate_blocks
                    ),
                }
            )
        return result

    def _document(self, spec: TypographySpec, font_css: str) -> str:
        background = "transparent" if spec.background == "transparent" else spec.background
        blocks = "".join(
            _block_markup(block, index, spec) for index, block in enumerate(spec.blocks)
        )
        return f"""<!doctype html><html><head><meta charset="utf-8"><style>
            {font_css}
            *{{box-sizing:border-box}}
            html,body{{margin:0;width:{spec.width}px;height:{spec.height}px;
                overflow:hidden;background:{background}}}
            .stage{{position:relative;width:{spec.width}px;height:{spec.height}px;overflow:hidden}}
            .text-block{{position:absolute;white-space:pre-wrap;overflow-wrap:anywhere;
                line-height:var(--line-height);text-align:var(--align);color:var(--color);
                font-family:var(--stack);font-size:var(--size);font-weight:var(--weight);
                font-style:var(--style);
                letter-spacing:var(--spacing);text-shadow:var(--shadow);
                -webkit-text-stroke:var(--stroke);font-synthesis:none;
                font-optical-sizing:auto;font-kerning:normal;font-variant-ligatures:normal;}}
            .emphasis{{font-weight:750}}
            span{{white-space:inherit}}
        </style></head><body><main class="stage">{blocks}</main></body></html>"""


def _block_markup(block: TextBlock, index: int, spec: TypographySpec) -> str:
    script = script_for(block.content)
    if block.spans:
        content = "".join(_span_markup(block, span) for span in block.spans)
    else:
        content = html.escape(block.text)
    anchor_x = (
        "0%"
        if block.anchor == "custom" or block.anchor.endswith("left")
        else "-100%"
        if block.anchor.endswith("right")
        else "-50%"
    )
    anchor_y = (
        "0%"
        if block.anchor.startswith("top") or block.anchor == "custom"
        else "-50%"
        if block.anchor.startswith("center")
        else "-100%"
    )
    shadow = "0 1px 8px rgba(0,0,0,.34)" if block.shadow else "none"
    stroke = f"{block.stroke_width}px {block.stroke or 'transparent'}"
    style = (
        f"left:{block.x * spec.width}px;top:{block.y * spec.height}px;"
        f"transform:translate({anchor_x},{anchor_y});"
        f"width:{block.width * spec.width}px;height:{block.height * spec.height}px;"
        f"--size:{block.font_size}px;--weight:{block.weight};--line-height:{block.line_height};"
        f"--style:{'italic' if block.italic else 'normal'};"
        f"--align:{block.align};--color:{block.color};--spacing:{block.letter_spacing}px;"
        f"--shadow:{shadow};--stroke:{stroke};--stack:{_css_stack(block.font_family, script)}"
    )
    return (
        f'<div class="text-block" id="block-{index}" '
        f'data-min="{block.min_font_size}" data-max="{block.max_font_size}" '
        f'data-size="{block.font_size}" data-fit="{block.fit_mode}" '
        f'style="{style}">{content}</div>'
    )


def _span_markup(block: TextBlock, span: Any) -> str:
    emphasis = "emphasis" if span.emphasis else ""
    color = html.escape(span.color or block.color)
    weight = span.weight or (max(block.weight, 750) if span.emphasis else block.weight)
    italic = "italic" if span.italic or block.italic else "normal"
    return (
        f'<span class="{emphasis}" style="color:{color};font-weight:{weight};'
        f'font-style:{italic}">{html.escape(span.text)}</span>'
    )


def _css_stack(primary: str, script: str) -> str:
    escaped = primary.replace("'", "")
    if script in {"devanagari", "mixed"}:
        fallback = (
            "Noto Sans Devanagari"
            if "Sans" in primary or primary == "Inter"
            else "Noto Serif Devanagari"
        )
        return f"'{escaped}','{fallback}',Nirmala UI,Mangal,sans-serif"
    return f"'{escaped}',Arial,sans-serif"


_MEASURE_SCRIPT = """() => [...document.querySelectorAll('.text-block')].map((el,index)=>{
  const min=Number(el.dataset.min), max=Number(el.dataset.max);
  const requested=Number(el.dataset.size), mode=el.dataset.fit;
  let lo=min, hi=requested, best=requested;
  if(mode==='shrink'){best=min;}
  if(mode==='grow'){lo=requested;hi=max;best=requested;}
  while(mode!=='fixed' && lo<=hi){
    const mid=Math.floor((lo+hi)/2);
    el.style.setProperty('--size',mid+'px');
    if(el.scrollHeight<=el.clientHeight+1 && el.scrollWidth<=el.clientWidth+1){
      best=mid;lo=mid+1;
    }else{hi=mid-1;}
  }
  el.style.setProperty('--size',best+'px');
  const r=el.getBoundingClientRect();
  const range=document.createRange();
  range.selectNodeContents(el);
  const lines=new Set([...range.getClientRects()].map(x=>Math.round(x.top)));
  const overflow=el.scrollHeight>el.clientHeight+1||el.scrollWidth>el.clientWidth+1;
  const b=range.getBoundingClientRect();
  return {index,font_size:best,lines:lines.size,overflow,
    bounds:{x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height},
    text_bounds:{x:b.x,y:b.y,right:b.right,bottom:b.bottom,width:b.width,height:b.height}};
})"""
