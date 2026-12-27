# Phase 17 — Automated Quality Assessment Engine

**Status: Completed for development and owner-approved (2026-12-24).** This does not mean the
system is production-ready. Phase 18 ranking, candidate selection and regeneration have not started.

## Assessment contract

`reelstudio.quality` is a local deterministic assessor. It separates pre-render and post-render
checks, records evidence, confidence, applicability and structured feedback, and keeps creative
quality, technical validity, originality and production eligibility as independent outcomes. A
required missing check yields `review_required`; optional unknowns remain `not_assessed` and do not
block a result. A critical failure cannot be hidden by the dimension score. Scores summarize only
measured/applicable checks and include assessment coverage; they do not predict engagement or human
creative quality.

Statuses are `pass`, `warning`, `review_required`, `fail` and `not_assessed`. Applicability is
`required`, `optional`, `not_applicable` or `unassessed`. Feedback includes candidate ID, component,
issue code, evidence, confidence, suggested action, rerender/new-content need, owner review and
production restriction.

## Evidence association

`QualityEvidence` links an exact candidate and brief to its composition report, renderer manifest,
background provenance and encoded MP4. The builder verifies candidate/brief identity, text equality,
resolved source paths and output file size, then hashes the brief, text, composition, manifest,
background and encoded bytes. Stored evidence verification rejects later changes to these linked
artifacts. A measurement timestamp is retained. Composition-time background and contrast values are
identified as such; encoded-output measurements are not inferred from a composited frame.

The nine current-language examples are fresh renders, not reused Phase 12 videos. Each has its own
brief, composition JSON, renderer manifest and evidence record. The previous gallery paired a
Phase 12 `refined` video with the root video’s composition/render measurements; the new path removes
that association error. Three encoded frames per Reel are extracted at mobile size for review.

## Checks

### Pre-render

- Nonempty Latin-script text and language metadata; Hinglish and Roman Hindi labels require local
  Hindi lexical markers. This is a conservative structural check, not a full language detector.
- Character/word count, line count and language-sensitive estimated reading time.
- Supplied resolved font size, contrast and safe-area evidence where available.
- Background eligibility/provenance as a required production gate.
- Content clarity, emotional fit, relatability and semantic background match stay unassessed unless
  a supported reviewer supplies evidence; no deterministic keyword rule claims to understand them.
- Phase 16 comparison runs against local saved history where available. Exact/near and concept
  findings retain their original heuristic confidence. An empty or absent history is not treated as
  proof of global originality.
- Persisted music recommendation metadata is inspected by name, editorial mood and category. A
  clear playful/strongly melancholic conflict warns. No audio is retrieved, embedded, acoustically
  analyzed or claimed as cleared for Instagram.

Reading speed uses word-count heuristics: 3.2 words/s English, 2.9 Hinglish, and 2.6 Roman Hindi.
These are conservative estimate inputs, not user studies. Exact text visibility duration is only
assessed when the renderer supplies an interval.

### Post-render

FFprobe checks a video stream, MP4/MOV container, dimensions, portrait aspect ratio, frame rate,
duration and audio-stream policy. FFmpeg performs a full decode and samples five distributed points
for near-black frames. Three or more near-black samples fail; isolated samples warn. A coarse
low-resolution frame-delta screen warns about possible freezes only in `moving_footage` mode;
static and animated photo modes do not use the moving-video freeze rule. This screen can miss short
freezes between samples and can confuse very low natural motion with a freeze.

When exact linked composition evidence exists, checks consume measured font family/size, normalized
text bounds, configured safe-area bounds, post-treatment 10th-percentile text-region contrast,
sampled source-frame brightness/detail and background mode. Contrast is the composition engine’s
sampled transformed-background/text-region measurement at render time. It is not reconstructed
from the encoded composite and does not establish continuous playback readability. Renderer output
does not yet expose reliable glyph-coverage, line-overlap or OCR evidence for encoded output.

## Current evaluation gallery

Private report: `references/reports/quality-assessment/phase17-review/index.html`.

- Nine fresh rendered examples: three English, three Roman Hindi and three Hinglish.
- All three background modes are represented: static photo, animated photo and moving footage.
- Every current Reel has a validated exact evidence association and passed its generated render
  validation and full decode. Backgrounds remain evaluation-only and fail the separate production
  eligibility gate.
- Three mobile frames per Reel are shown; music is local named recommendation metadata, with no
  audio in output.
- Eight actual local encoded defect controls show expected-versus-observed checks: 320×568 wrong
  resolution (critical fail), all-black frames (critical fail), a moving source frozen after its
  opening segment (warning), invalid container bytes (critical fail), clipped text (bounds fail),
  12px text (readability warning), 1.23:1 low-contrast text (contrast fail), and oversized text
  (bounds fail). Four media controls use existing encoded video or invalid bytes; four text controls
  are Pillow-built synthetic composites with exact fixture textbbox/color measurements carried in
  an associated evidence bundle. They validate linked evidence interpretation, not renderer defect
  frequency, and are not outputs from the approved composition renderer.
- The deliberate static-photo example does not raise a moving-video freeze warning.
- Eleven additional synthetic pre-render fixtures exercise text size, safe area, language,
  duration, contrast and other supplied metadata. These demonstrate branch behavior, not rendered
  pixel detection or independent ground truth.

This is a targeted calibration set, not an accuracy benchmark. All eight controlled cases matched
their intended targeted check outcome (8/8), but there is no adjudicated dataset or reliable
false-positive/false-negative estimate. The text defect fixtures use supplied measured bounds and
colors, not general OCR or arbitrary encoded-pixel detection. A controlled approved-renderer defect
fixture is still needed. Missing-glyph detection is limited. Current nine-Reel text bounds/contrast
findings are linked composition-renderer measurements. Subject recognition, semantic background
fit, emotional authenticity, beauty, naturalness, emotional depth, joke quality and audience
response remain human-reviewed or incompletely assessed.

## Outcomes and known calibration gaps

All nine representative Reels received the same score, **80.6**, with **71% assessment coverage**;
the current score does not meaningfully differentiate these candidates. All nine originality
assessments remain `review_required`. The synthetic music-mismatch and duplicate-history fixtures
both returned `pass`; their behavior needs targeted correction and verification before Phase 18
uses these findings for selection. These are known gaps, not accepted evidence that the inputs are
good. Creative, technical, originality and production eligibility remain separately reported.
Evaluation-only backgrounds fail the production eligibility gate. Music popularity, availability
in the owner's Instagram account/region and usage rights remain unverified.

The nine gallery entries measured mean pre-render assessment of 0.010 s, post-render assessment of
1.649 s and renderer execution of 7.409 s (mean combined time 9.068 s per Reel). Observed ranges
were 0.006–0.018 s, 1.199–2.266 s and 4.650–12.040 s respectively. These are local gallery timings,
not a broad performance benchmark; post-render timing includes local media inspection, full decode
and sampled-frame analysis.

## Validation and operation

The current private gallery refresh also creates local music recommendations and encoded fixture
files under the ignored report directory. Rebuilding replaces only Phase 17 review outputs; it does
not overwrite Phase 12 outputs or original assets. No API requests, model use, dependencies,
downloads or additional financial expenditure were used. Reported additional expenditure: ₹0.

Native Windows regression: **387 passed in 72.72 seconds** with existing FFmpeg/FFprobe. The
previous baseline was 378. Eight encoded controls cover wrong resolution, all-black output,
moving-footage freeze, invalid container, clipped text, tiny text, low contrast and oversized text.
Four text controls use fixture-provided bounds/colors rather than general OCR or pixel inference.
Final Ruff lint, formatting, diff and Git privacy checks passed; local report/media/database paths
remain ignored. This is a targeted calibration set, not an accuracy benchmark.

## CLI and local operation

The commands persist versioned assessments and feedback to the ignored local intelligence SQLite
database. They use local deterministic checks; they do not call an AI or media provider.

```powershell
reel quality status
reel quality brief "Sample on-screen text" --language English --duration 6 --background-ineligible
reel quality candidate <candidate-id>
reel quality brief-file <saved-brief.json>
reel quality video <render.mp4> --evidence-file <evidence.json>
reel quality latest [candidate-id]
reel quality feedback <assessment-id> <decision> <reason>
reel quality gallery
```

`brief` assesses supplied text/metadata; `candidate` reads a saved Phase 10 candidate;
`brief-file` consumes a saved creative brief and linked composition measurements when present;
`video` probes and fully decodes the exact encoded file and can verify a hash-bound evidence manifest;
`latest` reads saved results; `feedback` appends owner feedback without mutating an assessment; and
`gallery` rebuilds the private evaluation report. Use `gallery --no-open` in headless contexts.
Reports, generated media and assessment databases remain local and Git-ignored.

```powershell
Set-Location C:\ReelStudio
$ffprobe = Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages') -Filter ffprobe.exe -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $ffprobe) { throw 'Could not find the installed FFprobe executable under WinGet Packages.' }
$env:REELSTUDIO_FFMPEG_BIN = $ffprobe.DirectoryName
$env:PATH = "$($ffprobe.DirectoryName);$env:PATH"
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp .pytest-phase17-native-final
.\.venv\Scripts\reel.exe quality gallery
git diff --check
```

Phase 18 must address the mandatory opening requirements in `ROADMAP.md`, including score
differentiation, originality evidence, music/duplicate signal correctness, critical-failure handling,
Phase 15 humor/everyday music ranking, feedback-guided regeneration and exclusion of production-
ineligible candidates. Phase 17 does not establish production clearance beyond enforcing explicit
local eligibility/provenance gates. Human review and asset rights checks remain mandatory. Phase 23
comprehensive system validation remains a later roadmap requirement; Phase 17 calibration does not
replace it.
