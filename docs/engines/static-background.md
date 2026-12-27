# Static Background Renderer (Phase 5)

Phase 5 adds a local still-photo-to-Reel pipeline. The project owner reviewed and approved the actual creative gallery
on 2026-12-17. Phase 6 (moving footage) is next and has not started.

## Pipeline

`ReelRenderSpec` validates the JSON/Python render contract. `images.py` loads and validates JPEG, PNG and WebP inputs,
corrects EXIF orientation, composites transparency over a supplied background colour, attempts ICC-to-sRGB conversion,
and resizes with Lanczos. It crops to the requested aspect ratio without stretching. The prepared photo is graded once;
for animation, background frames are generated one at a time. The renderer composites the already-rendered Phase 4
transparent RGBA overlay after each background frame, streams RGB frames to FFmpeg, writes a cover from frame zero, and
publishes files only after FFprobe and full decode validation.

The architecture is split across:

- `spec.py`: crop, grade, effect, motion and render specifications with input bounds.
- `images.py`: safe image loading, orientation, crop, protected-region checks and photo-only processing.
- `engine.py`: one-frame-at-a-time composition, FFmpeg H.264 encoding, cover and private metadata.
- `tools.py`: existing FFmpeg/FFprobe discovery and verification of CPU `libx264`.
- `validation.py`: FFprobe stream, frame, dimensions, rate, duration and decode checks plus decoded-frame static/motion
  comparison.
- `knowledge.py`: read-only summary of generalized Phase 3 background, composition, aesthetic and motion evidence. It
  does not choose a creative direction.
- `gallery.py`: local internal evaluation clips, covers, specs, contact sheet and a browser-playable HTML index.
- `quality_refinement.py`: private source-to-MP4 comparison gallery for licensed evaluation photos, crop stages,
  x264 quality settings and a motion sample.

## Image and crop behavior

Inputs must be non-empty JPEG, PNG or WebP files no larger than 100 MiB and 60 megapixels. The configured output canvas
defaults to 1080x1920, 30 fps and 5 seconds. Dimensions must be even, no larger than 4320x7680/33 MP; duration is
1–60 seconds, frame rate 1–60, and a render is capped at 1800 frames. The output is silent H.264 MP4, `yuv420p`,
square-pixel, BT.709 tagged and fast-start enabled.

Crop strategies are center, anchor, focal point and explicit normalized ROI. Protected source regions use normalized
coordinates and constrain crop and animation placement; impossible combinations fail with an actionable error. The
metadata records the actual pixel crop, crop dimensions, source-to-output pixel ratios and worst effective ratio after
motion. Low-resolution upscaling produces a warning by default; an explicit minimum ratio can reject a source below a
caller's threshold. These measurements do not claim to restore missing detail. No subject detector or automatic
background-aware text placement is implemented. Supplied focal data is an explicit user instruction, not a detected
semantic subject.

## Photo processing and motion

Color controls are optional: brightness, contrast, saturation, exposure, warmth, highlights, shadows and gamma. Optional
effects are vignette, deterministic fine grain, gentle softening and a color overlay. Defaults leave the photo unchanged.
The transparent text layer is never subjected to these photo adjustments.

H.264 encoding defaults to x264 CRF 19 with the `veryfast` preset and `yuv420p`. The local renderer accepts a CRF
override (0–51); the quality gallery compares CRF 16, 18, 19, 20 and 23 on the same photo. Generated render metadata
records the encoder and CRF. The default photo path uses one Lanczos downscale before encoding; animated zoom resamples
the prepared frame per output frame. Source crop and maximum-motion ratios make the available pixel detail explicit.

Static mode produces the same background frame for the full duration; validation compares decoded frames within a small
codec tolerance. Explicit motion supports slow zoom in/out, horizontal or vertical pan, and combined zoom-pan, with
bounded 1.0–1.16 scale, normalized focal endpoints and linear/ease-in-out timing. Protected regions are checked at every
generated frame. Text is composited after the moving background and therefore remains fixed in canvas coordinates.

## Typography and knowledge

Pass a Phase 4 RGBA PNG overlay through `overlay`. The engine requires exact canvas dimensions and never rescales,
reflows or animates it. Existing Phase 4 font, language, fit, placement, block and safe-area decisions stay in the overlay.
Use a structured Phase 4 typography render first when an overlay is not already available. This keeps photo rendering
independent from typography generation while preserving all existing English, Hindi, Hinglish, mixed-script and rich
text support.

`reel static knowledge` reads aggregate Phase 3 records locally and labels them as descriptive support, not proof of
effectiveness or causal guidance. The renderer remains usable without this query.

## CLI

```powershell
reel static inspect path\to\photo.jpg
reel static knowledge --limit 60
reel static render path\to\render-spec.json
reel static validate path\to\render-spec.json
reel static gallery --output path\to\private\integration-gallery
reel static quality-gallery --output path\to\private\quality-gallery
reel static benchmark --gallery path\to\completed\gallery
```

Paths in a render JSON file are resolved relative to that JSON file. The JSON supports source, output, overlay, dimensions,
duration, frame rate, background color, source-use/provenance, crop, grade, effects, motion and explicit overwrite. Unknown
fields and invalid ranges are rejected. Existing outputs are never overwritten by default.

The benchmark command summarizes measured render time and file sizes saved by a completed local gallery. Per-render
metadata includes encode and total elapsed time, input/output bytes, frame count, raw frame byte size and the
one-frame-at-a-time strategy. A raw 1080x1920 RGB frame is 6,220,800 bytes (~5.93 MiB); this is a buffer-size measure,
not a claim about total process peak memory. A separate Windows working-set sample of the Python renderer plus its
FFmpeg child reported 389.9 MiB static and 390.1 MiB animated. PowerShell sampled every 75 ms across one four-second,
1080x1920/24-fps render; this approximate process working set can miss shorter peaks and is specific to this
machine/build.

## Gallery and current evidence

Earlier 12-clip integration and 13-clip source-quality galleries were preliminary internal evaluations. Their generated
videos, previews, crops and evaluation photos were removed on the owner's request because they were not accepted. The
approved 15-clip creative review is the only retained Phase 5 gallery. Historical CRF measurements are preserved in its
technical-comparisons section; the retired gallery files are not required to view those summary figures.

## Tests and known limits

Automated fixtures are synthetic. Integration tests exercise the actual installed FFmpeg/FFprobe and decode real MP4s.
Validation covers image aspect ratios, EXIF, alpha compositing, crop/focal/protected-region rules, optional effects,
static output, motion output, fixed overlay compositing, cover creation and output refusal. Subject preservation is only
guaranteed for supplied protected regions; no automatic visual-interest or semantic heuristic is claimed. There is no
audio, moving-footage input, asset discovery, production publishing, automatic background-aware placement or autonomous
creative selection in this phase.

The consolidated creative review is at `references/reports/static-renderer-gallery/creative-review/`. It contains
15 distinct Pexels photographs, each used once in a five-second 1080x1920/24-fps MP4. Nine are static and six have a
subtle 1.04x zoom. Each sample has an original Phase 4 overlay, a separate background-only crop, page-level provenance,
render metadata and technical validation. All 15 passed FFprobe/full decode and typography overflow/safe-area checks;
all have at least 1.0 effective source pixels per output pixel. Exact source hashes are unique; the minimum 64x64 gray
thumbnail mean absolute difference is 0.13337 against the documented near-duplicate threshold of 0.06. That simple
distance check is supplemented by visual inspection and is not a general image-similarity guarantee. Its technical
comparisons page retains a concise CRF summary table; deleted videos and source photos are not needed to review it.

The user visually reviewed the earlier technical quality gallery and requested more Reel-like creative diversity. The
new selection was compared against a representative local Phase 2/3 sample and a focused public research note; neither
source corpus establishes which aesthetic performs best. Pexels pages identify each photographer and show the listing
as free. The private manifest stores the page URL, source dimensions, downloaded dimensions, SHA-256 and license URL.
The photos remain local evaluation assets; do not treat this gallery as an approved production asset library.

The final creative gallery was approved by the owner on 2026-12-17. Phase 5 is completed and checkpointed. The direct
Phase 5 `ReelRenderSpec` retains its frame-zero cover default for backward compatibility; the Phase 8 unified renderer
sets a representative midpoint cover unless the caller supplies another timestamp. Phase 8 is complete and technically
validated; personal owner review of its revised private gallery is not claimed.
