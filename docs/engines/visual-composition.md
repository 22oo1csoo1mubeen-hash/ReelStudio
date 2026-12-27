# Phase 7 — Intelligent Visual Composition

**Status:** Completed, validated and approved by the owner on 2026-12-18. Phase 8 was subsequently completed and technically validated; personal owner review of its revised gallery is not claimed.

## Purpose

Plan readable, intentional typography layouts over a caller-selected photograph or video. Composition is an optional layer over the approved Phase 4–6 renderers. Callers can inspect a plan first, preserve manual typography, supply a focal point and protected regions, or request bounded automatic candidate evaluation.

## Implementation

- `composition/spec.py` provides a validated Python and JSON contract for photo or video inputs, text, canvas, timing, typography preferences, crop/grade/effects, motion, safe areas, focal point, caller-protected regions, diagnostics and provenance.
- `composition/analysis.py` downsizes already transformed output frames to 270 pixels wide and measures luminance, gradients and local detail. It estimates negative space, visual interest, contrast and variation across sampled times. These are visual proxies, not face, object or semantic recognition.
- `composition/engine.py` samples the same crop, color and motion transforms used by the existing renderer, forms a bounded set of layout and size candidates, and measures actual rendered text with Phase 4's local Edge renderer. Safe areas, text fit and explicit protected regions are hard constraints; contrast, negative space, temporal stability, scale fit and generalized Phase 3 aggregate evidence contribute explainable scores. Knowledge contributes only a small capped prior.
- Photo plans support the existing static or subtle-photo-motion renderer. Video plans use existing trim, playback-speed, crop and grade transforms for sample-time analysis and the existing moving-background renderer for output. Typography is rendered as a separate stationary transparent layer.
- `reel compose plan <spec.json>` reports candidates and diagnostics. `reel compose render <spec.json>` selects a measured candidate, renders the MP4 and writes a local JSON report. Relative spec paths resolve from the spec file's directory.
- Optional diagnostics include a downscaled analysis map, up to six rendered previews of feasible candidates, and machine-readable plan details.

## Local evaluation

The owner-approved gallery is stored under the Git-ignored `references/reports/composition-gallery/creative-review/` directory. It has 15 unique licensed sources: four static photo renders, four subtly animated photo renders and seven moving-footage renders. Four matched centered-baseline comparisons hold the source, text, crop, color, motion, duration and frame rate constant while changing the typography layout. Each primary output is 1080×1920, five seconds, 24 fps and validated by FFprobe and full decode. Phone-sized start, middle and end frames, provenance, per-item metrics and up to six feasible candidate alternatives are included.
V07 uses a manually specified 58px top-center line and caller-supplied protected region above a puppy's face; the analyzer does not detect subjects. Phase 7 sample contrast was below 4.5:1. Phase 8 re-rendered it with feathered treatment and measured 4.503:1 on sampled frames; this does not guarantee universal or unsampled-frame contrast.

Gallery photos reuse the approved Phase 5 licensed evaluation set; videos reuse Phase 6 sources with recorded creator attribution. The gallery and its media, provenance, reports and previews are private, local-only evaluation artifacts, not a public stock library. Phase 2 reference media is not included or transmitted. No AI calls, paid services, model downloads or new dependencies are used.

## Current limitations

- Heuristics do not recognize people, faces, objects, scene meaning, occlusion or moving-subject paths. Callers must provide protected regions when a subject must not be covered. Video checks sample discrete frames; text placement is fixed throughout the clip.
- Repeated video backgrounds inherit Phase 6's restriction: repeat the full source without trim. Trimmed segments cannot use repeat mode.
- Knowledge relationships describe this private reference collection and are uncertain associations, not evidence of engagement or causal effectiveness.
- Contrast calculations are luminance estimates and cannot replace visual judgment for every font weight, display, platform UI overlay or viewing condition.
- Phone-size previews assist review but are not a substitute for device testing. Output and report paths remain caller-controlled, and the private gallery remains Git-ignored.
- One evaluation candidate encountered an Edge screenshot timeout before cleanup handling was fixed. The failed page was not closed and the run recorded a 531.247-second planning outlier. Edge pages are now closed on both success and exception. The same case replanned in 7.917 seconds and rerendered and validated in 12.081 seconds.
- Final automated verification: `149 passed in 72.13s`; `ruff check .`, `ruff format --check .` (86 files) and `git diff --check` passed. The suite includes synthetic photo/video inference and real local FFmpeg/FFprobe integration rendering.
- The actual `reel compose plan` and `reel compose render` CLI commands were exercised against one already-approved local Phase 5 evaluation photo. The CLI found six feasible candidates; its MP4 passed validation and full decode.
- Performance on the existing Windows ARM64 laptop: the final 15-output sequential render pass took 202.558s. Full per-item render median/range was 11.761s / 8.121–17.147s. By type: static photo median 11.119s, animated photo 12.037s and moving video 12.081s. Twelve candidates were evaluated for 14 compositions; V07 used one explicit protected placement. Feasible candidates ranged from one to twelve. Only feasible alternatives are shown in previews.
- Stage medians: transformed background sampling 0.589s overall (video sampling varies by source), downscaled analysis 0.061s, candidate measurement/scoring 4.229s, selected transparent overlay 0.318s, and encode plus validation 4.537s. Traced Python peak memory was 55,990,465 bytes median and 56,411,248 bytes maximum; Edge/FFmpeg memory is excluded. Temporary candidate PNGs peaked at 930,815 bytes per plan. The private gallery and diagnostics total 88,753,512 bytes, including 43,285,224 bytes of primary MP4s.
- The verified local knowledge database currently has 120 reference sources, 1,418 observations, 184 relationships, 535 terms and 16 profiles. Centered and upper-center text placement each have four observations, while centered/center subject-placement terms have 24/20. A centered subject/alignment association has four supports. These low-support, collection-specific relationships are only capped soft guidance and do not force a layout.

## Acceptance boundary

The owner manually reviewed and approved the playable gallery on 2026-12-18. All 15 primary Reels and four matched comparisons passed FFprobe and full decode; 149 tests passed. Phase 7 is complete. Phase 8 was later authorized and does not change these approved visual compositions.
