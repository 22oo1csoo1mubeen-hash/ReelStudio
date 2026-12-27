# ReelStudio Architecture

## Superseding handover (2026-12-27)

Phase 23 is conditionally complete for development and checkpointed at `d677f0a` on `origin/main`.
Phase 24 is approved for development completion and checkpointed on `origin/main`. The `feedback` package uses the
existing local `PipelineStore.path`; it persists append-versioned, exact-candidate/revision/session
events in the ignored SQLite database. Preference summaries contain coarse trait labels and counts;
they exclude source text, media, candidate IDs, and notes. Explicit supported run preferences and
all technical, originality, rights, and eligibility gates remain authoritative. Current-card inputs
and the Settings summary use the existing loopback API. See `PHASE24_FEEDBACK_PERSONALIZATION.md`.

Historical status statements below are retained as phase history and are superseded by the latest
handover and `PROGRESS.md`.

## Current phase status (2026-12-27)

Phase 14 conditional development completion is checkpointed at `f6918f2` on `origin/main`.
Phase 15's local track catalog, metadata adapter, deterministic ranking and private review gallery
are completed and owner-approved for development. The engine stores parsed Apple identity
metadata and separate editorial tags; it does not alter rendering or attach audio. Popularity,
Instagram availability and rights evidence remain unknown; see
`MUSIC_RECOMMENDATION_ENGINE.md`. Phase 16 originality and diversity is completed and owner-approved
for development; see its phase documentation. Phase 17 Automated Quality Assessment is completed
for development and owner-approved. Phase 18 is completed for development and checkpointed at
`92b2fda`. Phase 19 integration is completed for development and checkpointed at `bff4652`; see
`END_TO_END_PIPELINE.md`. Phase 20's local UI and API is owner-approved and checkpointed at
`ea4cae4` on `origin/main`. Phase 21 scheduling is owner-approved, completed and checkpointed at
`a296ecdf` on `origin/main`. Phase 22 reliability and resource optimization is implemented, validated and owner-approved; it is
checkpointed at `fac7c1d23295d9cf102b962e22d5cd035a0fb236` on `origin/main`; see
`RELIABILITY_AND_PERFORMANCE.md`. It adds local health, storage, budget and recovery previews; a
free-space safety floor; protected confirmed temp cleanup; redacted rotating logs; SQLite backup
and isolated restore; within/cross-GOP static-photo checks; and repeatable offline workload/resource
measurements. No speedup is claimed against the unmatched historical run. The one-time AC-only offline schedule test completed naturally and the temporary task was removed; recurring scheduling remains disabled. Phase 23 is checkpointed at `d677f0adf9f89910c1c7981c897d7f5d8a9339b6`. Normal UI generation now
defaults to fresh provider calls; saved candidates are available only through explicit offline
evaluation. Four independent normal website-started Gemini sessions produced 36 candidates across English, Hindi and Hinglish and eight selected evaluation packages. The latest session selected Hindi and Hinglish candidates; selected packages expose local originality evidence, named music identities and source-to-render treatment lineage. Originality fingerprints cover local lifecycle states and local content-store candidates are backfilled. The current
pilot and unresolved gates are in `PHASE23_VALIDATION.md`. Its native regression passed 490 tests,
frontend and Python quality checks passed, and the latest selected MP4s passed FFprobe and full
decode. Phase 23 is complete for development. All 25 planned phases are complete for development;
this does not establish production readiness. Phase 24's 500-test grouped validation and remaining
limitations are documented in `PHASE24_FEEDBACK_PERSONALIZATION.md`.
`reelstudio.scheduling` reuses the Phase 19 pipeline, stores configuration and execution records in
the existing ignored SQLite database, and invokes the same pipeline from Windows Task Scheduler,
CLI and UI. A persistent cross-process lease protects manual UI and scheduled runs from overlap.
Recurring scheduling remains off. See `LOCAL_WEB_APPLICATION.md` and `AUTOMATIC_SCHEDULING.md`.

Phase 16 adds `reelstudio.originality` as a consumer of saved content records, Phase 12 briefs,
local background provenance and optional Phase 15 track metadata. It persists typed fingerprints,
lifecycle events, evaluation results and justified override audit records in additive tables in the
ignored intelligence SQLite database. Exact text/hash and identity checks are deterministic;
near-text, image-perceptual and combined-pattern signals retain confidence and reasons. No AI
provider, external vector store or production asset eligibility is changed. See
`ORIGINALITY_AND_DIVERSITY_ENGINE.md`.

## Current implementation

Phase 16 checkpoint `8f9c7f1ad22f2ddc283020f391988aba53008666` is synchronized with
`origin/main`. Phase 17 adds `reelstudio.quality`, an evidence-aware assessment layer. It consumes
supplied creative metadata, optional Phase 16 comparisons, saved renderer measurements when
linked, and actual encoded media through FFprobe/FFmpeg. Versioned assessment records are appended
to the ignored intelligence database. Creative quality, technical validity and production
eligibility remain separate; checks declare applicability, optional missing evidence remains
`not_assessed`, and critical failures take precedence over scores. The pipeline hash-binds candidate,
brief, background, composition, renderer manifest and exact output. Encoded media receives five
distributed frame samples, full decode and stream/container/FPS/aspect/duration/audio checks;
linked composition data supplies renderer-measured text bounds, safe area, text-region contrast and
transformed-background samples. Phase 16 local history and Phase 15 persisted named music
recommendation metadata are consumed where available. Human semantic/aesthetic judgments and
encoded OCR/glyph verification remain outside the deterministic engine. See
`QUALITY_ASSESSMENT_ENGINE.md`.

## Phase 18 coordinator

`reelstudio.ranking` consumes existing content, creative brief, recommendation, originality and
quality records. It does not call an external provider or duplicate a renderer. Typed candidate
snapshots bind to linked text and encoded-file hashes where those exist. The engine applies critical
integrity/script/originality gates before final selection; private evaluation can select
review-required records while clearly withholding production eligibility. Dimension scores use
check and renderer evidence and expose lower-bound score, upper bound, coverage and confidence.
Pair-aware selection applies mandatory duplicate exclusion and soft diversity without quotas.

Correction plans map recognized Phase 17 checks to component actions. Immutable child revisions
preserve unaffected material; music-only revisions retain the silent render while marking music
evidence stale. Changed content or render requires a fresh assessment linked to the exact revision.
The existing ignored SQLite database stores session snapshots, revision history, current correction
state and append-only action events. Source authorization, asset rights and track availability are
never inferred from a high creative score.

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

Nine distinct multilingual 1080x1920 review MP4s cover all three modes and passed FFprobe/full decode. Full-resolution and 360x640 frames, nine before/after pairs and sampled contrast records are in the private gallery. The final aesthetic refinement restored standard safe-area use, moderate weight, natural measured line flow and a preferred quiet rain-window scene; a 48px minimum is retained for mobile legibility. Final sampled contrast ranged from 4.546:1 to 18.174:1. Static-image validation tolerates measured low-amplitude H.264 reconstruction variation while retaining a strict mean-difference bound. The detailed implementation and limits are in [Creative direction engine](CREATIVE_DIRECTION_ENGINE.md). Phase 12 is complete following owner-authorized finalization; the revised gallery is not represented as personally reviewed. Phase 13 is conditionally completed for development. The owner-updated token passed native API requests, but the bounded niche run found no new relevant captions. Phase 14 is now authorized and in progress.

## Phase 13: Instagram-first creative signal collection

`research/meta.py` uses the official read-only Business Discovery field expansion on the connected owner Instagram professional account. It requests a bounded nested media page (caption, timestamp, permalink, media type/product type, available like/comment/view counts), does not fetch `media_url` or call media objects, and does not download or inspect video. Reel labels are authoritative only when Meta returns `media_product_type=REELS`; a permalink fallback is explicitly marked inferred. The adapter validates account/version/username/cursor and payload shape, sanitizes token-bearing exceptions, maps Graph/HTTP errors, retries only one 5xx, and never loops on HTTP 429. The engine is sequential, paced, capped at 12 requests/run, persists each successful page, uses cursors only within a run, skips existing media IDs and records a cooldown/failure state.

The ignored local watchlist retains public candidate-discovery provenance and only qualifies professional-account access after a successful Graph response. Local reference database provenance was inspected; no external source URLs were present, so reference records did not establish creator handles. Captions are locally classified with conservative substantive-text rules; tags alone become `query_match_only`. These are text heuristics, not visual understanding. Metric values are point-in-time; missing values are absent and `view_count` may include paid and organic views. No Meta data goes to Gemini, Tavily or RSS services.

The initial 2026-12-23 pilot (superseded by the latest report described below) used run `d80a850f-f847-477f-84ec-a17da29b31d2` attempted five creators, reached four, received 65 items, saved 44 new unique records, skipped 21 duplicates and labeled 34 of the new records possible under the local caption filter. It used the 12-request limit and recorded one invalid-user-id failure. The active local set is 74 unique items: 47 possible, 25 unrelated and two tag-only. Six accounts were verified accessible across pilot runs. Language labels are 45 Hindi, one Hinglish marker, 18 English-like (not verified), and 10 unlabeled. The private HTML report lists original links, publication/observation timestamps, metrics, watchlist provenance, errors and limitations.

Meta captions, metrics, account handles, token and derived labels are Platform Data. The application purges expired records on the next command after 30 days and provides explicit database/watchlist/default-report deletion. Custom report exports need manual removal. SQLite is not app-encrypted and no background cleanup runs while the laptop is off. Owner-confirmed app Development mode and permission grants do not establish production access. The initial live reads verify only request-time token use; the latest owner-reported lifecycle and request-path result are documented in the final Phase 13 update below. Production access, Data Protection Assessment scope, retention/deletion obligations and endpoint security need owner confirmation before unattended or broader production use. No own-account Insights were queried because published-Reel performance is not available or necessary for the current pilot.

Google Trends and YouTube Blog remain separate RSS evidence. YouTube Data API stays hard-disabled. At the Phase 13 checkpoint, Tavily had no local key or adapter. Phase 14 adds a basic-search-only adapter with conservative local budgets and source-aware memory. Four successful searches returned 19 unique result URLs, all without publication dates; no verified creator lead was found. Phase 14 is authorized and in progress, with research-quality acceptance unmet. Meta-derived trend/engagement calculations remain disabled pending provider-specific permission review. See [Instagram-First Creative Signal Collection](AUTOMATIC_INTERNET_RESEARCH.md).

## Failure handling

Configuration errors must be explicit. Missing required tools must be reported by `reel doctor`. Optional dependencies must
not make Phase 1 fail. Future pipelines will isolate provider failures, preserve checkpoints and avoid destructive cleanup.

### Phase 13 policy and deletion hardening (2026-12-23)

The optional YouTube Data API is hard-disabled at the run orchestration and provider boundaries.
Current policy guidance prohibits video content-type inference and combining API data with other
sources; the Phase 13 creative-research purpose depends on both. The local API key remains unused,
and `ResearchStore.save_evidence` rejects YouTube API provider records. Public policy pages, owner
acceptance, or expiry cleanup do not override that use restriction. `reel research delete-local-data`
clears all research tables/cache and the default private HTML report. Expired evidence is excluded
from per-run retrieval/reporting. No validated Phase 13 run has stored YouTube API data.


### Phase 13 final refinement and current gate (2026-12-23)

The Meta caption classifier now evaluates substantive caption body separately from hashtags, uses narrower topic terms, rejects explicit promotional/tutorial/exam-notice wording, and emits provider-specific explanations. Search-interest evidence is reclassified with its own vocabulary. Reports separate recent <=30-day captions from older historical inspiration, unknown dates, rejected/tag-only items, and supplementary RSS; age is based on publication timestamps. Run and consolidated counts are distinct. Token error response `token_expired_or_invalid` stops before retry. The watchlist adds provenance-backed humour and Roman-Hinglish/work-life candidates, but they remain unverified until Business Discovery succeeds. Local reference provenance had no external creator URLs; public sources did not establish actual reference creators.

Meta Platform Data retains the 30-day command-triggered expiry. SQLite now turns on `secure_delete`; after expiry deletion, WAL truncation and `VACUUM` compact the DB. This is not app-level encryption, physical media erasure, or timed cleanup while offline. No unattended run is enabled. The earlier native check failed before the updated token was configured; later exact minimal and provider requests succeeded. The latest niche run found no new relevant captions, and recent relevant evidence remained concentrated in two creators. Phase 13 was conditionally completed for development; Phase 14 is now authorized and in progress.


### Phase 13 token debugger/API discrepancy (2026-12-23)

The owner-reported valid User token and Page authorization were tested after the local token-file update. Native minimal and provider requests succeeded. The earlier Graph code 190 occurred about eight minutes before `.env.local` was written, supporting that the old token was present at the time; the old subcode was not retained. The 12-request niche run then reached four accounts and saved 24 caption-unrelated records. No relevant evidence was added by that batch.


### Phase 13 request-path result (2026-12-23)

After the owner reported a valid long-lived token, the credential loader was checked without revealing token content: one file entry, no environment override, whitespace/quote/control issue, configured Instagram/Page ID matched, and version matched v27.0. A minimal native request equivalent to Graph Explorer returned the expected Blue Bottle metadata. The existing provider's full field set also succeeded. The earlier Graph code 190 was logged at 16:36:05 UTC, while `.env.local` was written at 16:44:16 UTC. The eight-minute ordering supports the prior token being stale; the old Graph subcode/message was discarded. The updated token passed the minimal and provider requests. The provider now stores bounded redacted Graph details for future failures.

The bounded niche run reached four accounts, saved 24 new records and skipped 28 duplicates at 12 requests; all new records were classified unrelated from their caption text. The retained set is 98 unique records (45 possible, 51 unrelated, two tag-only). Relevant <=30-day evidence remains at 16 items across two creators. Technical request-path validation passes, while requested research relevance/diversity has not improved. The report reflects that distinction; Phase 13 is conditionally completed for development, with the relevance limitations documented.

### Phase 13 conditional completion and Phase 14 boundary (2026-12-23)

Phase 13 is conditionally completed for development: native token loading, a minimal Meta HTTPS request, the full provider request and one bounded niche run were validated. The latest batch returned 52 items, saved 24 new unique records and found zero new relevant captions. Evidence is still concentrated in two creators, with heuristic language/category classification and no visual analysis. The owner-reported token expiry is 2027-02-21 14:42:51 UTC; data-access expiry is 2027-03-23 16:32:12 UTC. Token renewal remains manual. The 30-day data deletion, unencrypted local DB, no timed cleanup, no guaranteed physical erasure and manual removal of custom exports remain limitations. Production access, App Review/Advanced Access, exact DPA obligations and unattended-use authorization remain gates.

Phase 14 is authorized and in progress. The four-search Tavily pilot returned 19 unique URLs but no publication timestamps or direct creator leads; its research-quality gate remains unmet. Meta Platform Data and private references are excluded from Tavily.

### Phase 14 authorized design (2026-12-23; implementation in progress)

The existing research package remains the provider/orchestration boundary. Tavily Search is a single `POST /search` basic-depth adapter with generated answer/raw content/images disabled, public query intents only, bounded response size, sanitized errors and no request retry loop. Tavily results are stored as non-Meta cultural/editorial leads with source URLs, short snippets and 30-day expiry. They are not Instagram engagement evidence. Duplicate source URLs use the existing provider/source identity path. A one-day response cache avoids repeated credits.

A SQLite credit ledger in the existing research database reserves one basic-search credit before an uncached request. The 4/day and 200/month local ceilings count uncertain failures conservatively; a confirmed Windows socket permission denial before HTTP is recorded as zero actual credits and releases only that reservation. HTTP 429 responses retain their reservation and set a bounded Retry-After cooldown; retries are not automatic. Search is sequential and paced. Account dashboard usage remains authoritative. Meta Platform Data, captions, metrics, IDs and derived labels are excluded from Tavily queries. Meta evidence is excluded from the Phase 14 trend engine until permitted downstream use is established.

Trend analysis groups only current, relevant, published-date-known, non-Meta sources. Independent source domains are counted rather than repeated query hits. Search-interest RSS, editorial web results and official YouTube Blog records remain provider-specific. The `emerging_candidate` state describes repeated web discussion within this small sample, never platform-wide Instagram trend status. Unknown publication dates do not establish freshness. Trend memory stores evidence links in SQLite with foreign-key cascade and deletes an empty derived memory row when its last source expires or is deleted.

Performance comparisons use age-matched, within-creator median/MAD cohorts only when explicit provider authorization is passed and at least five comparable baseline posts exist. The real Meta path never enables this flag; missing metrics stay missing. No temporal growth is derived from a single snapshot. Local generalized Knowledge Base profiles may inform evergreen visual recommendations; they are not sent to Tavily and are labeled historical. Current production, Meta App Review/access, DPA/Data Use Checkup applicability, encryption/offline expiry, and unattended operation remain unverified.

The bounded live pilot on 2026-12-23 completed four basic searches and retained 19 unique Tavily URLs from 13 domains. All publication timestamps were absent; no creator lead was verified and no Hinglish evidence was observed. Updated conservative filters retain eight query-only items and 11 possibilities pending source review. No Tavily trend was emitted, and non-creative RSS titles no longer become content recommendations. This does not meet the research-quality acceptance gate. Final native regression passed 304 tests in 87.64 seconds with existing Windows FFmpeg/FFprobe.

### Phase 14 quality refinement (2026-12-24)

The research adapter remains sequential and user-invoked. Eight public query intents distinguish creator-profile discovery, niche examples, cultural conversations, independent patterns and aesthetic presentation in English, Hindi and Hinglish. Instagram is an explicit domain filter for direct profile lookup; editorial intents request publication-date metadata and a supported time range. The local quality-feedback table stores only aggregate purpose/category/language counts and a classifier version. Historical v1 counts remain recorded but are excluded from v2 prioritization. The metadata classifier rejects broad query-only overlap, generic quote collections, SEO/marketing, creator-tool pages and unrelated platform-feature news. It never promotes a direct Instagram post or profile to verified creative evidence. Query language/category hints remain separate from watchlist assertions. Large sampled zero-relevance accounts are downranked rather than permanently excluded.

The 2026-12-24 run used eight Tavily basic credits; 57 unique URLs remain retained. Strict reclassification leaves zero source-reviewed relevant observations, zero verified publication dates and zero supported trend signals. One direct profile lead passed one read-only Meta Business Discovery accessibility request; this does not qualify the creator. The local Knowledge Base contributes broad optional visual-trait guidance to 15 distinct briefs across nine categories and three languages, but no brief has an exact topic/language profile match. Private Meta data and reference evidence remain excluded from Tavily. The Phase 14 gate remains unmet.


### Phase 14 reference-link identity workflow

Creator identity recovery starts from owner-selected reference provenance. The private report joins manifest source URLs and Reel shortcodes to local reference IDs. A small manual-review gallery may expose selected local previews and original links, while keeping mapping export local to the browser. Its JSON importer validates canonical Instagram URLs and groups references under a publishing username. This establishes publisher attribution only for owner-reviewed references; original authorship, consistent account-level format, current suitability and API access are separate states. Raw reference media and reports stay outside Git. Public-page reader failures are recorded as context limitations, not evidence that a Reel is missing.
### Production text language and script contract

Production text contracts keep `language`, `script`, and `presentation` separate. `ContentRequest` defaults to Latin script, generation prompts specify English, Roman Hindi, or Hinglish, and deterministic checks reject non-Latin letters before a candidate can be used. `ContentDirection` repeats the guard at the creative-brief boundary. The low-level typography engine remains multilingual for evaluation and source-faithful historical use; production Reel entry points require validated creative-direction data. Local reference retrieval matches abstract language/category patterns without requiring the source writing script to equal the requested output script.
# Phase 15 music guidance

`reelstudio.music` accepts a validated saved content candidate or `CreativeBrief`, retrieves
allowlisted Apple India Store identity fields on demand, and ranks up to three curated named tracks
against content, tone, background, pacing, and local preferences. It retains the pre-existing mood
directions only as an insufficient-match fallback. Additive tables in the ignored local intelligence
database store track identity, separate subjective tags, recommendations, preferences, feedback and
provider request pacing. Track identity, popularity, Instagram availability, and rights remain
separate evidence states. No audio or promotional preview/artwork data is stored and the renderer
remains silent. See
[`MUSIC_RECOMMENDATION_ENGINE.md`](MUSIC_RECOMMENDATION_ENGINE.md).


## Phase 19 orchestration boundary

`reelstudio.pipeline` composes existing phase engines without replacing them. It persists versioned sessions, current operation state and append-only transition history in the ignored local store; recovers completed content tasks by stable task key; reuses hash-verified, fully decoded renders; and defaults to three sequential language requests. It exposes local service methods for planning/running/resuming sessions, structured status, selected package manifests, and explicit background-mode validation. The CLI exposes `plan`, `run`, `resume`, `status`, `selected`, `gallery`, `validate-modes` and `validate-corrections`. Evaluation uses local evaluation assets; production requires accepted, production-authorized media and never upgrades evaluation provenance. Packages remain silent MP4, preview and JSON manifest. Phase 20 still owns the web UI, HTTP API, user approval/rejection controls, download endpoints and presentation workflow.
