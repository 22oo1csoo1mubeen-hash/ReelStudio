# ReelStudio Environment

## Verified environment

- OS: Microsoft Windows 11 Home Single Language
- Architecture: Windows 11 ARM64
- CPU: Qualcomm Snapdragon X - X126100, 8 cores / 8 logical processors
- Memory: approximately 15.61 GB visible RAM
- GPU: Qualcomm Adreno X1-45
- Disk: approximately 240.57 GB free on C:
- Host Python: 3.12.10; ARM64 interpreter available
- Project virtual environment Python: 3.12.9 ARM64
- Git: 2.54.0
- FFmpeg: 9.1 full build available
- FFprobe: available
- Node.js: 24.15.0
- npm: 11.12.1

## Compatibility

The project virtual environment is Python 3.12.9 ARM64. Phase 1 runtime dependencies were installed as ARM64 wheels.
Playwright 1.66.0 and its ARM64 driver were tested in an isolated temporary target with the machine's installed ARM64
Microsoft Edge; no bundled browser was downloaded.

The FFmpeg 9.1 executable is an x64/AMD64 PE binary, not an ARM64 build. It ran the required local synthetic-media tests
successfully on Windows 11 ARM64, so it is operating under Windows x64 emulation. This is a working compatibility result,
not native-ARM64 performance evidence. Edge and Chrome executables inspected are ARM64.

Pillow 13.0.0 and NumPy 2.5.5 have `win_arm64` Python 3.12 wheels and passed isolated runtime checks. PyPI publishes
Windows ARM64 wheels for OpenCV and ONNX Runtime, but neither was installed or runtime-tested. The current PyTorch
release's Windows wheels are x64-only, so sentence-transformers is not a straightforward native ARM64 option.

## Missing prerequisites

- Python 3.11 was not explicitly verified.
- No API credentials, OCR binary, embedding model or production AI/vision dependency was installed.

## Phase 2 local dependencies

- Pillow 13.0.0 and NumPy 2.5.5 are declared in the project virtual environment.
- FFmpeg and FFprobe are used for validation and representative-frame extraction.
- SQLite is stored at ignored `data/references.sqlite3`.
- Cached frames are stored below ignored `cache/references/frames/`.

## Installed Phase 1 dependencies

- ReelStudio: 0.1.0 editable install
- PyYAML: 6.0.4
- Typer: 0.29.3
- Pytest: 8.4.2
- Ruff: 0.17.7
- Supporting transitive packages: Pydantic, Rich, Shellingham, Pluggy, Iniconfig, Colorama,
  Packaging and Pygments

The Phase 4 project environment declares Playwright `>=1.66,<1.67` and uses the installed ARM64 Edge channel; no
Playwright Chromium browser binaries were downloaded. Pillow and NumPy remain the existing image dependencies. OpenCV,
Tesseract, AI SDKs and local model weights were not installed for Phase 4.

## Phase 4 typography runtime

- Python 3.12.9 ARM64, Playwright 1.66.0, Microsoft Edge 159.0.4402.55.
- The renderer embeds bundled fonts and makes no network requests. It uses `channel="msedge"`; no separate Chromium
  download is needed on this machine.
- Five families are bundled under SIL OFL 1.1 with their license notices. Font binaries total approximately 4.3 MB.
  Windows system fonts are named only as optional fallbacks; their files are not copied.
- The final 24-composition gallery has 1080x1920 overlays, full previews and 360x640 mobile previews. It uses private
  photo crops only for internal evaluation; all reports and previews are Git-ignored. See `docs/PROGRESS.md` for tests
  and the measured Edge benchmark.

## Phase 5 rendering prerequisites

- Uses the existing Pillow/NumPy and FFmpeg 9.1/FFprobe tools; no additional dependency or hardware encoder is required.
- FFmpeg is the installed x64 full build running under Windows x64 emulation. It provides the CPU `libx264` encoder;
  rendering runs sequentially and uses raw frame pipes to bound intermediate storage.
- Phase 5 evaluation outputs must remain private and Git-ignored. Private reference crops are not production assets.
- The approved creative review contains 15 distinct Pexels evaluation photos, 15 validated overlays and 15 validated
  videos (nine static, six subtly animated) at 1080x1920, five seconds and 24 fps. Photographers, source pages, listed
  and downloaded dimensions, SHA-256 hashes and the Pexels license URL are recorded in its ignored local provenance
  manifest. Do not commit these photos, reports or generated media, or publish them as a ReelStudio stock library.
- Phase 5 validated 12 full-resolution 1080x1920 H.264 samples at 24 fps/four seconds in 54.417 seconds total
  (four-second clips; mean encode time 3.191 seconds). The 12 videos total 2,127,146 bytes; the final gallery is
  4,317,181 bytes. One raw RGB frame is 6,220,800 bytes (~5.93 MiB); this is the explicit frame buffer size, not
  total peak memory. Separate 75-ms PowerShell working-set sampling measured approximately 389.9 MiB for a static and
  390.1 MiB for an animated Python+FFmpeg render; this may miss short peaks and is machine-specific.
- FFmpeg 9.1 `libx264`, `veryfast`, CRF 19, `yuv420p`, BT.709 metadata, no audio, fast-start MP4. Use sequential CPU
  rendering. No encoder or hardware acceleration beyond the verified CPU path is claimed.

## Phase 6 moving-video runtime

- Reuses FFmpeg 9.1/FFprobe 9.1 and CPU `libx264`; no new Python dependency or downloaded model is required.
- `REELSTUDIO_FFMPEG_BIN` can point to the existing WinGet FFmpeg `bin` directory for a process that cannot discover
  the installation through PATH. The CLI does not modify system PATH.
- Real integration tests use original synthetic test patterns and validate MP4, MOV, MKV and WebM inputs. Phase 6 actual
  evaluation footage and its performance/visual review passed; its sources and report remain local-only.
- The private benchmark uses synthetic portrait/landscape sources at output resolution and an Edge-rendered Phase 4
  placeholder overlay. Its patterns measure code paths only, not motion or visual quality. Python `tracemalloc` excludes
  FFmpeg native and Edge browser process memory; no claim about total peak working set is made.
- HDR PQ/HLG and explicitly tagged non-BT.709 input are rejected rather than tagged as SDR without verified conversion.
  Missing color metadata is reported as a BT.709 assumption. x264/software encoding remains the
  supported path; FFmpeg's listed hardware encoders are not evidence of Qualcomm acceleration.
- Phase 7 reuses installed Pillow/NumPy, Playwright/Edge, SQLite and FFmpeg. No computer-vision model, cloud service or
  additional dependency is required unless later evidence justifies and the owner authorizes it.
- Phase 7's 15-source local gallery renders 1080x1920, five-second, 24 fps videos sequentially with the existing CPU
  `libx264` toolchain. Candidate planning uses 270-pixel-wide analysis frames and local Edge typography measurement.
  On this machine, the final sequential 15-output render pass took 202.558 seconds. Per-type full-render medians were
  11.119 seconds for static photos, 12.037 seconds for animated photos and 12.081 seconds for moving videos. The overall
  per-render median was 11.761 seconds (range 8.121–17.147 seconds). The selected overlay render median was 0.318
  seconds; encode plus validation median was 4.537 seconds. Python `tracemalloc` peak median/max were 55,990,465 /
  56,411,248 bytes; Edge and FFmpeg native process memory is excluded. Candidate overlay temporary files peaked at
  930,815 bytes per plan. The full private gallery, outputs, diagnostics, matched baselines and reports total 88,753,512 bytes. These
  figures are machine-specific and do not claim total process working-set memory.

## Reproducible setup

```powershell
py -3.12-arm64 -m venv .venv
.\\.venv\\Scripts\\python -m pip install --upgrade pip setuptools wheel
.\\.venv\\Scripts\\python -m pip install -e ".[dev]"
```

## Resource limitations

The system is intended for a limited laptop with no dedicated GPU assumptions. A synthetic FFmpeg proof peaked at roughly
220–366 MiB working set per encode. Current free RAM fluctuates (4.29 GiB at the latest sample), so no local language model
is recommended as a mandatory component. See [FEASIBILITY.md](FEASIBILITY.md) for measurements and estimates.

## Phase 8 rendering benchmark

The Phase 8 benchmark reused installed Windows ARM64 Python, Edge/Playwright and the existing FFmpeg 9.1/FFprobe
installation; it ran 15 local licensed evaluation inputs sequentially with no provider requests or added dependencies.
The final same-input run took 196.88s total (baseline 227.47s); median was 10.34s (baseline 14.15s). All 15 primary
outputs and supplemental V07 passed full decode. The private gallery includes 45 encoded mobile-size checks and five
before/after comparisons. Personal owner review of revised output is not claimed. Timing and validation records are
Git-ignored under `references/reports/renderer-phase8/`. Benchmark `tracemalloc` captures Python planning allocations
only; Edge/FFmpeg process-tree peak memory and peak temporary storage were not reliably measured. See
`RENDERER_REFINEMENT_AND_BENCHMARKING.md` for figures and methodology.
