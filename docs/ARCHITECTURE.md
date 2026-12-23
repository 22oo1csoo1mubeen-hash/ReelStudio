# ReelStudio Architecture

## Current implementation

Phase 1 provides:

- A standard `src` Python package.
- A Typer CLI with `--help`, `--version`, `doctor` and `status`.
- Centralized YAML configuration with validation.
- Project directory resolution and local directory creation.
- Phase documentation and automated tests.

Phase 2 provides:

- Recursive reference discovery, SHA-256 identity and exact duplicate inventory.
- FFprobe/FFmpeg media validation and content-stable local SQLite storage.
- Representative video-frame extraction with cache integrity checks.
- Pillow/NumPy image measurements and sparse-frame low-confidence temporal comparisons.
- Human annotation persistence and provenance.
- Local JSON/HTML reference reports.
- Local technical and visual reference analysis, annotations, and reports (Phase 2A).

Phase 2A is completed and approved. Phase 2B semantic implementation and coverage are also completed and approved; the
semantic run passed 74 automated regression tests with reported financial expenditure of $0.

Phase 2B is completed and approved. It adds versioned semantic observation contracts, Gemini and Groq multimodal API
adapters, an optional local Ollama adapter, strict local response validation, per-reference SQLite results and correction
storage, content-hash/prompt/model cache checks, daily provider request budgets, bounded retries and private HTML reports.
The completed corpus was analyzed with Gemini. Cloud processing requires `--allow-external-media` on each run; no API is
invoked automatically. Video inputs reuse the existing representative-frame cache and send a bounded chronological frame
sequence, not the full source video.

The private collection has 121 files (50 image files including one exact duplicate, and 71 videos) and 120 unique
references (49 unique images and 71 videos). Technical and semantic analysis coverage is 100%; semantic persistence
contains 1,418 observations and 184 relationships. Preserve the ignored
`data/references.sqlite3` database and associated private source/cache files as Phase 3 inputs.

Phase 3 is completed and approved. The v6 SQLite migration adds private
aggregate tables for normalized terms, recurring profiles, relationship patterns and build metadata. Phase 3 reads only
complete, current, hash-matched semantic records whose reference remains present. It derives a deterministic SHA-256
input fingerprint and atomically replaces the aggregate snapshot in one SQLite transaction. An unchanged input set is a
no-op; a failed write preserves the previous snapshot. The original Phase 2 semantic rows remain untouched.

The knowledge layer uses extensible `(dimension, attribute, canonical value)` terms and conservative, field-specific
aliases. It preserves source variants, unique-reference support, model confidence labels and human-confirmation counts.
Recurring profiles are frequent cross-dimension feature pairs with support from at least three unique references; their
additional shared features and support counts explain variation. Relationship patterns aggregate only the structured
source/target attribute and value pairs from the 184 Phase 2 relationships. Generated descriptions and evidence prose,
visible text, meaning, creator identity and raw media are not copied into aggregate tables. All profile/reference
associations are descriptive, not causal or effectiveness claims. Model confidence labels are uncalibrated and shown
separately from support counts.

`reel knowledge` provides deterministic build, status, profile list/inspection, multi-attribute retrieval, local report
and validation commands. Retrieval is local and returns evidence support, matched filters, alternatives or explicit
insufficient-evidence results. Reports are written only below ignored `references/reports/`; the database remains under
ignored `data/`. No provider or network access is used by Phase 3.

## Planned modules

- `core`: shared types, configuration and orchestration primitives.
- `knowledge`: private normalized term aggregates, explainable profiles, relationship evidence and local retrieval
(Phase 3 completed and approved).
- `rendering`: typography and still/moving visual rendering.
- `typography`: structured typography specs, local font coverage, Edge text measurement, PNG overlays, visual samples and benchmarks (Phase 4 completed and approved).
- `composition`: validated photo/video composition input, transformed-frame analysis, candidate scoring, knowledge priors,
  Edge-measured typography and optional integration with the existing Phase 5/6 renderers (Phase 7 completed, validated and owner-approved).
- `creativity`: multilingual and creative-direction intelligence.
- `media`: authorized media discovery and processing.
- `trends`: permitted internet research and trend memory.
- `music`: legally appropriate music recommendations.
- `quality`: originality, diversity and automated evaluation.
- `pipeline`: end-to-end candidate generation and ranking.
- `storage`: SQLite persistence and local asset management.

## Data flow

Reference analysis and trend inputs feed creative knowledge. A future pipeline will combine that knowledge with content
direction and licensed background media, render multiple candidates, evaluate and rank them, and publish only local outputs.
Temporary intermediates remain in `cache/`; final assets remain in `output/`.

## Dependency relationships

Phase 1 remains usable when optional components are absent. Phase 4 declares Playwright in the project runtime for the
authorized local typography feature. FFmpeg currently runs as an x64 binary under Windows emulation. Phase 2B semantic
HTTP adapters use the Python standard library and add no provider SDK runtime dependency.

## Local-first and resource strategy

SQLite and YAML/JSON hold project knowledge. FFmpeg and Pillow/OpenCV perform only needed local operations. Models and
downloads must be optional, bounded, and selected for Windows ARM64/x64 compatibility. CPU and memory limits remain
configuration-driven.

Use the tested CPU-based `libx264` path as the baseline. Do not assume Qualcomm GPU acceleration from encoder/filter listings.
For typography, the tested approach is Playwright with an existing ARM64 Edge browser and local fonts; avoid installing a
separate browser until an explicit need is established.

Phase 4 uses the Playwright Python sync API and installed Edge stable channel (`msedge`). It embeds checked local OFL font
assets into each isolated page, performs script-aware browser shaping and measures the real laid-out text before writing
transparent RGBA PNG overlays. The new runtime dependency is Playwright constrained to the verified 1.66 ARM64-compatible
release range; no Chromium download is required. Samples, reports and outputs remain in ignored local report storage.
The font catalog is bundled with its OFL texts, upstream source revisions and SHA-256 hashes. The Phase 3 knowledge layer
is read-only and returns aggregate support/provenance metadata; no reference-derived text or media enters render output.

Phase 5 implements a local photo pipeline in `rendering`: validated JSON/Python specs, Pillow/NumPy image preparation,
EXIF and ICC handling, center/anchor/focal/explicit crops, supplied protected regions, optional grade/effects, static or
bounded photo-only frame motion, fixed RGBA overlay composition, a sequential RGB pipe to FFmpeg `libx264`, cover
generation and full FFprobe/decode validation. The modules separate specs, image handling, tools, rendering, validation,
read-only generalized knowledge retrieval and private gallery generation. Source images remain unchanged. User-supplied
focal/protected-region instructions are explicit data; no semantic subject detector, inferred focal point or automatic
asset search is implemented. Phase 7 adds a separate optional background-aware text planner. The approved private creative gallery contains 15
distinct licensed evaluation sources, original Phase 4 overlays and a separate technical comparison page. It is a local
visual benchmark and remains Git-ignored; evaluation photos are not bundled as a stock library. Phase 5 was approved on
2026-12-17.

Phase 6 was approved on 2026-12-18 after review of the private 15-Reel gallery. `rendering/video_spec.py` defines a separate validated moving-footage
contract while reusing Phase 5's crop, grade and effect data objects. `rendering/video.py` inspects streams, computes
retained crop resolution and fixed protected-region feasibility, applies trim/speed/crop/color filters, composites an
independent Phase 4 RGBA overlay, strips source audio, encodes with the existing CPU x264 toolchain, extracts a cover,
and validates the MP4 through FFprobe plus full decode. The default stream is the first video stream; callers may select
another by FFprobe's global stream index. HDR and explicit non-BT.709 inputs fail closed pending a verified conversion.
Repeat loops currently support
the entire untrimmed source with a hard cut only. No subject tracking, trend or asset discovery, automatic composition,
music, or later-phase pipeline work is introduced. `rendering/video_benchmark.py` measures five synthetic portrait and
landscape code-path cases and a Phase 4 overlay; those patterns do not validate visual quality. Current integration tests
use synthetic inputs across MP4/MOV/MKV/WebM.
The approved licensed-footage gallery and its provenance report remain private and Git-ignored.
Phase 7 is completed, validated and approved; its optional composition layer preserves manual Phase 4-6 rendering contracts.

Phase 7 adds `composition/spec.py`, `analysis.py` and `engine.py` as an optional layer. It analyzes already transformed
representative output frames, ranks a bounded set of layouts using measured typography, explicit hard constraints and
explainable visual metrics, and can render through the existing still or moving renderer. Phase 3 aggregate knowledge is
read-only and contributes a capped soft prior. Video analysis maps output sample times through trim and playback speed;
rendered text remains fixed through the clip. The implementation does not recognize semantic objects or track subjects.
`reel compose plan` is read-only with respect to source media; `reel compose render` writes user-requested outputs and local reports. Private gallery media, candidate previews, source provenance and reports are ignored by Git.

Phase 8 adds `rendering/unified.py` as the stable `ReelRenderer` API for future creative-intelligence callers. It takes
the validated `CompositionSpec`, shares one composition and validation workflow across static photos, explicitly
animated photos and moving video, and dispatches into the existing Phase 5/6 renderers. `reel render reel` exposes the
same interface; legacy `reel static`, `reel video` and `reel compose` commands remain available. The unified export
profile defaults to 1080x1920, 30 fps, silent MP4/H.264/yuv420p, CRF 19 and the existing CPU `veryfast` preset while
preserving supported caller overrides. Unless set explicitly, it selects a midpoint cover for all background types.
Composition candidate text is browser-measured in one bounded batch, and local font bytes and cmap coverage are cached
with size/mtime invalidation. Full FFprobe and decode validation remains in each existing renderer. Private Phase 8
benchmarks, source provenance and review media stay Git-ignored. Phase 8 adaptive defaults preserve explicit caller
values; the revised gallery passed technical validation and was owner-approved on 2026-12-21. Phase 9's AI integration
is authorized and in development; its requests use a separate provider, prompt, budget and usage layer. Do not transmit
private reference-derived knowledge to a provider without separate informed authorization.

Phase 9 adds `intelligence/` as the single API for later model-assisted tasks. Requests declare their task, required
capabilities, language, schema, generation limits and optional context. A dated registry allows only a configured
free-tier model whose capabilities cover the request. The generic Gemini adapter reuses Phase 2B's standard-library HTTP
transport and credential loader; a deterministic mock is local-only. Routing records its reason and has no automatic
fallback while only Gemini is verified. Structured output is parsed and validated locally before returning. A private
SQLite ledger stores reservations, attempts, outcomes, safe HTTP status/error codes, provider-reported tokens, local
input estimates, output-token reservations, request pacing and cooldowns, without prompts or secrets. Knowledge Base
retrieval emits compact generalized traits; external use fails closed unless a caller separately authorizes it.
Phase 9 was completed, validated and owner-approved on 2026-12-21. The initial evaluation sent synthetic cases only. Prompt refinement used the same synthetic image and an owner-authorized dimension-only aggregate of Knowledge Base diversity; it excluded exact patterns, source text, IDs, evidence and media. Gemini 3.8 Flash remains an opt-in free-tier comparison candidate after timing out; the configured default remains 3.5 Flash Lite.

Phase 10 adds `creativity` request/candidate contracts, prompt construction, integrity checks, aggregate writing-structure retrieval, configurable example guidance, persistence and reporting over the Phase 9 client. The system inspects local visible text only to derive coarse shape categories and unique-reference support counts; private text, IDs, evidence and media are stripped before request construction. Owner-approved examples are selected by language/theme/format, with a local similarity guard. Prompt v4 structures a concept and audience connection before final display text. Optional manually curated research fields are accepted without automated trend claims. Candidates and prompts persist in ignored `data/intelligence.sqlite3`; private reports remain under ignored `references/reports/`.

Phase 10 completed and was owner-approved on 2026-12-22. The v4 pilot generated 12 candidates (four per language), with 11 passing final checks and one English-only item rejected as Hinglish. One v2 English-only Hinglish label was also reclassified. The planned 54-candidate evaluation was not run. Direct category-specific reference structure guidance is used only where evidence meets support requirements; otherwise it is explicitly labeled language-level. The full native Windows regression passed 193 tests in 65.32 seconds, including real FFmpeg/FFprobe integration; Ruff lint, formatting and `git diff --check` passed. The current local Gemini quota-day ledger is 11/16 reservations and 14,456/20,000 estimated-plus-reserved tokens. HTTP 503 reservations remain counted; a confirmed pre-inference denial is reconciled. No additional expenditure.

Phase 11 is completed, validated and owner-approved. `media/background_*` provides Pixabay photo/video and anonymous Openverse photo adapters, subject-led queries with normalized synonym-aware essential subjects separate from soft aesthetic preferences, local coarse Knowledge Base scoring, SQLite search/candidate/provider-event/rejection/use persistence, guarded downloads, media validation, and a private gallery. Search is user-invoked, sequential, paced and cached for 24 hours. HTTP 429 responses preserve rate headers and persist a cooldown; the CLI does not retry in a loop. Pixabay credentials are read only from the ignored local environment file or process environment. Searches send short visual queries derived from user briefs, never full display text or private references. Downloads use HTTPS and provider-specific allowlists; local size/library limits and effective portrait crop thresholds are enforced. Video candidates pass FFprobe and full FFmpeg decode; photos pass Pillow decode and EXIF-aware measurement. Twenty distinct videos passed full validation; the owner approved 10 selected videos and two qualifying Openverse photos and accepted the reduced photo pilot. Pixabay video discovery is operational; Pixabay full-resolution photo access is pending; Openverse anonymous rate limits constrain further searches; Pexels requires an available key. Full-resolution entitlement does not authorize unattended search. Automated metadata filtering, sampled-frame inspection and owner approval are distinct; tags do not provide semantic subject detection. Per-asset production use still requires local acceptance and applicable license/third-party-rights review. See [Background discovery engine](BACKGROUND_DISCOVERY_ENGINE.md).

## Phase 12: creative direction

`direction` composes a local `CreativeBrief` from a usable Phase 10 candidate, a locally persisted Phase 11 asset or existing Phase 5 evaluation source, and private Phase 3 profile retrieval. Automatic matching prioritizes source/provider tags and category compatibility. Search-query and concept phrases are weaker tie-breakers and cannot independently make an asset suitable. The selector uses metadata only; no visual subject detector was added. Weak matches are flagged. The Phase 12 gallery excludes already-selected assets and does not provide asset, mode, font, size, alignment or placement overrides.

The typed brief separates content, evidence-aware reference guidance, background provenance/eligibility, typography, playback, visual treatment, validation, warnings and overrides. Separate local lookups cover content/emotion, language, composition/aesthetic, typography, background/motion and sanitized writing-structure patterns. Only generalized traits with at least three unique-reference supports contribute. Unsupported requests say so. The renderer receives an adaptive target rather than a fixed size, auto color/placement, family/weight/style guidance, a conservative safe area and a small contrast margin. Render-time word-breaks do not change stored content. Measured fit and placement remain with Phase 7, while encoding and validation remain with the Phase 5/6 renderers behind Phase 8 `ReelRenderer`. Evaluation-only backgrounds cannot enter production briefs.

Nine distinct multilingual 1080x1920 review MP4s cover all three modes and passed FFprobe/full decode. Full-resolution and 360x640 frames, nine before/after pairs and sampled contrast records are in the private gallery. The final aesthetic refinement restored standard safe-area use, moderate weight, natural measured line flow and a preferred quiet rain-window scene; a 48px minimum is retained for mobile legibility. Final sampled contrast ranged from 4.546:1 to 18.174:1. Static-image validation tolerates measured low-amplitude H.264 reconstruction variation while retaining a strict mean-difference bound. The detailed implementation and limits are in [Creative direction engine](CREATIVE_DIRECTION_ENGINE.md). Phase 12 is complete following owner-authorized finalization; the revised gallery is not represented as personally reviewed. Phase 13 is not authorized.

## Failure handling

Configuration errors must be explicit. Missing required tools must be reported by `reel doctor`. Optional dependencies must
not make Phase 1 fail. Future pipelines will isolate provider failures, preserve checkpoints and avoid destructive cleanup.
