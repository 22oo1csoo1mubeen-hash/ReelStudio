# ReelStudio Phase 0 — Environment and Technical Feasibility

**Investigation date:** 2026-12-12
**Status:** Investigation completed and approved. Phase 1 remains completed and approved. Follow-on Phase 2 work is tracked separately in `docs/PROGRESS.md`.

## Executive summary

ReelStudio's local media and typography foundations are feasible on this Windows 11 ARM64 laptop without a dedicated GPU:

- The installed FFmpeg executable is x64, not ARM64, but it runs on this ARM64 Windows installation. Three synthetic 1080x1920 H.264 outputs (static image, subtly animated image and moving footage) were created and validated with FFprobe.
- Python Playwright 1.66.0 ran on Python 3.12.9 ARM64, launched the already-installed ARM64 Microsoft Edge browser, shaped Devanagari text, preserved mixed Unicode and made a transparent 1080x1920 PNG. No browser binary was downloaded.
- Pillow 13.0.0 and NumPy 2.5.5 have native Windows ARM64 wheels and passed isolated image-processing tests. They were not added to the project environment.
- Current PyPI metadata lists Windows ARM64 wheels for OpenCV and ONNX Runtime. Those packages and models were not installed or tested.
- Public official documents show useful free API quotas, but the quota entitlement and model availability are account- and model-dependent. Groq's current vision model is listed with token prices; a recurring free allocation was not verified. Do not treat either provider as a guaranteed zero-cost production dependency.
- Pexels and Pixabay offer image and video APIs, but have attribution, caching, rate-limit and automated-use restrictions. Google Trends API access remains a limited alpha. YouTube popularity is only an indirect trend signal, not Instagram trend data.
- The final system should use local CPU rendering, local SQLite/YAML/JSON state, browser-based typography, conservative API use and explicit user approval of reference rights. It must not silently use paid service tiers or publish weak candidates.

No reference media was uploaded, no API credentials were used, no accounts or billing were created, no scheduled task was created, and no production engine was implemented.

Phase 2B provider feasibility was researched separately on 2026-12-12. Current multimodal model, quota, cost, region and
data-handling findings are recorded in [Automated Semantic Reference Analysis](SEMANTIC_ANALYSIS.md); those findings do not
change the Phase 0 investigation results above. Phase 0 used no provider request or reference-media upload; the later,
owner-approved Gemini analysis is documented in `docs/PROGRESS.md` and `docs/SEMANTIC_ANALYSIS.md`.

## Evidence and status language

- **VERIFIED:** Executed successfully in this project/environment.
- **DOCUMENTED:** Current official documentation or package metadata supports the capability; runtime was not tested.
- **CONDITIONAL:** Feasible subject to a stated account, license, quota, hardware or policy condition.
- **BLOCKED:** A confirmed issue prevents the proposed use.
- **UNVERIFIED:** Evidence is insufficient to make a positive claim.
- **NOT REQUIRED:** Deliberately excluded from the zero-cost architecture.

An official compatibility statement is not treated as a successful local runtime test. Provider documentation and quotas were checked on 2026-12-12; they may change and must be rechecked before integration.

## Environment verified

| Item | Finding | Evidence/status |
|---|---|---|
| OS | Windows 11 Home Single Language, ARM64 | Verified locally |
| CPU | Qualcomm Snapdragon X1, 8 cores / 8 logical processors | Verified locally |
| RAM | 15.61 GiB visible; 4.29 GiB free at the latest sample | Verified locally; free RAM is time-dependent |
| GPU | Qualcomm Adreno X1-45 present | Verified as hardware presence only |
| Disk | 240.58 GiB free on C: at latest sample | Verified locally; changes over time |
| Host Python | 3.12.10 ARM64 | Previously verified |
| Project Python | 3.12.9 ARM64 in `.venv` | Re-verified |
| Node.js | 24.15.0 ARM64 | Re-verified |
| Git | 2.54.0; branch `main` tracking `origin/main` | Re-verified |
| FFmpeg/FFprobe | 9.1; both executables run | Re-verified |
| Repository | Public GitHub repository; local tree clean before this documentation change | Re-verified |
| Project CLI | `reel doctor` reports READY; `reel status` reports Phases 0 and 1 approved and Phase 2 engineering in progress | Executed |

Phase 1 dependencies (Typer, PyYAML, Pytest, Ruff) remain installed in `.venv`. No changes were made to that environment for the experiments. Detailed machine information and reproducible setup are in [ENVIRONMENT.md](ENVIRONMENT.md).

### Temporary feasibility-test packages

The isolated runtime checks downloaded the Playwright 1.66.0 Python wheel (38.2 MiB), Pillow 13.0.0 wheel (2.7 MiB) and NumPy 2.5.5 wheel (10.5 MiB). Their isolated extracted targets occupied approximately 105.09 MiB and 48.85 MiB, respectively. These targets and the local synthetic POC files were removed after verification; no browser binary, model, font or project dependency was installed. Pip may retain downloaded wheel data in its ordinary user-level cache, which was not cleared to avoid deleting unrelated cached packages.

### ARM64 binary distinction

The FFmpeg PE header identifies its binary as **x64/AMD64 (0x8664)**. It is not a native ARM64 build. On this ARM64 host it executes successfully under Windows' x64 compatibility/emulation path. Its measured speed therefore includes the current binary/build and emulation overhead; it is not evidence of native ARM64 FFmpeg performance.

The installed Edge and Chrome executables inspected are **ARM64 (0xAA64)**. The Playwright bundled Node driver used in the isolated Python package is also ARM64. Edge version observed: 159.0.4402.55.

## Multimedia and FFmpeg feasibility

### Synthetic proof-of-concept method

All inputs were original synthetic color/test-pattern images and frames generated locally with FFmpeg. Each final proof was 3 seconds, 1080x1920, 30 FPS, H.264, `yuv420p`, MP4, and had no audio stream. The outputs were temporary and excluded by `.gitignore`.

The static output exercised scale/crop, contrast and brightness, fades, noise/grain, vignette, a transparent PNG overlay and MP4 fast-start. The animated-still output used `zoompan`. The moving-footage output used an FFmpeg-generated animated test pattern, upscale, color adjustment and text. This validates processing paths, not the aesthetic quality of real licensed footage.

### Measured results

| Synthetic case | Wall time | Sampled peak working set | Approx. CPU-time ratio* | Output |
|---|---:|---:|---:|---:|
| Static photo + effects/overlay | 3.90 s | 365.5 MiB | 1.87 core-equivalents | 0.56 MiB |
| Animated still (`zoompan`) | 0.63 s | 259.5 MiB | 2.35 core-equivalents | 3.45 MiB |
| Moving synthetic footage | 0.58 s | 220.8 MiB | 2.26 core-equivalents | 2.09 MiB |

\*The CPU figure is a coarse process CPU-time-to-wall-time sample, expressed relative to one logical core. Sampling interval was 100 ms; it is not a benchmark-grade maximum and is not system-wide CPU percent. Working-set sampling is also approximate.

The static path was deliberately filter-heavy and used a synthetic pattern; its file size and time should not be extrapolated to arbitrary material. All sizes are for three-second synthetic clips, not expected real Reel sizes.

### Format and operation checks

| Operation | Result |
|---|---|
| PNG input, JPEG input, WebP input | Generated local fixtures and decoded all successfully |
| MP4, MOV and WebM input | Each decoded successfully; MOV remux and WebM VP9 output were also created |
| Metadata and representative frame extraction | FFprobe metadata succeeded; extracted a 1080x1920 PNG frame |
| Crop and resize | Static and moving paths completed scale/crop filters |
| Static photo to video | Successful 1080x1920 H.264 MP4 |
| Animated photo to video | Successful `zoompan` 1080x1920 H.264 MP4 |
| Moving footage to video | Successful synthetic 1080x1920 H.264 MP4 |
| Transparent overlay | `rgba` PNG verified; overlay compositing succeeded |
| Text, fades, color, grain and vignette | FFmpeg filter chain succeeded; explicit Nirmala fontfile Devanagari text rendered |
| Trim and playback speed | `-ss`, `-t` and `setpts` completed; output duration verified |
| H.264 / MP4 / 30 FPS / yuv420p | FFprobe confirmed `h264`, MP4, 30/1, `yuv420p`, 90 frames |
| Silent output | FFprobe found only a video stream |
| MP4 fast-start | `moov` atom offset 36 precedes `mdat` offset 1209 |
| Media Foundation H.264 | Tiny 128x256 H.264 encode succeeded; this does not prove GPU acceleration |

FFmpeg listed `libx264`, Media Foundation, AMF, QSV and NVENC encoders, and DXVA2/D3D11VA and other acceleration backends. A D3D11VA initialization/decode command exited successfully, but the logs did not establish that the Qualcomm GPU actually performed decode or encode work. AMF, QSV and NVENC entries do not imply that AMD, Intel or NVIDIA devices exist. **No Qualcomm GPU acceleration is claimed or required.** CPU `libx264` is the tested baseline.

The default-font `drawtext` attempt emitted a non-fatal Fontconfig configuration warning. Supplying the installed `Nirmala.ttc` font explicitly rendered Hindi. Browser rendering is still the preferred composition/text path; FFmpeg can composite the resulting transparent image.

## Playwright, typography and Hindi

**Runtime proof: VERIFIED.** In an ignored temporary target, Python Playwright 1.66.0 and its `win_arm64` driver launched the installed ARM64 Edge using `channel="msedge"`. The test loaded a local HTML/CSS file, waited for fonts, checked Unicode and local font presence, and saved a 1080x1920 transparent PNG. The screenshot had PNG RGBA color type 6 and FFprobe reported `rgba`.

The page covered English, Devanagari Hindi, Roman-script Hinglish, mixed-script text, multiline layout, centered alignment, line-height, letter spacing, text shadow and transparent page background. The visual screenshot showed the conjuncts/matras in “क्षेत्र”, “दृष्टि” and “कहानी” correctly shaped using local Nirmala UI. This is a useful typography proof, not a complete cross-font/cross-browser acceptance suite.

No Chromium package/binary was installed. Playwright's browser binaries are version-coupled and can be large; for this machine, reuse Edge unless later requirements demand a pinned Playwright Chromium build. Use `document.fonts.ready` and explicit font fallback/coverage checks in the eventual renderer.

### Font licensing and candidates

The following Google Fonts repository font packages are under the SIL Open Font License (OFL) in the source files inspected: Cormorant Garamond, Playfair Display, DM Serif Display, Inter, Pinyon Script, Tiro Devanagari Hindi, Noto Serif Devanagari and Noto Sans Devanagari. OFL allows embedding/redistribution subject to its conditions (including not selling the font by itself and retaining license/notice when redistributing the font software). Verify each exact file's current license before bundling.

| Purpose | Suggested family | Notes |
|---|---|---|
| Elegant Latin serif | Cormorant Garamond, Playfair Display, DM Serif Display | Trial styles/weights against short lines; don't force serif for every mood |
| Latin sans | Inter | Functional fallback and supporting information |
| Decorative Latin accent | Pinyon Script | Use sparingly; not suitable for long copy |
| Hindi serif | Tiro Devanagari Hindi or Noto Serif Devanagari | Test conjuncts, matras, punctuation and line wrapping |
| Hindi sans fallback | Noto Sans Devanagari | Broad, readable fallback |
| Locally available fallback | Nirmala UI | Present on this Windows host and used in the POC; do not copy/redistribute its system font file |

No font files were downloaded. Sources: [Google Fonts repository](https://github.com/google/fonts), [OFL FAQ](https://openfontlicense.org/), and the specific repository license files for [Cormorant](https://github.com/google/fonts/blob/main/ofl/cormorantgaramond/OFL.txt), [Playfair Display](https://github.com/google/fonts/blob/main/ofl/playfairdisplay/OFL.txt), [DM Serif Display](https://github.com/google/fonts/blob/main/ofl/dmserifdisplay/OFL.txt), [Inter](https://github.com/google/fonts/blob/main/ofl/inter/OFL.txt), [Pinyon Script](https://github.com/google/fonts/blob/main/ofl/pinyonscript/OFL.txt), [Tiro Devanagari Hindi](https://github.com/google/fonts/blob/main/ofl/tirodevanagarihindi/OFL.txt), [Noto Serif Devanagari](https://github.com/google/fonts/blob/main/ofl/notoserifdevanagari/OFL.txt) and [Noto Sans Devanagari](https://github.com/google/fonts/blob/main/ofl/notosansdevanagari/OFL.txt).

## Image processing and computer vision

| Component | ARM64/Python 3.12 finding | Runtime evidence and recommendation |
|---|---|---|
| Pillow 13.0.0 | PyPI supplied `cp312-win_arm64` wheel | Installed only in an isolated ignored target; created/read/resized a fixture and produced image statistics. **Use for Phase 2 basic still-image work.** |
| NumPy 2.5.5 | PyPI supplied `cp312-win_arm64` wheel | Isolated test computed luminance, standard deviation, edge-delta and dominant-color summaries. **Use only where Pillow alone is insufficient.** |
| OpenCV 5.1.0.95 | PyPI metadata lists Windows ARM64 ABI wheels for `opencv-python` and `opencv-python-headless` | Not downloaded, installed or runtime-tested. Optional later for video frames, motion and CV functions that Pillow/FFmpeg cannot handle efficiently. Do not build from source. |
| FFmpeg | Current x64 binary works under emulation | Best first choice for metadata, decode, frame extraction, resizing and transcode before adding CV dependencies. |

The POC demonstrates basic brightness/contrast, color statistics, thumbnail and edge proxies, but does not validate negative-space or text-safe-region detection on real photographs. Those require a labelled dataset and human review. Face/subject detection and composition intelligence are not provided by simple averages or edge density.

Official package metadata checked via [PyPI: Pillow](https://pypi.org/project/Pillow/), [NumPy](https://pypi.org/project/numpy/), [OpenCV](https://pypi.org/project/opencv-python/) and [ONNX Runtime](https://pypi.org/project/onnxruntime/). Package metadata is compatibility evidence, not proof that each package works here.

## OCR and reference understanding

- Tesseract 5 is open source under Apache-2.0 and official language-data documentation lists English (`eng`) and Hindi (`hin`). Python `pytesseract` is a wrapper; a separately installed Tesseract executable and matching trained data are still required.
- No Tesseract executable was installed/on PATH, no Hindi data was downloaded, and OCR accuracy was not measured. The Tesseract project points Windows users to third-party binaries; native ARM64 availability of a supported installer was not verified. Classify OCR runtime on this host as **UNVERIFIED**.
- Decorative typography, low contrast, motion blur, text over photographic texture, rotated text and stylized ligatures can lower OCR accuracy. OCR can extract approximate strings and regions; it cannot reliably infer poetic meaning, emotional tone, originality or aesthetic intent.
- If OCR is used, preserve the original frame and record OCR text/confidence separately. Prefer local preprocessing (crop, contrast, scale, selected frame) and manual annotation when confidence is poor.
- Gemini documents image understanding; Groq documents vision/OCR on `qwen/qwen3.8-27b`. These support a future multimodal route but do not constitute a live test. No actual references were sent to either service.
- Combine OCR and deterministic measurements (text boxes, contrast, palette, composition) with optional semantic assessment of only authorized, intentionally shared frames. Never upload private reference media without explicit consent and a review of the provider's data terms.

Sources: [Tesseract manual](https://tesseract-ocr.github.io/tessdoc/), [language data](https://tesseract-ocr.github.io/tessdoc/Data-Files-in-different-versions.html), [Gemini image understanding](https://ai.google.dev/gemini-api/docs/image-understanding), [Groq vision](https://console.groq.com/docs/vision).

## AI provider feasibility and quota reality

No API key was available or requested; no API call, account creation or billing activation was attempted. Provider capabilities below are **DOCUMENTED**, not live-tested.

### Gemini API

- Official pricing documentation describes a free tier with free input/output tokens and access to a limited set of models. Not every model/tool is free; the current model/pricing page must be checked before selecting a model.
- The API supports image input on selected multimodal models and JSON-schema structured output. Current model documentation includes text/image/audio/video modalities for some models.
- India appears in the official available-regions list.
- Rate limits are per project and depend on model, usage tier and account status. The official page directs the developer to AI Studio for current limits and says stated limits are not guaranteed. A universal fixed free RPM/TPM/RPD cannot responsibly be reported from public docs.
- Unpaid-service terms permit Google to use prompts, files and responses to provide/improve products and machine-learning services; human reviewers may process data. **Do not send confidential, personal or sensitive inputs**, including private reference images/video, to unpaid services.
- The current terms state an 18+ developer requirement and restrict using the services as part of an API client directed to or likely accessed by under-18 users. Review this requirement against ReelStudio's intended use before integrating Gemini.
- API key required. No free-tier access, model generation, image behavior, India account activation or quotas were live-tested.

### Groq API

- Official docs currently list `qwen/qwen3.8-27b` as a multimodal preview model with text/image input, multilingual claims, JSON/JSON-schema modes and vision. Its page states a 131,072-token context, maximum output 16,384 tokens, maximum 3 images per request, 2,048 input tokens per image and 20 MB image request limit.
- Current published price on that model page is **$0.80 / million input tokens and $4.00 / million output tokens**. This is not a zero-cost guarantee.
- Groq's rate-limit documentation says limits vary by organization/model and the actual account limits must be inspected in the console. A recurring free allocation appropriate to this workload was **not verified**. Do not assume the Developer-plan table or an account's trial is a permanent free tier.
- The API key is required. Current service data processing is governed by Groq's Services Agreement and Data Processing Addendum; the public website Privacy Policy itself says it does not govern customer API data. Review API terms before sharing any reference content.
- No API call, account, model, quota or regional access from India was tested. Model status/pricing may change; a preview model is not a durable production dependency.

### Workload estimate (not a quota claim)

For configurable daily work, batch text and image candidates instead of one request per item:

1. Generate 15–20 ideas in one structured request.
2. Critique/shortlist the set in one request.
3. Rank 3–5 media candidates in small image batches (Groq's current listed vision model permits at most 3 images/request).
4. Evaluate 3–5 low-resolution rendered candidates using a few sampled frames each, ideally in batched calls.
5. Produce metadata for the two final Reels.

**Planning estimate:** roughly 6–12 API calls/day and roughly 10k–40k text tokens/day for a batched workflow, plus about 8–20 image inputs depending on sampling and retries. This is a configurable order-of-magnitude estimate, not measured usage. Token counts depend on prompts, output, frame sampling and model. Image-token accounting differs by provider. Per-item calls, regeneration or tool use can increase usage materially.

Public documentation does not establish that either free entitlement will sustain this workload. Before Phase 9, check exact model-level console quotas and free-only eligibility. Keep text concise, cache analyses keyed by asset hash, sample only informative frames, batch where the API permits, set daily request/token budgets and disable paid billing. **Never switch to a paid provider silently.** On quota exhaustion, use validated cached briefs/ideas or defer generation and report that two acceptable Reels could not be made.

Sources: [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [models](https://ai.google.dev/gemini-api/docs/models), [image understanding](https://ai.google.dev/gemini-api/docs/image-understanding), [structured output](https://ai.google.dev/gemini-api/docs/structured-output), [available regions](https://ai.google.dev/gemini-api/docs/available-regions), [Gemini terms/data use](https://ai.google.dev/gemini-api/terms), [Groq models](https://console.groq.com/docs/models), [Groq rate limits](https://console.groq.com/docs/rate-limits), [Groq vision](https://console.groq.com/docs/vision), [Qwen model details/pricing](https://console.groq.com/docs/model/qwen/qwen3.8-27b), [Groq structured output](https://console.groq.com/docs/structured-outputs).

## Licensed media discovery

No keys were used and no API search/download was performed.

| Source | Documented capabilities and recurring limits | Licensing/risks | Recommendation |
|---|---|---|---|
| Pexels API | Photos and videos; API key requested through a Pexels account. Current docs: default 200 requests/hour and 20,000/month. Photo search has portrait/landscape/square, size/color, metadata and source links. Video results expose dimensions, duration, creator, file variants and preview frames. | Free use under Pexels license; API guidelines require a prominent Pexels link and recommend creator credit when possible. Do not redistribute raw files or replicate Pexels as a stock service. Rights of recognizable people/brands still require care. Current locale list does not include Hindi/en-IN. | Strong documented photo+video adapter candidate. Cache metadata; display source/credit; derive portrait status from dimensions if filters are missing. Recheck terms/quota at integration. |
| Pixabay API | Photos and videos, vertical/horizontal image orientation, category, minimum dimensions, language and popular/latest ordering. Default 100 requests/60 seconds. Result metadata includes author, dimensions, tags and usage metrics. Full-resolution image API fields may require approval. | API response caching required for 24 hours; intended for real human requests; no systematic mass downloads. Show where results came from when displaying them. Terms distinguish older CC0 items from newer content licenses; no standalone redistribution, and likeness/trademark/property rights may still apply. API search language list does not include Hindi. | Good second photo+video source, but throttle/cache, avoid bulk acquisition, store item/license provenance and check source terms. |
| Mixkit | Official license page has per-item Free and Restricted licenses for stock video and other asset types. No official public search API was established in this investigation. | Do not automate site scraping/download. Manual selection only, and check the license label on each asset. | Useful optional user-curated local library, not the automatic discovery backbone. |
| Coverr | Official developer page advertises stock-video/music REST API, API key, search/filter metadata and 50 calls/hour for a free Demo key without a credit card. | Same license restricts raw-file resale/bulk downloading and requires a visible app-level “Videos by Coverr” link for free Demo apps. The developer page says production API use is on Pro/Ultimate plans. This is not confirmed as sustainable ₹0 production use. | Do not make it a production dependency unless current terms explicitly authorize the intended ongoing free use. |
| User-owned/licensed local library | Works offline and provides stable rights/provenance if the user records source, license and download date. | Storage and curation are user-managed. Never commit reference or downloaded media to the public repository. | Required resilient fallback; retain original license/provenance sidecars. |

Pexels/Pixabay both describe commercial-use permissions subject to their restrictions, but platform licensing does not automatically clear every identifiable person, trademark, private property, or third-party right. ReelStudio's final compositing must be transformative and must not redistribute stock files as standalone downloads.

Official sources: [Pexels API docs](https://www.pexels.com/api/documentation/), [Pexels license](https://www.pexels.com/license/), [Pixabay API docs](https://pixabay.com/api/docs/), [Pixabay Terms](https://pixabay.com/service/terms/), [Mixkit license](https://mixkit.co/license/), [Coverr API](https://coverr.co/developers), [Coverr license](https://coverr.co/license).

## Trend discovery and music recommendations

### Trends

- **YouTube Data API:** `videos.list` with `chart=mostPopular`, `regionCode=IN`, and optional category returns regional popular-video metadata; localizable metadata can use `hl`. `videos.list` costs 1 quota unit. The documented default project allocation is 10,000 units/day; `search.list` has a distinct 100 calls/day bucket and costs 100 units/call. API key/project setup is required for public queries. Keep searches few and batch IDs.
- YouTube trends represent YouTube, not Instagram. A popular video/chart is an **indirect signal**, not evidence that a sound or format is trending in Reels. Metadata and title patterns can be analyzed, but do not download/reuse video content.
- **Google Trends API:** official documentation still describes a limited alpha, with tester applications and no open general availability. Documented data covers a rolling five years with daily/weekly/monthly/yearly aggregation and regions/subregions. Its signal is Google Search interest, not absolute volume or Instagram popularity. Do not depend on alpha access.
- **RSS:** permitted publisher RSS feeds can provide fresh topic signals at low resource cost, but each feed's terms, attribution, refresh rate and data retention rules must be checked. RSS is not a universal trend API.
- Do not scrape Instagram or infer access to non-public trending data. Google Trends website automation is not a substitute for an approved API.

### Music

- No official, generally accessible Instagram API for all trending Reels audio was verified. Do not scrape Instagram for audio rankings.
- Music mood/genre can be selected from a creative brief; song/artist suggestions can be informed by legitimate public charts or licensed metadata sources if their current terms/API are confirmed.
- YouTube regional popularity is indirect evidence only. A matching mood is not proof of popularity. Report source, geography, date and signal; label a track “Instagram-trending” only with current, verifiable Instagram-specific evidence.
- The safest final workflow remains: provide emotion/genre/keyword recommendations; user searches and selects permitted audio within Instagram. Never download or attach copyrighted tracks.

Sources: [YouTube quota costs](https://developers.google.com/youtube/v3/determine_quota_cost), [videos.list](https://developers.google.com/youtube/v3/docs/videos/list), [YouTube API policies](https://developers.google.com/youtube/terms/developer-policies), [Google Trends API](https://developers.google.com/search/apis/trends), [Google Trends alpha announcement](https://developers.google.com/search/blog/2025/07/trends-api).

## Multilingual originality and duplicate detection

1. Hash reference assets and generated media with SHA-256 for exact duplicates.
2. Preserve original text and create a normalized comparison copy (Unicode normalization, casefold where appropriate, whitespace and punctuation normalization). Do not remove Devanagari vowel signs, nukta or combining marks.
3. Use a standard-library exact/near-string baseline first; a lightweight fuzzy library is optional if tests justify it.
4. Compare image/video frames with a perceptual hash or low-cost frame similarity after FFmpeg/Pillow preprocessing; avoid treating resized/compressed copies as new.
5. Cross-language semantic similarity is not solved by string normalization. Local sentence-transformers depends on PyTorch; current PyPI metadata has Windows x64 wheels but no Windows ARM64 wheel for its current PyTorch distribution. ONNX Runtime has a cp312 Windows ARM64 wheel, but a compatible, small multilingual model/export and its accuracy were not installed or tested.
6. Gemini embeddings or other API embeddings are conditional on current free-model support, quotas, privacy and authorization; no embedding endpoint or model was live-tested.

**Recommendation:** deterministic normalization + hashes + fuzzy text/image comparison first; optional cloud embeddings only for authorized text after privacy and free quota verification. If semantic similarity cannot be evaluated safely/free, retain human review and do not claim perfect cross-lingual duplicate detection.

## Storage, retention and recovery

SQLite is available in Python's standard library. SQLite transactions provide atomic commits on supported filesystems; use a single local database, short transactions, schema migrations and SQLite's backup API rather than copying an actively changing database file. YAML/JSON suit small settings and human-readable knowledge records; SQLite suits indexed history and metadata.

Write outputs to a temporary file in the same volume, validate with FFprobe, then rename atomically. Store media provenance/license alongside a stable asset hash. Keep job status/checkpoints in SQLite so an interrupted run can resume or safely restart. Use a lock/idempotency key such as a local date + generation run ID to prevent duplicate daily work.

Never automatically delete reference originals or approved final outputs. Apply configurable retention to reproducible temporary candidates and caches only; log cleanup actions and offer backup/export. Public Git history must never contain reference media, API keys, database files or generated private videos.

### Output-storage estimate

Assumption for planning only: 15-second final H.264 clip at 6–8 Mbit/s, 30 FPS. Size is bitrate × duration ÷ 8; container/audio overhead is omitted. Two final videos/day:

| Retention | At 6 Mbit/s | At 8 Mbit/s |
|---|---:|---:|
| 30 days | ~0.68 GB | ~0.90 GB |
| 90 days | ~2.03 GB | ~2.70 GB |
| 365 days | ~8.21 GB | ~10.95 GB |

Three to five 15-second candidate renders at the same rates require approximately 34–75 MB per daily candidate batch before cleanup. If every candidate is retained all year, this adds roughly 12–27 GB/year depending on candidate count/bitrate. These are arithmetic estimates, not measured Reel bitrates. Downloaded source clips, reference media, logs and backups are additional and should have separate user-configured caps. Current free disk space is ample for final output estimates, but is not a guarantee of future capacity.

## Local automation feasibility

Windows Task Scheduler is suitable for a local once-daily task, but no task was created or tested.

- Set the executable to the project `.venv\Scripts\python.exe` (or installed `reel.exe`), pass an explicit working directory and write sanitized logs.
- Use a single stable task name and a database/file lock so deployment cannot create duplicates.
- `StartWhenAvailable` allows a missed time-based run to start later; the documented default delay is 10 minutes. A powered-off laptop cannot run at the scheduled time. It can only catch up later when started if the setting/task conditions permit.
- `WakeToRun` can wake a sleeping/hibernating device when Windows/device power settings allow it. It does not power on a shut-down laptop.
- Battery policy is configurable (`DisallowStartIfOnBatteries` defaults to true). Decide explicitly whether a resource-heavy run is AC-only.
- “Run whether user is logged on or not” uses a Task Scheduler logon type and may require locally configured credentials/permissions. Keep those out of source control and logs; do not create the task in this investigation.
- Internet failures should cause bounded retries and a clear failed/deferred run state. Do not spin indefinitely, duplicate outputs, or choose paid APIs as fallback.

Sources: [StartWhenAvailable](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-startwhenavailable), [WakeToRun](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-waketorun), [battery condition](https://learn.microsoft.com/en-us/windows/win32/taskschd/tasksettings-disallowstartifonbatteries), [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html).

## Resource and performance estimates

### Measured

- Three-second 1080x1920 synthetic FFmpeg encode: 0.58–3.90 seconds; approximately 221–366 MiB sampled process working set. Heavy noise/vignette static case was slowest.
- Isolated Pillow/NumPy tests used a 320x568 image; resizing and basic statistics succeeded. This does not benchmark a full reference archive.
- No local model, OpenCV processing pipeline, network API, media download or daily integrated pipeline was measured.

### Planning guidance (not a promise)

- Run one FFmpeg render at a time; begin with a small preview (e.g. 270x480) for rough candidate review and render approved candidates at 1080x1920.
- Extract only a few representative frames per video for screening. Batch image analysis only where the provider's current image limit permits it.
- Keep at least 2–3 GiB RAM available to Windows and normal user applications; avoid local LLMs. Current free RAM fluctuated to 4.29 GiB at measurement time.
- Cap CPU concurrency at one render job initially; use a configurable target around 60–70% rather than maxing every core. The existing config's 80% is a ceiling setting, not a measured safe target.
- At 6–8 Mbit/s, Internet transfer for a 15-second output is ~11–15 MB per file, excluding source media/API requests. Source download bandwidth is the largest unmeasured variable.
- Synthetic 3-second render times must not be directly scaled into a production daily-time guarantee. Higher-quality footage, text effects, browser startup, candidate count and provider/network latency change results. The integrated daily duration remains **UNVERIFIED**.
- No GPU/NPU requirement is justified by tests. Battery/thermal behavior, sustained multi-minute runs and native ARM FFmpeg performance remain unmeasured.

## Failure scenarios and safe fallback behavior

| Failure | Recommended behavior |
|---|---|
| Gemini/Groq unavailable, quota exhausted or model removed | Retry with bounded backoff only on transient failures; use cached validated briefs/ideas or defer. Never switch to a paid tier silently. |
| No free model entitlement or uncertain billing status | Disable provider call; expose a clear setup/blocker message. Do not activate billing automatically. |
| Pexels/Pixabay unavailable, quota exhausted or no good results | Use already licensed local assets or defer the affected candidate. Do not use scraping or unlicensed copies. |
| Media endpoint changes its license/API | Fail closed for new downloads until terms/adapter are revalidated; keep provenance for previous assets. |
| Trend source unavailable | Reuse dated trend cache within configured freshness; otherwise make non-trend-specific creative content or defer. |
| Internet unavailable | Continue only with local authorized media and cached inputs if quality criteria still pass; otherwise record a skipped run. |
| Browser/Edge rendering fails | Capture sanitized diagnostics, retry once with a clean context; retain the text brief and report; do not silently substitute poor typography. |
| FFmpeg fails or output is corrupt | Validate exit code and FFprobe; keep the prior approved outputs and temporary inputs for diagnosis, then clean only after explicit retention rules. |
| Low disk | Check free space before download/render; stop cleanly before partial output; never delete references/finals automatically. |
| Laptop asleep/off or missed trigger | Wake only where supported/configured; catch up at next available start; never claim execution while fully powered off. |
| Candidate is repetitive or below quality bar | Reject and optionally regenerate within a bounded budget. If fewer than two pass, report fewer than two; do not lower quality to satisfy the target. |
| Interrupted run/restart | Persist checkpoints and stable run IDs; resume or mark failed idempotently; avoid duplicate daily jobs and outputs. |

## Cost assessment

| Component | Classification | Cost/risk controls |
|---|---|---|
| Python, Git, SQLite, Typer, PyYAML, Pytest, Ruff | Free/open source | Existing project environment; maintain dependency bounds |
| FFmpeg | Free/open source build; current executable is a third-party GPL-enabled build | Already installed. Keep codec/build licensing in mind if redistribution changes; no binary is committed |
| Playwright | Free/open source | Package is modest, but matching browser installs consume extra disk; reuse installed Edge |
| Pillow, NumPy, OpenCV | Free/open source | Pillow/NumPy runtime tested in an isolated target; OpenCV wheel documented, not installed |
| Google Fonts listed above | Free under SIL OFL | Preserve license if font files are bundled; do not redistribute Windows system fonts |
| Gemini API | Free with model-specific recurring limits, plus paid tiers | Free tier is not unlimited; account/project quota varies; do not attach billing; unpaid prompts/files may be reviewed/used to improve services |
| Groq API | Model pricing published; free allocation not verified as guaranteed for this workload | Current Qwen vision model has per-token rates; require explicit free allowance and disable paid usage |
| Pexels API | Free with recurring request limits/restrictions | Key, attribution link, credits where possible and API/license compliance |
| Pixabay API | Free with rate/cache/automation restrictions | Key, 24-hour API-response caching, no systematic mass downloads |
| Coverr API | Free Demo quota; production API use stated to require paid plans | Not a zero-cost production dependency without written/current clarification |
| Mixkit | Free or restricted per asset license | Manual item-by-item license checks; no scraping |
| YouTube Data API | No-charge quota allocation with daily/unit limits; additional access/terms may change | API key/project; monitor quota and policies; no video downloading |
| Google Trends API | Alpha/limited tester availability | Not generally available; do not rely on access |
| Tesseract | Free/open source (Apache-2.0) | Windows ARM64 binary/traineddata not verified; no install |
| Local embeddings / PyTorch | Not required | Avoid model downloads and native ARM64 PyTorch dependency; no local LLM |
| Windows Task Scheduler | Included with Windows | No cloud scheduler or server |

Zero software/service expenditure does not mean zero electricity, Internet or laptop operating cost. Treat any API that can incur charges as disabled unless the user explicitly approves a paid plan. Set budget/quota alerts where available, do not store payment details in the project, and fail closed at the free-tier boundary.

## Technology feasibility matrix

Status definitions are above. “Runtime” distinguishes this host's actual execution from package/documentation support.

| Component / purpose | Proposed technology | ARM64 / Python compatibility | Cost | Install / runtime status | Free limits / risks | Fallback and recommendation |
|---|---|---|---|---|---|---|
| CLI/config | Python 3.12, Typer, PyYAML | Native ARM64 | Free | **VERIFIED** in project | No material quota | Keep |
| Video decoding/rendering | FFmpeg + libx264 | Current binary is x64 under emulation | Free build | **VERIFIED** synthetic runtime | Emulation, binary build/license and sustained speed | CPU encode baseline; native ARM build only after benchmarking |
| Static, animated, moving backgrounds | FFmpeg filters | Same as above | Free | **VERIFIED** synthetic POCs | Synthetic content is not quality evidence | Continue to rendering phases with licensed fixtures |
| Typography | Python Playwright + installed Edge | ARM64 Python/driver + ARM64 Edge | Free | **VERIFIED** browser/screenshot/Hindi | Edge version changes; Playwright package includes driver; no Chromium pinned | Reuse Edge; install no extra browser unless needed |
| English/Hindi font rendering | Edge CSS; Nirmala local; OFL fonts planned | Runtime font tested locally | Free | **VERIFIED** Nirmala local browser and FFmpeg drawtext sample; font family set is **DOCUMENTED** | Windows fallback is not portable; bundled fonts need license/coverage tests | Bundle selected OFL fonts later with licenses |
| Image stats | Pillow + NumPy | Native `win_arm64` wheels | Free/open source | **VERIFIED** isolated runtime | Package versions update | Recommended lightweight first step |
| CV/motion | OpenCV headless | PyPI publishes ARM64 wheels | Free/open source | **DOCUMENTED**, not installed/runtime-tested | Wheel availability does not prove codec/plugin behavior | FFmpeg + Pillow/NumPy first; add OpenCV only for a clear need |
| OCR | Tesseract 5 + `eng`/`hin` traineddata | Engine binary ARM64 not established | Free/open source | **DOCUMENTED** language support; runtime **UNVERIFIED** | Decorative Reel text hurts accuracy; third-party Windows installer | Optional OCR, manual annotation fallback |
| Multimodal reference review | Gemini selected image model | Service, not local ARM-bound | Free for limited models; then paid | **DOCUMENTED**, no account/request | Per-model dynamic quotas; free data may be reviewed/used to improve | Local analysis/manual notes; only authorized non-sensitive images |
| Groq text/vision | Current Qwen model | Service, not local ARM-bound | Paid token price published; free entitlement unverified | **DOCUMENTED**, no API request | Preview model, image max and changing rate limits | Only if a permanent free allowance is confirmed; otherwise exclude |
| Media discovery | Pexels/Pixabay APIs | HTTP APIs are platform-independent | Free with limits | **DOCUMENTED**, no live key/request | Attribution, cache, non-bulk automation, rights limitations | Both adapters plus local licensed library |
| Additional media sources | Coverr/Mixkit | Coverr REST; Mixkit manual | Restricted free / paid production tier | **DOCUMENTED/CONDITIONAL** | Coverr production tier; Mixkit per-item license, no API established | Optional manual assets; do not scrape/require |
| Trend proxy | YouTube Data API | HTTP API | Quota-limited | **DOCUMENTED**, no API key/call | Search quota costs 100, represents YouTube only | Low-frequency regional popular-video signal |
| Google Search trends | Google Trends API | HTTP service | Alpha access | **CONDITIONAL** | Limited testers; not generally available | Treat as optional; RSS/YouTube proxy |
| Instagram Reels/audio trends | Official public API | N/A | Unverified | **UNVERIFIED** | No general official trending-audio endpoint verified; scraping prohibited | Do not claim Instagram trending; give user search keywords |
| Duplicate detection | Hashes, Unicode normalization, fuzzy compare | Standard library + Pillow/NumPy | Free | Hash/normalization **DOCUMENTED**; no production corpus tested | Cross-script semantic duplication not solved | Deterministic first; optional API embeddings later |
| Multilingual embeddings | sentence-transformers / ONNX Runtime | PyTorch current Windows wheel x64-only; ONNX wheel ARM64 listed | Model download/service limits | **DOCUMENTED/CONDITIONAL**, no model tested | Torch ARM64 runtime barrier; model size and quality unmeasured | Deterministic fallback; assess ONNX model separately |
| Persistent metadata | SQLite + YAML/JSON | Built into Python/local | Free | **DOCUMENTED** standard-library/local fit | Protect DB backups; data growth governed by retention | SQLite for indexed history; atomic output writes |
| Daily automation | Windows Task Scheduler | Built-in Windows | Free | **DOCUMENTED**, no task created | Sleeping/off/battery/logon/credentials conditions | One local task, missed-start, idempotency and logs |
| Local LLM | Ollama/large model | No verified native performant route | NOT REQUIRED | Not installed/tested | User reported slow CPU models; model downloads consume disk/RAM | Cached ideas and bounded delayed retries |

## Official sources checked

Sources in this report were accessed on 2026-12-12; account quotas, licenses and documentation can change:

- [FFmpeg filters](https://ffmpeg.org/ffmpeg-filters.html), [FFmpeg download/build overview](https://ffmpeg.org/download.html)
- [Playwright Python introduction/system requirements](https://playwright.dev/python/docs/intro), [browser channels and browser installs](https://playwright.dev/docs/browsers)
- [PyPI Pillow](https://pypi.org/project/Pillow/), [NumPy](https://pypi.org/project/numpy/), [OpenCV](https://pypi.org/project/opencv-python/), [ONNX Runtime](https://pypi.org/project/onnxruntime/), [PyTorch](https://pypi.org/project/torch/), [sentence-transformers](https://pypi.org/project/sentence-transformers/)
- [Tesseract manual](https://tesseract-ocr.github.io/tessdoc/), [Tesseract trained data](https://tesseract-ocr.github.io/tessdoc/Data-Files-in-different-versions.html)
- Google/Groq model, pricing, quota, terms and vision links in [AI provider feasibility](#ai-provider-feasibility-and-quota-reality)
- Pexels, Pixabay, Coverr and Mixkit terms/API docs in [Licensed media discovery](#licensed-media-discovery)
- YouTube and Google Trends policies/API docs in [Trend discovery and music recommendations](#trend-discovery-and-music-recommendations)
- [SIL Open Font License](https://openfontlicense.org/) and family-specific Google Fonts OFL files in [Font licensing and candidates](#font-licensing-and-candidates)
- Microsoft Task Scheduler and SQLite sources in [Local automation feasibility](#local-automation-feasibility) and [Storage, retention and recovery](#storage-retention-and-recovery)

## Public repository security review

- The repository is public. API keys were neither created nor used. `.env.example` contains empty values only.
- Local reference/media folders, assets, `.env`, secrets, credentials, databases, logs, caches, virtual environments, generated video formats and temporary POCs are excluded by `.gitignore`.
- No reference images/videos, downloaded provider assets, generated private Reel, local database, API key, browser binary or model was added to the repository.
- Temporary FFmpeg images/videos, typography screenshots, isolated Pillow/NumPy packages and isolated Playwright package were created under ignored `temp/` and removed after testing.
- Changed files and the final working tree were reviewed. The `.gitkeep` exceptions preserve only empty placeholder files; representative media and private-data paths remain ignored.

## Remaining uncertainties and blockers

### Phase 2 validation

- Engineering completion is distinct from validation against real material. The user must supply or identify reference material they are authorized to analyze; preserve it locally and outside public Git.
- Confirm accepted reference formats and volume. FFmpeg/Pillow feasibility supports common still/video handling, but real-user-corpus behavior has not been benchmarked.
- Do not upload private references to unpaid AI services. Any cloud analysis requires explicit, informed user approval and review of current provider data terms.

### Outstanding investigations for future phases

- Phase 4: choose exact font binaries/weights and validate Hindi shaping, line breaks, screen composition and readability on final-size output.
- Phases 5–8: benchmark longer real licensed media, final bitrate, thermal/performance behavior and hardware acceleration only if worthwhile.
- Phase 9: verify actual Gemini/Groq account-level free quotas, model availability, region and data terms before
  integration. No zero-cost claim until account-verified; do not activate billing silently.
- Phase 11: if approved, obtain provider credentials through the user; re-check each source's license, cache policy,
  API quota and attribution.
- Phases 13–15: determine sustainable trend/music metadata sources; Instagram-specific audio trending is not established.
- Phase 16: benchmark multilingual duplicate detection against a manually labelled bilingual/Devanagari corpus.
- Phase 21: configure and test Task Scheduler only after the integrated pipeline is reliable.

External API credentials/alpha access were not required to complete Phase 0, but they prevent live service/quota verification. Recheck account-level free quotas and terms in the relevant future phases before integrating providers; do not enable billing by default.
