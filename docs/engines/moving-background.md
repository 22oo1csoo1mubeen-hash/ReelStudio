# Moving Background Renderer (Phase 6)

Phase 6 was approved by the owner on 2026-12-18 after review of the private creative gallery. The renderer is separate from the
Phase 5 still-photo pipeline and reads a manually supplied local video. It applies a fixed crop and explicit temporal
controls, optionally applies video-wide colour/effects, composites a Phase 4 transparent overlay, then writes and
validates a silent MP4. It does not select footage or make creative decisions.

## Architecture

- `video_spec.py` defines the typed Python/JSON `VideoRenderSpec`, reuses Phase 5 crop/grade/effect value objects and
  rejects unknown fields, invalid ranges and conflicting loop/duration policies.
- `video.py` inspects streams with FFprobe, estimates retained source pixels after a 9:16 crop, builds fixed crop and
  protected-region constraints, renders through FFmpeg, extracts a cover, and checks stream metadata and full decode.
- `tools.py` reuses Phase 5 FFmpeg/FFprobe discovery. `REELSTUDIO_FFMPEG_BIN` may point to an installed `bin` folder
  without changing the machine PATH.
- `cli.py` provides `reel video inspect` and `reel video render`.
- Phase 4 Edge/Playwright typography remains a separate step that produces an RGBA PNG. The video renderer composites
  that overlay in output coordinates after crop, speed and colour processing. It never scales or animates text.
- Phase 3 remains read-only. The verified local snapshot contains 120 references, 1,418 observations, 184 relations,
  535 terms and 16 profiles. Motion labels are sparse and descriptive (including static/low-motion and slow-pacing
  observations); they do not justify a required style or predict quality. No semantic re-analysis or external AI call
  is performed.

## Supported input and inspection

MP4, MOV, WebM and MKV containers are accepted when the installed FFmpeg build can decode them. A selected video stream
is chosen by its FFprobe global stream index; if omitted, the first video stream is used, even when audio precedes it.
Inspection reports container and file size, duration, all video stream indices, coded and display dimensions, rotation,
nominal/average frame rates, codec, pixel format, sample/display aspect ratios, color metadata, HDR flag and audio count.
FFmpeg display-matrix autorotation is applied before filtering. Missing source duration requires an explicit trim end.
Corrupt and unsupported input errors are surfaced. The source file is never modified.

HDR transfer functions PQ/HLG and explicit non-BT.709 primaries/transfer/matrix/range metadata are refused because a
verified conversion path is not implemented. If color metadata is missing, the inspection report warns that SDR output
assumes BT.709. Source blur and compression quality are not reliably assessed.

## Source-quality and composition

The source report estimates the retained source crop size and source-pixels-per-output-pixel ratio for the requested
canvas and crop. Upscaling and likely output-frame duplication are warnings; no detail restoration is claimed. Crop
quality is technical and cannot distinguish intentional softness from missed focus.

Output defaults to 1080x1920, 30 fps, 5 seconds, x264 CRF 19/`veryfast`, and 9:16. Even custom dimensions are accepted
within Phase 5's 33 MP canvas bound. Output frame rates are 24, 25, 30, 50 or 60 fps. Center, anchor, normalized focal
point and normalized explicit crop-rectangle inputs are supported without stretching. Protected regions constrain the
fixed crop, and the crop shifts to retain all feasible regions or fails clearly if they cannot fit. A fixed crop is
used for the whole segment: there is no subject tracking or adaptive composition. A safe crop at the beginning does
not establish that moving subjects stay in frame throughout.

## Timing, speed and short sources

`trim_start_seconds` and `trim_end_seconds` select the source segment before playback-speed adjustment. When `trim_end`
is absent, the stream's remaining duration is used. `duration_seconds` is the requested final duration. Playback speed
from 0.25x through 2x is implemented with timestamp scaling; output is normalized to configured constant frame rate.
Slow motion does not synthesize frames, and the renderer warns when the source cadence may require duplication.

When the selected segment is too short, the default `short_source_policy=reject` fails rather than freezing or
silently slowing it. `shorten` emits the available duration, subject to the one-second minimum. `loop` must be paired
with `loop_mode=repeat`; it repeats the complete source from zero using a hard cut. Repeat currently rejects partial
trim ranges. Crossfades and ping-pong loops are not supported. A repeat can visibly jump at the seam. Validation reports
a 64-pixel-wide endpoint-thumbnail RGB difference as a numerical diagnostic, not proof of seamlessness.

## Colour, effects and audio

Default controls preserve the source appearance. Reused Phase 5 controls are brightness, contrast, saturation, exposure,
warm/cool balance, highlights, shadows and gamma; available optional effects are vignette, fine temporal grain, gentle
softening and a colour tint. FFmpeg applies these consistently through the video filter graph. These controls are
explicit and are not automatically selected. No added camera movement is applied.

Every source audio stream is removed. No music, audio recommendation or audio mixing is implemented in Phase 6.

## Encoding, cover and validation

Encoding uses the existing CPU `libx264` path, `yuv420p`, BT.709 tags and MP4 fast-start. No GPU path is assumed.
Encoding streams directly from the source through FFmpeg; no decoded-frame collection or intermediate rendered clip is
written. A JPG cover is extracted at `cover_time_seconds`. Outputs are promoted only after FFprobe confirms one video
stream, no audio, expected dimensions, configured frame rate and expected frame count/duration, and FFmpeg fully
decodes the result. A JSON render record stores settings, inspection/quality information, warnings, validation and
elapsed time. Temporary render files are kept next to the destination for atomic promotion and removed on failure.

## CLI and specification

```powershell
reel video inspect .\assets\videos\scene.mp4
reel video render .\render-specs\scene.json
```

Paths in a spec are relative to the JSON file when not absolute. Example:

```json
{
  "source": "../assets/videos/scene.mp4",
  "output": "../output/scene.mp4",
  "overlay": "../output/scene-text.png",
  "duration_seconds": 8,
  "width": 1080,
  "height": 1920,
  "frame_rate": 30,
  "trim_start_seconds": 1.25,
  "trim_end_seconds": 10.5,
  "playback_speed": 1.0,
  "crop": {"strategy": "focal", "focal_point": [0.58, 0.5], "protected_regions": [[0.45, 0.2, 0.7, 0.8]]},
  "short_source_policy": "reject",
  "loop_mode": "none",
  "crf": 19,
  "preset": "veryfast"
}
```

Unknown keys, missing files, invalid ranges, unsupported frame rates, impossible protected regions, output/source
collisions and existing output files are rejected unless `overwrite` is explicitly true. A stream index refers to
FFprobe's global stream index, not its ordinal among video streams.

## Testing and performance

Synthetic integration tests generate local moving patterns and exercise real FFmpeg/FFprobe rendering, MP4/MOV/WebM/MKV
decoding, crop/protected-region behavior, speed, tint/grade/effects, stationary PNG overlay, audio removal, short-source
rejection, hard-cut looping, cover generation, frame count, dimensions and full decode. No reference video is used in
committed tests. Full project regression, Ruff and formatting results are recorded in `docs/PROGRESS.md`.

The synthetic performance run is saved privately at `references/reports/moving-renderer/benchmark/benchmark.json`.
It uses 10-second 1080x1920 portrait and 1920x1080 landscape `testsrc2` patterns, 8-second normal/speed/graded cases and
a 12-second repeat case. On Windows 11 ARM64/Snapdragon X1 with FFmpeg 9.1 x64 under emulation, total per-render time
was 2.97 s landscape normal, 3.24 s portrait normal, 3.40 s portrait 1.25x, 10.79 s portrait graded and 5.24 s for a
12-second hard-cut repeat. In these runs FFprobe inspection was about 0.063 s per input. Encoded output sizes were
3.18 MB, 7.48 MB, 7.63 MB, 7.47 MB and 11.15 MB respectively. The separate Edge overlay render took 1.11 s. Python
tracemalloc peak was 184,350 bytes; that excludes FFmpeg and Edge native/process memory and is not a peak-working-set measurement. The repeat's 64x114 endpoint thumbnail difference
was 2.293 mean absolute RGB levels; it is synthetic and not evidence of a seamless loop or natural motion quality.
These test patterns validate runtime paths, not licensed footage performance or aesthetics. Production resolution,
motion, source media, decode/encode time and rendered outputs must be benchmarked again with the selected licensed clips.

## Licensing, privacy and next-phase boundaries

Use only user-owned or specifically licensed evaluation sources. Keep source files, URLs, author records, license
evidence, gallery MP4s, covers, render specs and local reports under Git-ignored `references/`, `assets/videos/`,
`output/` or `cache/` locations. Do not package reference videos or evaluation footage into public Git or claim a clip is
trending. The Phase 5 still-photo gallery remains unchanged and approved.

Phase 7 may later make background-aware composition decisions. This phase only executes supplied crops, focal points,
protected regions, duration, speed, grade and typography. Automatic subject tracking, footage discovery, autonomous
creative direction, music, trend research, ranking, scheduling and uploading remain out of scope.

## Current limitations and acceptance status

- MP4, MOV, MKV and WebM decoding and real synthetic renders are integration-tested.
- HDR and crossfades are not implemented; HDR is refused and loop modes are strict.
- Crop/protected regions are fixed for the selected segment; no tracking or temporal subject retention analysis exists.
- Artistic blur, compression, motion smoothness and loop perceptual quality need visual review on actual licensed footage.
- The owner supplied 18 Pexels video files for local evaluation. All 18 have unique SHA-256 hashes. Fifteen SDR sources
  retained sufficient pixels after a 9:16 crop and were rendered into 15 distinct five-second Reels. Two landscape
  sources retain only 608x1080 pixels after cropping (0.563 source pixels per output pixel) and were excluded. One
  1440x2218 BT.2020 HLG source was excluded because verified HDR conversion is not implemented. No source was altered.
- The private gallery is `references/reports/moving-renderer/creative-review/index.html`. It contains 15 playable,
  silent 1080x1920/30 fps outputs, stationary Phase 4 typography, covers, individual JSON specs and render records,
  source-quality/provenance records, background-only previews, decoded start/middle/end contact sheets and a separate
  same-source 1.0x/0.8x comparison. All 15 rendered MP4s passed FFprobe metadata checks and full decode; 45 decoded
  output frames were visually reviewed. No real-source loops were used. The repeat-loop behavior remains covered only by
  synthetic integration tests and a hard cut is not described as seamless.
- The complete project suite passed: 140 tests. Ruff lint and formatting checks passed; `git diff --check` passed.
  Existing WinGet FFmpeg 9.1/FFprobe 9.1 were used by setting `REELSTUDIO_FFMPEG_BIN`; no software was installed.
- Pexels listing pages are recorded by video ID and each listing was marked free under the Pexels License. The listing
  site returned HTTP 403 from this execution context, so creator names could not be independently confirmed for eight of
  the 15 gallery sources; those records state this rather than infer a name. Source URLs, local hashes, stream metadata
  and the license URL remain in the ignored report.
- The 15-source visual-review target was met and owner visual approval was received on 2026-12-18. Phase 6 is complete;
  its Git checkpoint is recorded in project history. Phase 7 was subsequently implemented, validated and approved; Phase 8
  is now pending the owner's consolidated gallery review.

Phase 8 preserves this renderer and its explicit `VideoRenderSpec` contract. The unified `ReelRenderer` supplies the
clip midpoint as the default cover timestamp (matching this renderer's prior composition integration); direct Phase 6
calls retain their existing explicit timestamp/default behavior. The unified layer records provenance and output
validation. Phase 8 is completed and technically validated; personal owner review of its revised gallery is not claimed.
