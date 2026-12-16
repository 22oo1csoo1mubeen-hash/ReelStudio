# Phase 4 typography engine

Phase 4 was completed and approved by the project owner on 2026-12-16. The engine creates transparent RGBA text overlays with the existing local
Microsoft Edge installation through Playwright. It does not render backgrounds or complete Reels and does not call an AI
provider or network service at runtime.

## Use

```powershell
reel typography fonts
reel typography presets
reel typography knowledge
reel typography render "Somewhere between hello and home, I found you." --preset editorial
reel typography validate .\spec.json
reel typography render-spec .\spec.json --output .\overlay.png
reel typography gallery
reel typography refinement-gallery
reel typography final-gallery
reel typography benchmark --repetitions 18
```

The default render and gallery destinations are under the Git-ignored `references/reports/` folder. Custom `--output`
paths are available for renders and galleries. A specification can be authored as JSON, or built with the Python API:

```python
from reelstudio.typography.presets import make_spec
from reelstudio.typography.renderer import TypographyRenderer

spec = make_spec("धीरे चलो, लेकिन अपने रास्ते पर।", "hindi-sans")
with TypographyRenderer(project_root) as renderer:
    result = renderer.render(spec, project_root / "references/reports/hindi.png")
```

Specs support canvas dimensions, normalized safe areas, multiple positioned blocks, nine named anchors plus normalized
custom coordinates, alignment, width/height, fixed/shrink/grow fit modes, line height, weights, italic style, color,
shadow, stroke and rich spans. Shrink is the default and never increases the requested size; fixed preserves the exact
size; grow is opt-in. Text is escaped and rendered only as text;
HTML, CSS, script and arbitrary browser content are not accepted as input. Unicode grapheme boundaries may not be split
between rich spans. Letter spacing is rejected for Devanagari. Unknown glyph coverage and overflow fail validation.

The renderer waits for actual browser font loading, measures laid-out text in Edge, and records pixel bounds, line count,
requested and chosen size, script, font coverage, safe-area status, duration and output size.
The PNG is validated as exact-size RGBA. The safe-area status is reported so composition can be adjusted; the renderer
does not silently move text to a different anchor.

## Font and language policy

The small offline font library contains Inter, Cormorant Garamond, Caveat, Noto Sans Devanagari and Noto Serif Devanagari.
Each family has its upstream SIL Open Font License 1.1 notice, source URL/revision, variable-weight range and checked file
hash in `assets/fonts/library/manifest.json`. The bundled font binaries and license notices are redistributable under
the OFL; no Windows system fonts are copied. Windows Nirmala UI/Mangal are named only as optional runtime fallbacks.
Do not modify and redistribute font files without observing the OFL reserved-name and notice requirements.

Latin, Devanagari and mixed text are detected locally. Devanagari uses an appropriate bundled Noto fallback after the
selected display family, then Windows fallback families. Both selected and bundled fallback fonts are embedded locally
in the browser document. Browser font shaping performs conjunct formation and mark
placement. The manifest cmap check identifies unsupported characters, but character coverage alone cannot guarantee
good shaping or native proofreading; visual inspection is still required.

## Creative knowledge

`reel typography knowledge` reads generalized typography terms and structured relationships from the existing local
Phase 3 aggregate database. It reports support and confidence metadata with explicit collection-specific limitations.
The engine does not hardcode reference quotes, map emotion to one font, assert quality from frequency, or update the
private knowledge base. Curated presets are editable starting points, not a recommendation ranking.

## Visual review and privacy

`reel typography gallery` produces 18 synthetic original examples across English, Hindi, Roman-script Hinglish and mixed
scripts, with synthetic backgrounds for contrast inspection. PNG overlays, preview backgrounds, gallery HTML/JSON and
benchmark outputs are private local artifacts under `references/reports/` and are excluded from Git. The original gallery
and automated test fixtures do not use reference media.

`reel typography refinement-gallery` produces a separate 18-example review set at
`references/reports/typography-gallery/refinement/`. It includes full-resolution and 360×640 previews, local-only crops
from eight of the user's existing reference video frames where those crops omit visible source text, plus ten synthetic
backgrounds. One unsuitable text-bearing crop was replaced with a synthetic scene. Its three 3240×4140 contact sheets
place each example's ID, language, font family, rendered size, position, alignment and line count outside the preview.
The source frames are read from the ignored local frame cache and are not copied to Git. All 18 renders passed browser
layout and safe-area validation. The examples span actual sizes 34–128 px, 1–4 lines, three alignments, named and custom
positions, and independent multi-block sizing. Fixed-size examples rendered at their requested sizes. Small 34–36 px
examples remain intentionally subtle at 360×640; their legibility should be judged in the target viewing context.

`reel typography final-gallery` creates the consolidated 24-composition review at
`references/reports/typography-gallery/final-review/`. It combines suitable directions from both earlier galleries
and uses new text/configurations where needed to balance scale and composition. The set includes 10 photo-backed
previews from six visually checked, text-free private reference crops and 14 synthetic backgrounds. It includes small,
medium and expressive sizes (44–104 px in this selection), centered and asymmetric placements, one- and two-line
examples, English, Hindi, Hinglish and mixed scripts, serif, sans, italic and handwritten families, selective emphasis,
and multi-block hierarchy. The examples are curated visual studies, not presets or recommended size distributions.
Every sample has a 1080×1920 preview, a 360×640 mobile preview and an RGBA overlay; four contact sheets show six
examples each. All 24 renders passed measured overflow and safe-area checks, and explicit sizes were preserved. Mobile
preview checks show the selected small examples remain readable at 360×640, though real-device contrast and viewing
conditions still affect legibility.

The final gallery reuses only local private reference crops for internal review. Crops containing existing text are
excluded. The output directory, source media and generated files remain Git-ignored. No AI/API request or external media
download is used.

Phase 3 aggregate typography terms support center alignment (79 references), left alignment (8), serif category (57)
and sans serif category (21). These are descriptive support counts, not design rankings. The records do not contain
collection-wide pixel font sizes, measured text-block dimensions, line counts, text density, negative-space measurements,
or comprehensive weight/emphasis measurements. A local spot-check of 12 cached video frames found multiple small,
caption-like placements over imagery; this qualitative sample does not establish a collection-wide rule. The gallery
uses these findings to include restrained sizes, off-center placements and varied alignment without claiming measured
reference dimensions or copying reference text/designs.

The refinement regression result is 113 passing tests, with Ruff lint and formatting checks and `git diff --check`
passing. The final gallery was also validated across all 24 browser renders. Generated galleries, contact sheets,
overlays, private sources and test artifacts remain Git-ignored.

Text blocks have no time coordinate or animation contract. A future renderer can use `blocks`, `anchor`/`x`/`y`, and
the existing block styles as layout inputs when it adds timed appearance. Phase 4 does not animate text.

Phase 4 completion evidence: the project owner approved the consolidated 24-composition gallery on 2026-12-16; the
complete project suite passed 113 tests; Ruff lint, formatting, and Git diff checks passed. See `docs/PROGRESS.md` for
the local benchmark and detailed validation record. Phase 5 uses these PNG overlays as an independent text layer.
