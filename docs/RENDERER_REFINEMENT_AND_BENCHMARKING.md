# Phase 8 — Renderer Refinement, Optimization and Benchmarking

## Status

Phase 8 and Stage 2 are complete and technically validated. The revised gallery was generated and checked at mobile
size; this does not claim the owner personally reviewed the revised outputs. Phase 9 has not started and is not
authorized. No AI service, media download, added dependency or paid service was used; additional expenditure was $0.

## Unified rendering interface

`src/reelstudio/rendering/unified.py` exposes `ReelRenderer` and `STANDARD_REEL_PROFILE`. It accepts a validated
`CompositionSpec` and coordinates the existing composition analysis, Phase 4 typography renderer, optional visual
treatment, one of the Phase 5/6 renderers, cover generation and output validation. The caller supplies the background
asset, text or manual typography and any explicit creative constraints. It does not need to dispatch to a photo or video
implementation itself.

```python
from pathlib import Path

from reelstudio.composition import CompositionSpec
from reelstudio.rendering import ReelRenderer

request = CompositionSpec(
    source=Path("assets/my-background.jpg"),
    output=Path("output/my-reel.mp4"),
    background_type="photo",  # also "video"; photo MotionSpec can enable subtle animation
    text="A little room to breathe.",
)
with ReelRenderer(Path.cwd()) as renderer:
    result = renderer.render(request)
```

The matching CLI command is `reel render reel path\to\composition.json`. Existing `reel static render`, `reel video
render`, and `reel compose plan/render` commands remain supported. The unified standard profile is 1080x1920, 30 fps,
silent MP4, H.264, yuv420p, CRF 19 and the existing CPU `veryfast` encoder preset. Duration is caller-configurable. The
composition spec retains explicit resolution, frame-rate, duration, crop, grade, effects, motion, typography, text
placement and cover-time overrides. The unified profile chooses a midpoint cover when no timestamp is supplied; direct
Phase 5 and Phase 6 interfaces retain their prior defaults.

## Measured refinements

- Composition candidates (bounded by `max_candidates`) now share one isolated Edge page for browser measurement instead
  of separately rendering a PNG for every candidate. Diagnostic images are generated only for the six highest-scoring
  feasible candidates when diagnostics were requested. Scoring inputs, fit checks, safety constraints and the selected
  typography output remain unchanged.
- Font data bytes and parsed glyph cmap coverage are cached by path with file size/mtime invalidation. The cache is
  process-local and does not bypass font checksum/provenance verification in the catalog's explicit listing operation.
- Python `tracemalloc` is stopped reliably after composition planning even when planning raises an exception.
- The unified profile selects a midpoint cover for static/animated photographs as well as moving footage. Direct legacy
  renderer interfaces retain their established cover defaults; explicit timestamps remain available.
- The existing renderers remain responsible for sequential encoding, atomic temporary MP4 handling, FFprobe checks,
  full decode and clean-up on failure. No parallel FFmpeg processes or additional image transforms were introduced.

## Aesthetic refinement

- Automatic contrast selects the least opaque readability scrim that reaches its sampled target under a 0.6 cap.
  Its rounded mask has a 32 px Gaussian feather; caller-provided protected regions remain checked.
- Calm, high-contrast backgrounds can omit text shadow. Remaining shadows use `0 1px 8px rgba(0,0,0,.34)`.
- Minimal text uses 0.88 of its content-based base size. P03/A03 are 79 px at 1080x1920 (about 26 px at 360x640).
  Script-sensitive and multiline line heights are slightly more open; letter spacing remains unchanged.
- Automatic font selection gets a small soft serif preference on calm open regions and sans preference on complex/tight
  regions. Explicit font settings are preserved. No placement is forced. The 15 placements include six top-center,
  three bottom-left, two bottom-center, two top-right, one top-left and one center.
- P01 now has an alternate bottom-left composition without the hard subtitle panel. A02's shadow is omitted on its
  calm bright background. V07 retains its explicit 58 px top-center placement; its final treatment uses 0.414 opacity
  and samples 4.503:1 against the 4.5:1 target. Its encoded mobile preview has no visible rectangular block.
- Five before/after comparisons (P01, A02, P03, A03 and V07) are included. Forty-five actual encoded frames from the
  15 primary Reels were inspected at start, midpoint and end at 360x640.

## Benchmark method and results

The baseline and refined passes used the same 15 unique, licensed evaluation assets, source hashes, original text,
composition settings, 1080x1920 canvas, 30 fps, durations, 12-candidate limit and five temporal samples. Both passes ran
sequentially on the owner's Windows ARM64 laptop using installed Edge/Playwright and FFmpeg 9.1/FFprobe. Five inputs
used static photos, five used photos with subtle 1.035x zoom and five used moving footage. English, Hindi and Hinglish
copy, short and multiline text, and 5–8 second durations are represented. Every final output passed FFprobe and full
decode; no case was rejected.

| Background type | Baseline median | Refined median | Median change |
| --- | ---: | ---: | ---: |
| Static photo (n=5) | 14.15 s | 7.77 s | 45.1% faster |
| Animated photo (n=5) | 13.48 s | 11.21 s | 16.8% faster |
| Moving video (n=5) | 15.24 s | 12.56 s | 17.5% faster |
| All cases (n=15) | 14.15 s | 10.34 s | 27.0% faster median |

Sequential total was 227.47 s before and 196.88 s after refinement (13.5% lower). Mean changed from 15.16 s to 13.13 s.
The final per-case range was 6.43–47.01 s. V05 was slowest at 47.01 s versus its 30.74 s baseline; V02 also ran slower
than baseline. Their background sampling/transform and encode/validation stages account for most of the increase. The
other 13 cases were faster. Output byte sizes differ slightly because rendered frames and composition changed while
encoder settings stayed unchanged. Batch typography measurement median was about 0.5 s, versus 6.026 s median summed
candidate measurement/render time in the baseline. These measurements are machine- and asset-specific.

The aesthetic refinement intentionally changed selected layouts or treatments where their background evidence
supported it. The final report preserves complete candidate and selected-composition evidence for comparison.

The reports are local-only under `references/reports/renderer-phase8/`: `baseline-benchmark.json`,
`final-benchmark.json`, `benchmark-cases.json`, resumable progress files, and `final/`. `final/index.html` is the
playable 15-Reel gallery and `final/validation-report.md` is its concise validation record. Cover comparison images show
the baseline first-frame photo cover beside the refined unified-profile midpoint cover. Moving-video covers were already
midpoint-selected by the Phase 7 composition path, so no redundant before/after video cover claim is made.

Planning Python allocation is recorded with `tracemalloc`. Peak memory including the Edge and FFmpeg child-process
working sets, and peak temporary disk use, were not reliably sampled in this run. The summary records successful output
sizes; it does not present these as peak disk usage.

## Reliability and known limits

- The API requires an existing supported image/video and supplied creative input; it does not discover backgrounds or
  generate original copy.
- Visual composition remains heuristic. There is no automatic face/object/subject detection or tracking. Video layouts
  use discrete temporal samples and remain fixed for playback; caller-provided protected regions remain the hard
  constraints.
- Existing limitations remain: V07 met the sampled target in the final render, but universal and unsampled-frame
  contrast success is not claimed. HDR tone mapping is unsupported. Repeated video
  loops use the complete source and a hard cut, not a seamless transition.
- Font glyph coverage does not guarantee perfect shaping for every typeface/text combination. Existing layout, glyph,
  safe-area, crop-quality and render validation errors remain explicit.
- A benchmarked language label indicates the test text family (English, Hindi or Hinglish); the benchmark does not
  establish that every font/style is equally suitable for every background or language.

## Verification

- Complete suite: `154 passed` (including real-render integration and optimization regression tests).
- Ruff lint: `All checks passed!`
- Ruff format: `88 files already formatted`
- `git diff --check`: passed.
- Final gallery: 15/15 primary MP4s and supplemental V07 passed FFprobe and full decode; 1080x1920, 30 fps, silent H.264/yuv420p outputs.
- Revised gallery owner review is not claimed. Private media, gallery and benchmark files remain Git-ignored.

## Future integration

Future creative-intelligence modules should call `ReelRenderer` with a validated `CompositionSpec` and rely on its
structured composition/render result. They should keep content generation, asset selection, provider policy, provenance
and creative constraints outside this rendering boundary. Do not bypass output validation or assume visual heuristics
prove that a layout is semantically appropriate. Phase 8 is completed and technically validated; Phase 9 remains unstarted.
