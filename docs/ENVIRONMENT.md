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
- Phase 20 local UI startup is documented in `LOCAL_WEB_APPLICATION.md`. From native PowerShell, `reel ui` binds to
  `127.0.0.1:8765` and opens the built local app; `Ctrl+C` stops it. Use `--no-open` or `--port 8766` as needed. If
  rendering cannot resolve the existing tool installation, set `REELSTUDIO_FFMPEG_BIN` for that PowerShell process to
  the installed FFmpeg `bin` directory. Do not reinstall FFmpeg or modify system PATH.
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


## Phase 13 Meta research credentials

Optional Meta configuration is stored only in the ignored project `.env.local` or the current process environment: `META_ACCESS_TOKEN`, `META_INSTAGRAM_USER_ID` and `META_GRAPH_API_VERSION`. Never print these values or put them in source, reports, command history, or chat. `META_APP_ID` and `META_APP_SECRET` are not currently configured; do not add them unless performing the official same-app token-debug workflow. The owner reports that Meta Access Token Debugger verified a valid User token, required permissions and ReelStudio Page authorization. The exact configured token passed a minimal native request and provider request. Owner-reported expiry is 2027-02-21 14:42:51 UTC and data-access expiry is 2027-03-23 16:32:12 UTC. There is no automatic refresh; reauthorize manually before expiry or earlier invalidation. Phase 14 uses optional `TAVILY_API_KEY` only from the ignored `.env.local` or process environment; the owner configured it locally; a bounded pilot completed four successful basic searches. The key is never printed or stored in Git. Never print the value or put it in command history. Use the free Researcher plan only, keep pay-as-you-go disabled, and set no payment method. The app enforces a 4-credit daily cap, 200-credit monthly cap, 4-query run cap and 30-day result retention. See [Phase 14 trend analysis and memory](TREND_ANALYSIS_AND_MEMORY.md).


### Phase 13 token lifecycle (updated 2026-12-23)

The owner reports that Meta's Access Token Debugger shows a valid long-lived User token, existing required permissions, and ReelStudio Facebook Page authorization. Owner-reported token expiry is Unix `1803220971` = **2027-02-21 14:42:51 UTC**; data-access expiry is Unix `1805819532` = **2027-03-23 16:32:12 UTC**. Keep those dates as owner-provided debugger observations, not application-verified claims. The earlier Graph error 190 occurred at 16:36:05 UTC; `.env.local` was last written at 16:44:16 UTC. After that update, the minimal native Python query and existing provider both succeeded, and a bounded niche run reached four accounts. The file timestamp supports that the failed request used the prior token; the old detailed subcode/message was discarded. No credential was logged.

Check in Graph API Explorer that the selected app is the existing ReelStudio app and the selected User is the Facebook user associated with the configured Instagram/Page ID. Preserve the existing required scopes and Page authorization. If the debugger token is for another app/user, generate/re-authorize the token using the correct existing app and account, inspect the resulting type, permissions and expiry in Meta's [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/), then replace only `META_ACCESS_TOKEN` in `C:\ReelStudio\.env.local`. If the app/user pair already matches, use the debugger's current error/subcode and Meta's [token debugging guide](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging) to resolve why Graph API rejected it. Never send the token, app secret, or screenshots containing either in chat. A bounded read-only validation can run after the local configuration is corrected. No automatic refresh is implemented; token invalidation can occur before the displayed expiry. Renewal or reauthorization must be performed manually using Meta's documented [long-lived token guidance](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived).


### Phase 13 native request-path verification (2026-12-23)

The local loader was verified without printing token content: it used the single `.env.local` entry, had no process-environment override, and the value had no leading/trailing or internal whitespace, quotes, or control characters. The configured Instagram/Page ID and API version matched the owner-confirmed values. A native Python HTTPS GET matching the successful Graph API Explorer Blue Bottle request succeeded with the reported account fields. The existing provider also succeeded using its full nested media-field set. The earlier code-190 response did not reproduce; its detailed subcode/message was not retained by the earlier handler. Future Graph HTTP failures now retain only bounded code/subcode/type/message fields after credential and URL redaction. No request URLs or authorization headers are logged. Token refresh remains manual: check debugger lifecycle data and renew/re-authorize through the same app/user before expiry or if Meta invalidates the token; update the ignored `.env.local`. No automatic renewal is implemented.

### Phase 14 Tavily research limits (updated 2026-12-24)

The only configured Tavily credential is `TAVILY_API_KEY` in ignored `C:\ReelStudio\.env.local`; configuration was checked without displaying or logging its value. Keep pay-as-you-go disabled. Tavily's currently documented free Researcher allowance is 1,000 monthly credits without a card; ReelStudio local limits are 10 credits per UTC day, 300 per calendar month and 10 basic-search queries per run. The ledger had eight successful reservations today and 12 credits this month after the final pilot; one prior uncertain failure remains reserved. Do not reset or edit the ledger. Basic searches cost one provider credit. Provider dashboard values are authoritative, and local caps do not verify account-side billing state.

### Phase 15 music metadata

The optional catalog adapter makes sequential on-demand HTTPS requests to Apple's public iTunes
Search API; no API key or `.env.local` setting is used. The process-local adapter uses 15-second
timeouts, result caps of 50, sanitized errors, and a persisted four-second minimum request interval
(about 15 calls/minute). It stores only allowlisted identity fields in the ignored SQLite database.
Audio previews, artwork, lyrics and media files are not downloaded or embedded. These metadata
requests do not verify Instagram catalog availability or intended-use rights. See
`docs/MUSIC_RECOMMENDATION_ENGINE.md`.
