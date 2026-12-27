# Project Progress

## Current status: All 25 development phases complete

All 25 planned development phases (0–24) are complete for development. Phase 23 is checkpointed at `d677f0adf9f89910c1c7981c897d7f5d8a9339b6` on `origin/main`; its six-case correction benchmark and one-time AC/offline scheduler check are documented, while recurring scheduling remains disabled. Phase 24 is owner-approved and checkpointed on `origin/main`. It adds exact-revision feedback, safe ratings import, reversible local preference memory, conservative generation/ranking/direction/music guidance, current-card and Settings controls, and owner handover documentation. The native regression collected 500 tests; bounded groups covered the complete suite, with the new feedback-withdrawal test included. The latest feedback/webapp/video group passed 36 tests with FFmpeg/FFprobe. Ruff, frontend lint/typecheck/build and `git diff --check` passed. No genuine Phase 24 owner ratings exist, so real-world personalization effectiveness remains unverified. Synthetic checks use isolated temporary databases. No external request, media download, paid service, or expenditure was added for Phase 24. Production asset/song rights, full regeneration coverage and a real 14-day run remain open. See `docs/PHASE24_FEEDBACK_PERSONALIZATION.md`, `docs/FINAL_READINESS_CHECKLIST.md`, `docs/OWNER_USAGE_GUIDE.md`, and the ignored private review at `references/reports/phase24-review/index.html`.

Phase 2A — Reference Collection and Technical Analysis (completed and approved)
Phase 2B — Automated Semantic Reference Analysis (completed and approved)

## Completed work

- Phase 0 — Environment and Feasibility Analysis completed and approved by the project owner.
- Phase 1 — Project Initialization completed and approved by the project owner.
- Re-verified the existing ARM64 environment, Python virtual environment, Git state and Phase 1 CLI.
- Ran isolated FFmpeg proofs for static, animated-still and moving synthetic video.
- Verified Playwright on Python ARM64 using the installed ARM64 Edge browser and Hindi/English CSS text.
- Ran isolated Pillow/NumPy runtime checks without changing project dependencies.
- Researched official provider, media-source, font, OCR, embedding, storage and scheduler documentation.
- Created `docs/FEASIBILITY.md`; updated related architecture, environment, roadmap and setup documentation.
- Verified the mandatory Human-Assistance Protocol is recorded in `.github/copilot-instructions.md`.
- Imported 71 public, authorized-for-analysis Instagram Reel downloads into the private reference library.
- Validated all 71 downloaded videos with FFprobe and registered each as a ready reference.
- Collected 50 local reference image files.
- Analyzed the complete supported reference inventory with Pillow/NumPy and sparse-frame FFmpeg processing.
- Generated local HTML and JSON reference reports.
- Recorded duplicate, failure and manual-validation evidence in the private download manifest.

## Phase 9 completion and validation record (completed, validated and user-approved 2026-12-21)

- Added a provider-independent request/response API with capability contracts, date-stamped model registry, task-based capability routing, versioned prompt templates, structured JSON validation, deterministic offline mock, Gemini adapter reuse of the Phase 2B HTTP/key infrastructure, local private usage/cooldown accounting, CLI and resumable evaluation.
- Gemini `gemini-3.5-flash-lite` is the only currently enabled live provider. Current official Google pricing lists Standard Free Tier input and output at no charge. The owner confirmed the configured key's project is the same unbilled Free tier project; exact account quotas remain unknown. Groq's current model has suitable documented capabilities, but the user's existing account previously returned HTTP 403 and current access is unverified, so it is not enabled.
- Offline synthetic evaluation: 10/10 passed. Live synthetic evaluation: 10/10 passed through actual Gemini inference and local schema validation, taking 21.078 seconds. Provider-reported usage was 1,717 input and 633 output tokens. The private local report contains actual responses and per-case timing.
- The Codex sandbox denied one live request with `network_permission_denied`; a normal PowerShell probe received HTTP 503 after bounded retries. Both failures are recorded separately in the ignored local usage database. Successful live inference and evaluation then completed. No reference media or private Knowledge Base context was sent.
- Added 11 focused intelligence tests. Full regression passed: 167 tests in 69.97 seconds. Ruff lint passed and Ruff formatting check passed for `src`/`tests`. The tests ran in normal Windows execution with the already installed WinGet FFmpeg/FFprobe tools discoverable; no software was reinstalled.
- No dependency or local model was added; no paid services or billing changes were used. Reported additional expenditure: $0. Keep the private report and SQLite usage database Git-ignored. At the Phase 9 checkpoint, Phase 10 had not yet been authorized; the current Phase 10 state is documented below.

## Phase 10 completion and validation (completed and owner-approved 2026-12-22)

- Added typed English/Hindi/Hinglish content requests, concept-first structured generation, category/tone/format controls, dynamic calibration-example selection, local persistence/resume, CLI and private review reports.
- Owner-approved examples are stored in a configurable JSON file and selected by language, theme and format. At most four examples are included in one request. All candidates are locally checked against every approved example; 36 saved candidates were checked with zero close-match rejections.
- Actual local reference inspection derives coarse writing structures from visible-text shape. Only aggregate structure labels and unique-reference support counts of at least three enter model requests. The private supporting-ID map remains local. Semantic `format` fields often denote media layout, so category-specific writing guidance is used only when direct evidence supports it; otherwise context is labeled language-level.
- Prompt v1 retains six evaluation examples plus three separately requested probes; four of the six evaluation cases used everyday props/metaphors. Prompt v2 generated nine candidates, with eight usable after one English-only Hinglish label was corrected. Prompt v3 generated six candidates, all passing language validation. Prompt v4 completed twelve candidates (four each per language); the owner approved the direction. Eleven pass final checks; one English-only response labelled Hinglish is rejected. The planned 54-candidate evaluation was not run.
- Language validation requires a Roman Hindi marker for Latin-only Hinglish and permits mixed-script Hinglish. Historical review examined nine Hinglish-labelled records and reclassified one v2 and one v4 English-only response.
- Optional manually curated writing formats, topics and unverified trend notes are supported. No automatic research, current-trend claim, ranking or background discovery is implemented.
- Gemini `gemini-3.5-flash-lite` remains the only enabled live model through the confirmed unbilled Free Tier project. Local daily caps remain 16 requests/20,000 estimated-plus-reserved tokens. Current ledger: 11 reservations (9 success, 2 failed), 7,292 reported input and 3,792 output; 9,432 estimated input + 5,024 reserved/reported output = 14,456 counted, with 5,544 tokens and five request slots remaining. A confirmed pre-inference denial was reconciled; HTTP 503 reservations remain counted. Reported additional expenditure: $0.
- Exact prompts, selected examples, actual responses (including rejected/weak cases), usage and latency are in the private ignored evaluation report/gallery. The reference ID map is in the private ignored writing-grounding audit. The 54-candidate evaluation was not completed. Phase 11 was not yet authorized at the Phase 10 completion checkpoint; it was subsequently authorized on 2026-12-23.
- Full native Windows regression passed 193 tests in 65.32 seconds with installed WinGet FFmpeg/FFprobe 9.1 and real video integration. `ruff check .` passed; `ruff format --check .` passed (113 files); `git diff --check` passed. Git privacy checks confirmed `.env.local`, both local SQLite databases, and private gallery/report/audit paths are ignored. No dependency was added. Reported additional expenditure: $0.

## Phase 11 implementation and final validation (completed; user-approved)

- Added Pixabay and Openverse provider adapters. Pixabay uses the owner's existing free key for photo/video search; Openverse is anonymous and photo-only with CC0/CC BY, photograph, large and non-mature filters. Searches are sequential, cached for 24 hours, paced by configuration and record provider rate headers, HTTP status and cooldowns. API keys and direct download URLs are not printed in reports.
- Added brief-to-query expansion with separate required subject phrases and optional aesthetic preferences. It sends short visual queries rather than on-screen text; local Creative Knowledge Base traits influence candidate scoring only and are not transmitted. Essential matching normalizes diacritics, common inflections and an explicit synonym lexicon, then requires all phrase concepts or accepted equivalents. Candidate scoring explains title/tag overlap, effective 9:16 crop and duration, and flags text-safe area and subject placement for manual review. The metadata filter is not semantic scene understanding.
- Added private SQLite candidate, cache, provider-event, rejection and use-history persistence; safe Pixabay-host-only redirects; bounded per-file/library download sizes; configured minimum crop dimensions and duration; photo integrity inspection; and FFprobe plus full FFmpeg decode checks for videos. A failed download does not remove previously saved assets.
- Twenty videos are downloaded and passed FFprobe plus full FFmpeg decode: the original 17 plus three relevance-focused additions (laughing friends, a portrait train, and a train station). Five sampled times show the green/yellow forest road is present in the source, not a preview artifact; it remains with an explicit warning. The refined gallery selects 10 videos. It excludes 10 mismatches/repetitive scenes, including the dog returned for a friends query, unrelated coffee-in-bed footage, storefront text, letterboxing, and generic nature/sunset scenes.
- Investigated Openverse's anonymous API and added a photo adapter using explicit photograph/large/CC0-or-CC-BY filters, provenance and attribution fields, provider-isolated caching, guarded HTTPS downloads, and actual decoded-dimension validation. A small pilot downloaded two distinct photos that pass the 1080x1920 effective crop gate. Several other large-dimension results resolved to 960x640 or 1024px derivatives and were rejected; three Wikimedia file requests returned HTTP 429 and were not retried. Openverse response headers then reported zero anonymous image searches remaining for the day. The requested six-to-eight high-resolution photo pilot and balanced gallery are incomplete.
- Pexels was checked without displaying credentials: no existing `PEXELS_API_KEY` is configured. Official Pexels guidance currently says new key issuance is paused. The owner's Pixabay full API request remains pending; standard Pixabay photo results cannot meet the no-upscale crop gate. Pixabay's API documentation requests real human requests, cautions against many automated queries, requires 24-hour search caching and disallows systematic mass downloads. Discovery is user-invoked and sequential; full-resolution entitlement does not confer unattended-search permission. Openverse use follows its API terms and live rate headers without scraping or quota evasion. Pexels remains unintegrated until a valid key is available.
- The owner approved the reduced private gallery of 10 videos and two high-resolution Openverse photos on 2026-12-23. It records source listings, creator/license metadata, actual dimensions, technical validation and warnings. Automated metadata filtering, sampled-frame inspection and owner visual approval are distinguished. See [Background discovery engine](BACKGROUND_DISCOVERY_ENGINE.md).
- HTTP 429 responses from search and media download retain status and rate headers, parse `Retry-After` as seconds or an HTTP date, and persist provider cooldowns. Searches and batch downloads stop on 429 rather than retrying in a loop. Reports separate candidate rejections, rate-limit events and other provider failures while preserving diagnostics.
- No AI calls, new dependencies or paid services were used. Reported additional expenditure: $0. Final native Windows regression passed 224 tests in 65.79 seconds, including FFmpeg/FFprobe integration and existing rendering/content-generation coverage. Ruff lint passed; Ruff format check reports 123 files already formatted; `git diff --check` passed. Git ignore checks confirm `.env.local`, the local SQLite database, downloaded backgrounds, private references and generated gallery/reports are excluded. Per-asset production eligibility still requires local acceptance and applicable license/third-party-rights review. Phase 11 is complete and owner-approved with the accepted reduced photo sample; Phase 12 later completed following the authorized refinement.
- Details and usage: [Background discovery engine](BACKGROUND_DISCOVERY_ENGINE.md).

## Phase 12 completion and final aesthetic refinement

- Added `reelstudio.direction` with typed briefs, saved-candidate validation, separate sanitized Knowledge Base
  retrieval groups, metadata-led asset and mode choice, adaptive typography/playback, warning/provenance records,
  explicit override support and a `CompositionSpec` adapter. CLI commands include `create`, `inspect`, `validate`,
  `render` and `gallery`.
- The private gallery at `references/reports/creative-direction/phase12-review/index.html` contains nine silent
  1080x1920 MP4s, three each in English, Hindi and Hinglish, covering heartbreak, friendship, humor, nostalgia,
  motivation, Shayari, romance and POV. All nine assets are distinct and selected without per-sample background,
  mode, typography or layout overrides. All outputs passed FFprobe and full decode. Each has a 1080x1920 encoded
  midpoint, a 360x640 mobile preview and previous-versus-refined comparisons. The owner authorized completion after this
  final refinement; the revised gallery is not described as personally reviewed by the owner.
- Source/provider tags and category compatibility lead asset selection. Search-query text is a weak tie-breaker only;
  query-only dog/friend wording was rejected. Low or uncertain metadata matches are flagged. Automated filtering does
  not detect scene meaning, faces, subjects or negative space.
- Local retrieval covers content/emotion, language, aesthetic/composition, typography, background/motion and
  sanitized visible-text writing structure. Only generalized labels with at least three unique-reference supports
  are recorded. The brief contains no reference IDs, original wording, evidence or media. This evidence describes
  patterns and does not establish effectiveness or audience preference.
- Final aesthetic comparison identified over-restrictive safe zones, heavier text, unnecessary line breaks on ordinary
  copy and a less preferred rainy-city sequence. The refined engine restores standard safe-area use, moderate weight,
  renderer-measured phrase flow and autonomous selection of the earlier quiet rain-window footage. A 48px requested
  minimum protects mobile legibility; a low-weight aesthetic cue may rank already subject-matched backgrounds but
  cannot satisfy essential-subject matching. Static photos, animated photos and moving footage remain supported.
- Phase 7/8 renderers choose auto alignment and foreground color, measure font fit and position, apply a small
  contrast margin, and can use a localized feathered scrim when necessary. Candidate words remain unchanged; natural
  word-boundary line breaks exist only in the rendering request. Safe-area and a lower-right UI exclusion are checked.
  All nine final 10th-percentile sampled contrast values exceed the 4.5:1 target (range 4.546:1 to 18.174:1).
- The static-photo motion check was calibrated after direct inspection of decoded output: low-amplitude H.264
  reconstruction drift on an unchanged photo exceeded the old changed-pixel fraction, while mean frame difference
  stayed below 1.0 and the frames looked unchanged. Validation now retains a mean-difference limit of 1.5 and a
  changed-pixel limit of 12%; a synthetic test confirms visible change still fails.
- Final native Windows regression: **242 passed in 65.54 seconds**, with installed FFmpeg/FFprobe on `PATH`. Ruff
  lint passed; `ruff format --check .` reports **128 files already formatted**; `git diff --check` passed. Git-ignore
  rules were verified for `.env.local`, all three SQLite databases, downloaded backgrounds and the generated Phase 12
  gallery. The only tracked paths under `references/` are the public `README.md` and three `.gitkeep` placeholders;
  no reference media, report, database, credential or downloaded asset is tracked.
- No AI calls, provider searches, asset downloads, dependencies or paid services were used. Additional expenditure is
  $0. Phase 12 is complete following the authorized refinement. Phase 13 is authorized and in progress;
  do not begin Phase 14.

## Phase 13 Instagram-first implementation and live pilot (2026-12-23; conditionally completed for development)

- Replaced the insufficient RSS-only primary strategy with the authorized read-only Meta Business Discovery adapter. Preserved Google Trends RSS and YouTube Blog RSS as separate, optional evidence and retained the hard-disabled YouTube Data API protections.
- Added `research/meta.py`, a local provenance-bearing creator watchlist, CLI seed/list/run/report/delete actions, Meta-specific request budget, pacing, cursor pagination, 30-day qualification expiry, immediate persistence, duplicate skipping, status/error classification, one capped 5xx retry and 429 cooldown. Existing successful media IDs are skipped while pages advance. Tokens are neither printed nor written into research records.
- Inspecting only local reference provenance metadata found no external URLs; private references did not provide creator handles. Public article/listing sources were recorded as watchlist provenance and candidates were qualified by actual Business Discovery responses.
- Tightened local relevance: captions must contain substantive text; hashtag/mention-only matches are marked `query_match_only`. Restored actual Hindi script terms and added regressions that distinguish Hindi captions and English-like text from Roman-Hindi marker labels. Labels remain heuristics, not semantic or visual review.
- Latest live run `d80a850f-f847-477f-84ec-a17da29b31d2`: 5 candidates attempted, 4 accessible; 65 media received over 12 requests; 44 new unique records persisted; 21 duplicates skipped; 34 new records labeled possible; 10 new records unrelated; one candidate returned an invalid-user-id error. Run status is partial because the request cap was reached and one candidate failed.
- Consolidated active local set: 74 unique Meta records (47 possible, 25 unrelated, 2 short/tag-only). Six accounts were verified accessible across the pilots, one candidate rejected, and two remain unverified. Caption language heuristics: 45 Hindi (Devanagari), one Hinglish (Roman-Hindi markers), 18 English-like but unverified, and 10 unlabeled. Overlapping caption category labels: 38 shayari, 15 love, four humor, three heartbreak, one friendship, one motivation. This is not proof of audience response, visual composition or trend strength. The current run collected more than the requested approximate 15-25 matches; the configured request ceiling stopped it.
- The owner confirmed Development mode and the stated permissions. Successful reads prove endpoint functionality at request time, not token type/expiry or production access. Same-app app ID/secret are unavailable locally, so token debugging/exchange was not attempted. Meta Platform Data includes derived data; exact app-level DPA scope and production obligations remain unverified. The private report states these limits. Local SQLite is not application-encrypted; expiry/purge executes at the next CLI command after 30 days. Custom report exports require manual removal.
- No media URL/object, downloaded file, visual/audio model, AI inference or private reference text/media was sent. No Tavily request or key was used. No spending or paid service occurred ($0 reported). Tavily docs currently list 1,000 free monthly credits without a card, but Tavily is not configured/integrated. RSS remains supplementary; the earlier sample had two possible YouTube Blog editorial records and no Google Trends niche match. The YouTube Data API stays disabled.
- Final validation after implementation: the full native Windows regression passed **270 tests in 66.00 seconds** with the installed FFprobe/FFmpeg directory added to the process PATH. Ruff lint passed; `ruff format --check .` reported 141 files already formatted; `git diff --check` passed with Git line-ending notices only. Ignore checks confirmed `.env.local`, the research SQLite database, local watchlist and private HTML review are excluded. `git ls-files references data assets` showed only `references/README.md` and three `.gitkeep` placeholders; no media, reports, database or credentials are tracked. No additional expenditure; $0 reported. The consolidated report was regenerated after live validation. The owner subsequently conditionally approved Phase 13 development completion; Phase 14 authorization and later findings are recorded in the current checkpoint below.

### Phase 13 focused final refinement ? initial snapshot (2026-12-23; superseded by later validation below)

- Added two publicly sourced, category-diverse candidates: `dharnaaaaa` (reported relatable comedy) and `shivannitiwari_` (reported recent Roman-Hinglish work-life Reels). Their provenance is retained locally; Business Discovery did not verify them because the configured token is currently rejected. Disabled previously rejected or zero-item candidates in the local watchlist without deleting historical evidence.
- Tightened caption relevance: generic `student`/`relatable` matches no longer establish relevance; instructional, explicit promotional and exam-notice captions are rejected. Meta reasons now describe caption evidence, hashtag-only matches remain excluded from relevant totals, duplicate skip totals include IDs already seen across pages, and retained Google Trends labels are refreshed under its search-interest-only rules.
- Added explicit language/script heuristic labels for Devanagari, Roman-Hindi markers, English-like Latin, and mixed scripts; none are presented as verified creator language. Current refreshed 74-record active store: 45 possible, 27 unrelated and two tag-only. Caption language labels: 10 Devanagari-Hindi, one Roman-Hindi-marker Hinglish, seven English-like Latin (unverified), 27 mixed-script/unverified and 29 with no substantive language label. Categories remain overlapping and heuristic: 35 shayari, 15 love, four humor, three heartbreak and one friendship. No broad language balance is claimed.
- Freshness uses actual publication timestamps. Current <=7/14/30-day totals are 9/17/31 Meta records and 3/7/16 possible/relevant records. Relevant recent content remains concentrated in `deeepshiikhaa` and `evermoreavalon`; the new candidates have no API-verified observations. Older material is identified as historical, unknown timestamps remain separate, and unrelated/tag-only records are collapsed into a rejection section. Latest-run counts and consolidated unique-store counts are shown separately.
- One sandbox validation attempt failed before a provider response (`network_unavailable`). One bounded native-network attempt, run `0f3e2b31-9077-4e77-bead-1c405875d626`, reached Meta and returned `token_expired_or_invalid` after one request; it received/saved zero media and made no retry. No further live requests were made. The previous successful run remains `d80a850f-f847-477f-84ec-a17da29b31d2`.
- Expiry purge is still user-invoked and runs on research/report commands. SQLite now enables `secure_delete`; when expiry removes records, the WAL is truncated and the database compacted. Explicit full deletion also compacts. This reduces residual page retention but is not encryption, secure physical erasure, a background deadline, or verified device protection. The DB remains application-unencrypted and custom report exports require manual deletion.
- Official Meta guidance reviewed: Development-mode unapproved permissions/features are limited to app-role users; App Review/Advanced Access is required for broader access where applicable. Meta defines Platform Data to include derived data and tokens, and its data-handling assessment says deletion should be as soon as reasonably possible (generally not over 120 days), while exact obligations depend on access/permissions. The current 30-day local expiry is a project safeguard, not a compliance determination. No unattended operation is enabled. Sources are linked in `docs/AUTOMATIC_INTERNET_RESEARCH.md`.
- Focused tests: 32 research tests passed. Final native Windows regression passed **275 tests in 106.66 seconds** with the existing installed FFmpeg/FFprobe; `ruff check .` passed; `ruff format --check .` reported 141 files already formatted; `git diff --check` passed with Git line-ending notices only. Ignore checks confirmed `.env.local`, SQLite, local watchlist and private HTML report remain excluded. Tracked reference/data/assets paths contain only public documentation, licensed font assets and `.gitkeep` placeholders; no private reference media, research database, report or credentials are tracked. No AI call or media download occurred during the refinement; no additional expenditure, $0 reported.
- The implementation/report are not sufficient to claim the requested new creator diversity or current fresh-media coverage because the account token is invalid. Manual owner reauthorization is required before another live check; after that single bounded check, Phase 13 can return for approval. Phase 14 was unauthorized at this historical checkpoint; current status is recorded below.

## Phase 2 completion record

- Inventory: 121 reference files representing 120 unique references: 49 unique images and 71 videos. One image file is an
  exact duplicate of another.
- Technical analysis coverage: 120/120 unique references (100%).
- Semantic analysis coverage: 120/120 unique references (100%), performed with Gemini `gemini-3.5-flash-lite` after the
  representative five-reference pilot passed quality review.
- Semantic results: 1,418 observations across all seven dimensions and 184 evidence-backed creative relationships.
- Automated verification: 74 tests passed; Ruff lint and formatting passed; final Git security checks confirmed private
  data, reports, databases and credentials are excluded from Git.
- Reported financial expenditure: $0. The user confirmed billing remained disabled; no paid provider or local model was
  used.
- The project owner reviewed and approved Phase 2A and Phase 2B on 2026-12-14. Preserve the local semantic database and
  source/provenance records as inputs for Phase 3.

## Phase 8 completion record

- The unified `ReelRenderer` request interface and `reel render reel` CLI reuse the existing composition, typography,
  static-photo, animated-photo and moving-video renderers. Browser measurements are batched; local font bytes and cmap
  coverage are cached; the unified cover defaults to the midpoint.
- Aesthetic defaults use minimum bounded scrim opacity with 32 px feathering, softer selective shadows, 0.88 minimal
  font scaling, script-aware line height and a soft automatic font/background pairing preference. Explicit settings
  remain intact; styles and positions are not forced.
- P01 avoids the hard-edged subtitle panel. A02 drops shadow on its bright calm background. P03/A03 use 79 px text on
  1080x1920 (about 26 px at 360x640). Placement counts: six top-center, three bottom-left, two bottom-center, two
  top-right, one top-left and one center.
- V07 retains its explicit top-center placement and passed FFprobe/full decode. Sampled contrast is 4.503:1 against the
  4.5:1 target with a 0.414-opacity feathered treatment; the phone-size output has no visible rectangular panel.
- Same-input benchmark: total 196.88s versus 227.47s baseline; median 10.34s versus 14.15s; mean 13.13s versus 15.16s.
  Final static/animated/video medians: 7.77s/11.21s/12.56s. V05 and V02 were slower than baseline; stage timings and
  limitations are recorded in the Phase 8 report.
- All 15 primary outputs and supplemental V07 passed FFprobe and full decode. Forty-five encoded frames were inspected
  at start/mid/end at 360x640. Before/after playback covers P01, A02, P03, A03 and V07 in the private ignored gallery.
- Full regression: 154 passed. Ruff lint/format and `git diff --check` passed. No dependencies, downloads, AI requests,
  paid services or additional expenditure. Peak subprocess memory and peak temporary disk remain unsampled.
- Phase 8 and Stage 2 are completed, validated and owner-approved. The owner approved the revised gallery on 2026-12-21.
  Phase 9 was completed and user-approved at this checkpoint; Phase 10 was authorized afterward and its current status is above.

## Historical Phase 2 test results (before Phase 2B)

- `python -m pytest`: 45 tests passed on Python 3.12.9 ARM64.
- `ruff check .`: passed; `ruff format --check .`: passed (48 files already formatted).
- `reel doctor`: READY; optional Playwright and OpenCV dependencies correctly reported as missing from the
  project environment.
- `reel status`: Phase 0 and Phase 1 approved; Phase 2 completed and approved.
- Real-reference validation: 71 downloaded videos and 50 local images were inventoried and analyzed; 45 automated tests passed.
- 43 `.gitignore` pattern checks passed for secrets, environments, media, downloads, databases, logs, caches, generated videos and placeholder exceptions.
- `git diff --check`: passed.

## Future external service validations

- Phase 9: verify the actual Gemini model/account free quota, region and current terms before content-generation
  integration; Phase 2B used Gemini only for reference semantic analysis.
- Phase 9: verify any Groq model's actual recurring free allocation and current terms; published model prices exist, and a guaranteed free allocation was not established.
- Phase 11: obtain user-approved media-provider credentials only if needed; recheck current API quotas, caching,
  attribution, license and download restrictions.
- Phases 13–15: confirm allowed, current trend and music metadata sources; no general Instagram trending-audio API was established.
- Any account registration, credentials or provider-policy judgment requires the user's explicit participation under the Human-Assistance Protocol.

## Phase 2 blockers

- No remaining Phase 2A or Phase 2B implementation, analysis, verification, cost or approval blocker remains.
- The three original URL entries that were not downloadable were accounted for in the private manifest; the photo post and
  two inaccessible Reels require no further automated retries.
- Phase 0 did not use external providers. Phase 2B used the user-confirmed Gemini Free Tier project under explicit
  authorization; provider quota values were not visible, and no quota-exhaustion response occurred.

## Phase 3 readiness gate (before Phase 2B)

At the start of Phase 2B, the Phase 2 implementation had technical and visual analysis but no meaningful semantic
observations. The then-current inventory held 120 unique references across 121 media-file locations (71 videos and 50
image files, including one exact duplicate). Technical and visual records were complete for all 120 unique references;
video motion status was complete for 71 and not applicable for 49 unique still-image records. All 120 semantic statuses
were `pending`; there were no manual annotations. Pillow/NumPy and sparse-frame measurements do not establish subjects,
emotion, narrative, typography meaning, or creative relationships.

Phase 3 had not started at that checkpoint because technical measurements alone were insufficient. Phase 2B has since
provided and validated meaningful, locally retained semantic observations with provenance, confidence, and relationships.
The project owner approved Phase 2A and 2B, then explicitly authorized Phase 3. Keep the reference media and semantic
database private.

## Phase 3 implementation status

Implementation adds a version 6 SQLite aggregate schema, deterministic hash-matched snapshot builds with atomic
replacement, extensible normalized terms, frequent cross-dimension profiles, structured relationship aggregation,
local retrieval, validation and private reporting. The original Phase 2 rows are preserved. No external provider or
model is used.

### Phase 3 validation results (2026-12-14)

- Upgraded the local SQLite database to schema v6; the Phase 2 semantic source rows were preserved.
- Actual local audit: 120/120 unique references have present sources and hash-matched complete semantic records;
  technical and visual status are complete for 120/120. The inventory remains 121 present files (50 image files and 71
  videos), representing 49 unique images and 71 unique videos.
- Revalidated all 1,418 semantic observations across seven dimensions: 1,257 high, 127 medium, 24 low, 10 unknown;
  zero missing evidence, exact within-reference duplicates, schema errors, or fields with multiple values.
- All 184 source relationship records were retained in the aggregate relationship patterns; 78 distinct structured
  source/target attribute pair types were observed. Relationships remain descriptive associations.
- Aggregate snapshot: 535 normalized terms and 16 recurring profiles. Support counts are unique-reference counts;
  model confidence is not calibrated. Manual annotations remain zero in the real corpus and are supported by synthetic
  tests.
- Ten actual local retrieval examples: seven returned supported profile candidates and three returned explicit
  insufficient-evidence results. No provider or network access was used.
- Host-specific measurements on Python 3.12.9 ARM64: forced aggregate build 0.1626 s; peak traced Python memory
  6,448,494 bytes; ten queries 0.0182 s total (0.00182 s mean); HTML report generation 0.0026 s; SQLite file size
  2,818,048 bytes. These are measurements from this run, not performance guarantees.
- Regression suite: 81 passed. `ruff check .`, `ruff format --check .`, and `git diff --check` passed. The complete suite
  used the existing installed FFmpeg 9.1 tools; no project dependency was added.
- Phase 3 aggregation and report generation ran locally without provider/API calls. No additional financial expenditure
  was reported for Phase 3.
- Private local outputs: `references/reports/creative-knowledge.html` and
  `references/reports/phase3-validation-report.json`. The database and both reports are Git-ignored.
- The project owner reviewed and approved Phase 3 on 2026-12-14 and Phase 4 on 2026-12-16. This Phase 3 checkpoint
  recorded Stage 2 at 20% and Phase 5 as active; the current overall status is recorded at the top of this document.

### Phase 3 Git checkpoint

The owner-approved Phase 3 checkpoint was committed and pushed to `origin/main` on 2026-12-14.
- Commit: `ed02cef9aab1ac49e6ef87d686f27fc4208700b1` (`feat: implement creative knowledge base and retrieval engine`).
- Phase 4 was finalized and checkpointed after owner approval; see the Phase 4 checkpoint record below.

## Phase 4 implementation record (completed and approved 2026-12-16)

- Added typed Python/JSON specs with multi-block positioning, safe areas, nine anchors, rich-text spans, bounded fitting,
  style controls, strict colors, grapheme-boundary checks and Devanagari letter-spacing protection.
- Added a local font catalog with five bundled OFL families, retained notices, source revisions and SHA-256 checks. Font
  coverage recognizes Latin, Devanagari and mixed-script requirements, including the configured fallback font.
- Added Playwright rendering through installed local Edge. The browser shapes text, measures and fits real layout, then
  writes validated transparent RGBA PNG overlays.
- Added `reel typography` fonts, presets, knowledge, render, validate, gallery and benchmark commands. Knowledge guidance
  is read-only and retains collection-specific evidence limitations.
- Generated 18 original synthetic examples/backgrounds under ignored `references/reports/typography-gallery/`. All 18
  rendered with supported font coverage, no measured overflow and no safe-area violations. The contact sheet and
  full-size Hindi previews were visually inspected; reviewed conjuncts and matras rendered legibly. Local review page:
  `references/reports/typography-gallery/index.html`.
- Browser regression covers English, Hindi, mixed Hindi/Latin and rich text, safe-area rejection, font coverage and
  grapheme boundaries. Full project suite with existing local FFmpeg 9.1/FFprobe tools: 99 passed. A first run without
  these tools had 4 failures and 7 skips; rerunning with tools in
  only the test process environment passed. No system PATH was changed.
- Final local Edge benchmark, 18 warm repeats: cold render 0.6172 s; warm mean 0.5091 s (min 0.4914 s, max 0.5408 s);
  Python traced peak 21,820,087 bytes; one PNG 123,963 bytes. Python tracing excludes browser-process memory.
- Gallery and benchmark use synthetic content only. No reference media or provider was used; no additional cost reported.
- At this historical implementation checkpoint, the first gallery awaited visual review; the owner later reviewed the
  consolidated 24-composition gallery and approved Phase 4 on 2026-12-16.

### Phase 4 final visual refinement (2026-12-16; approved)

- The original oversized, center-heavy output came from the fitting behavior and example specifications, not an inability
  to represent smaller type or varied placement. Browser fitting previously grew short text toward the available maximum.
  The renderer now supports `fixed`, default `shrink`, and opt-in `grow` modes; fixed sizes are preserved and shrink mode
  never grows text. Named and custom anchors are available with independently positioned blocks.
- The Phase 3 aggregate provides descriptive support counts: centered alignment in 79 references, left alignment in 8,
  serif category in 57 and sans serif in 21. The local records do not include collection-wide numeric font sizes, block
  dimensions, line counts, text density or negative-space measurements. A qualitative inspection of 12 cached video
  frames found varied small caption-like text over imagery; this spot-check is not a frequency estimate.
- Generated a separate 18-example gallery with 18/18 valid browser renders, 1080×1920 full previews, 360×640 mobile
  previews, and three 3240×4140 contact sheets containing six labeled examples each. The set covers actual font sizes
  from 34 to 128 px, 1–4 lines, small and large type, English/Hindi/Hinglish/mixed scripts, three alignments, named and
  custom positions, selective emphasis, italics and multiple independently styled blocks. All fixed-size examples
  rendered at their requested pixel size.
- The gallery uses eight clean crops from private cached reference frames for internal evaluation and ten synthetic
  backgrounds. A crop containing source typography was replaced with a synthetic background. Generated outputs and
  source media remain ignored by Git. No external provider, download or additional-cost service was used.
- Final full regression suite: 113 passed (the preceding 99-test suite plus 14 refinement tests). `ruff check .`,
  `ruff format --check .` (65 files) and `git diff --check` passed. Git ignore checks confirmed `.env.local`, the local
  database, private reports and reference media are not tracked.
- Mobile review confirms the 34–36 px samples are intentionally subtle at 360×640 and may be too small for some viewing
  contexts. Previewing at mobile dimensions is provided, but readability remains dependent on device, contrast,
  background and viewing distance. The generated gallery and contact sheets are ready for the owner's final visual
  review. The user approved the consolidated final gallery below.

### Phase 4 consolidated final gallery (2026-12-16; approved)

- Added `reel typography final-gallery` and created 24 curated compositions under the ignored
  `references/reports/typography-gallery/final-review/` directory. The collection intentionally combines quieter,
  medium-scale and expressive type, with centered and deliberate asymmetric layouts; it does not change engine behavior
  or impose a default style distribution.
- The gallery contains 10 photo-backed previews from six visually checked private frame crops and 14 synthetic scenes.
  Two crops that exposed source typography were replaced. All 24 generated compositions passed browser layout, safe-area
  and overflow validation. Every explicit size was retained.
- Actual rendered text spans 44–104 px in this gallery, with one- and two-line layouts; English, Hindi, Hinglish and
  mixed-script text; serif, sans, italic, handwritten, selective-emphasis and multi-block examples. The output includes
  1080×1920 previews, 360×640 mobile previews and four labeled contact sheets (six samples each). Representative small
  English and medium Hindi samples were checked at mobile size; device-specific contrast and readability remain
  contextual.
- Full regression suite: 113 passed with the existing installed FFmpeg 9.1 tools in the test process PATH. Ruff lint and
  formatting passed (65 files); `git diff --check` passed. The full-tree Ruff traversal excluded only two access-denied
  temporary pytest directories; both are Git-ignored. Private media, credentials, database and generated reports remain
  excluded from Git. No AI calls, downloads, new dependencies, paid services or commits were made.
- The owner approved Phase 4 on 2026-12-16. It was committed and pushed before Phase 5 work began.

## Phase 2B status

### Engineering verification

- Full existing and Phase 2B suite: `74 passed` on Python 3.12.9 ARM64. FFmpeg 9.1 and FFprobe 9.1 were available by
  prepending the already-installed WinGet FFmpeg `bin` directory to the test process PATH. No system PATH was changed.
- The default Windows temp root caused a permission error in an earlier run. Pointing `TEMP`/`TMP` and `--basetemp` to a
  fresh directory under the project workspace resolved test setup and cleanup.
- `ruff check .`: passed. `ruff format --check .`: passed (53 files formatted). `git diff --check`: passed.
- `.env.local` exists and is Git-ignored. Both provider key variables are configured; credential values were not printed.
- The user confirmed the configured Gemini key was created in the same AI Studio project that shows `Free tier` and
  `Set up billing`; billing has not been enabled. Account RPM/TPM/RPD values remain unknown.

Phase 2B implementation includes versioned semantic observations and relationships, Gemini/Groq/Ollama adapters, SQLite
schema v5 persistence, source/prompt/model cache checks, request budgeting, bounded retries, resume behavior, human
correction preservation and private HTML reports. The default CLI provider is Gemini; Groq remains an opt-in fallback.
Cloud analysis still requires `--allow-external-media` for each invocation. Ollama remains optional; no model was
downloaded.

The user authorized reference/frame transmission and confirmed the Gemini key/project association. All 120 unique
references (49 images, 71 videos) now have complete `gemini-3.5-flash-lite` semantic records. The five-reference pilot
(three images, two videos) was visually spot-checked against its sources before the full collection ran.

Connectivity investigation reproduced the initial `network_unavailable` error in Codex's network-restricted sandbox:
DNS succeeded, but TCP connect failed with `PermissionError`/Windows `WinError 10013`. The old failed rows retained only
the generic category, not their exception objects. The same DNS/TCP/TLS1.3/HTTPS probe succeeded in the unrestricted
PowerShell context (Google discovery endpoint HTTP 200); no proxy was configured.
Actual Gemini calls outside the sandbox intermittently returned HTTP 503, and bounded retries eventually completed all
references. No 429 or provider quota exhaustion was observed. Video pilot payloads were approximately 27–56 KB, so frame
payload optimization was not warranted. The 300-second timeout remains; no timeout caused these failures.

Validation found 120/120 complete semantic rows, 120/120 complete reference status rows, matching source hashes and
schema/prompt versions, zero schema-validation errors, 1,418 observations across all seven semantic dimensions and 184
evidence-backed relationships. Successful analyses report 511,973 input tokens and 163,167 output tokens total.
The local request-reservation counter is 261 for 2026-12-14 UTC; it includes retries and sandbox-denied attempts and is
not an account quota. Successful responses contained no rate-limit/quota headers. No quota numbers were fabricated;
billing remains off and no local model was downloaded.

Private outputs: `references/reports/semantic-pilot.html` embeds private previews and observations; the ignored
`references/reports/phase2b-run-report.html` provides a concise root-cause and completion summary. No private report or
reference data is tracked by Git.

Provider errors now distinguish HTTP status, DNS, TLS, socket permission, connection reset/refused, timeouts, empty or
blocked responses, malformed provider JSON, and invalid semantic JSON/schema. Safe numeric diagnostics and allowlisted
rate-limit headers are persisted without provider bodies or credentials. Retryable network and 5xx errors receive up to
three attempts with 2/4-second exponential waits; reference requests are sequential with five-second pacing. The final
verification run: `74 passed`; Ruff lint, format and `git diff --check` passed.

Current handover: root `AGENTS.md` establishes persistent Codex instructions and `.github/copilot-instructions.md` points
to it. Phase 4 has a separate approved checkpoint. Phase 5 received owner approval on 2026-12-17 and is checkpointed;
Phase 6 is now authorized and under implementation, pending licensed-footage review and final approval.

## Phase 5 implementation record (owner approved 2026-12-17)

- Added `src/reelstudio/rendering` modules for validated render specifications, safe image handling, crop and protected
  region logic, optional photo grading/effects, explicit static or photo-only motion modes, sequential FFmpeg encoding,
  covers, technical validation, read-only Phase 3 evidence summaries and gallery generation. No dependency or AI call was
  added.
- The `reel static` CLI provides inspect, knowledge, render, validate, gallery and benchmark commands. The render JSON
  uses 1080x1920, five seconds and 30 fps by default. The internal evaluation gallery uses four-second, 24 fps clips.
- Initially generated 12 silent 1080x1920 H.264 MP4s for integration review; six are static and six use zoom-in, zoom-out,
  horizontal pan, vertical pan or combined zoom-pan. Same-photo/same-overlay pairs show static and motion. The set uses
  six distinct private text-free reference crops paired with varied approved Phase 4 overlays. All 12 passed FFprobe
  stream checks, full decode, frame-count and static/motion validation. A cover, JSON render spec and render metadata exist
  for each sample in that preliminary run. Those unapproved generated files were removed during the cleanup below.
- The contact sheet was visually reviewed. The text remains composited as a stationary layer; backgrounds contain no
  source text. Several available reference crops are visibly soft and only six distinct clean photo crops are available.
  The photos are for local internal evaluation only and are not production-licensed assets. Do not infer production
  aesthetic readiness from this constrained asset set.
- Final gallery encode run: 54.417 seconds for 12 clips; mean encoder time 3.191 seconds; combined video size
  2,127,146 bytes; mean 177,262 bytes. Final gallery directory: 4,317,181 bytes. The configured raw RGB frame is
  6,220,800 bytes (~5.93 MiB). Separate 75-ms PowerShell working-set sampling of the renderer and its FFmpeg child
  measured 389.9 MiB static and 390.1 MiB animated; this approximate sampling may miss shorter peaks. FFmpeg 9.1
  `libx264`, `veryfast`, CRF 19; no audio.
- Synthetic renderer tests: 12 passed at the initial implementation checkpoint, including actual FFmpeg static and
  animated MP4 renders, full decode, EXIF, alpha compositing, aspect ratios, crop constraints, optional effects, static
  behavior, overlay stationarity and output refusal. The full regression suite then passed 125 tests.
- All generated videos, covers, specs, metadata, reports and private source crops are ignored by Git. No paid service,
  new dependency, media download or provider request was used; reported additional expenditure is $0.

### Final creative background refinement (2026-12-17; owner approved)

- After the owner found the technical quality gallery too wallpaper-like and repetitive, created the private
  `references/reports/static-renderer-gallery/creative-review/` gallery with 15 distinct Pexels-listed-free photographs.
  The sources show friendship, companionship, home life, study, transit, flight, solitude and ordinary city scenes;
  each is used once in the primary gallery. Pexels photographer, listing page, listed and downloaded dimensions,
  license URL, byte size and SHA-256 are recorded locally.
- A representative local inspection of the Phase 2 reference frames and Phase 3 snapshot found recurring transit/window
  viewpoints, partial or distant people, available light and ordinary environments. Aggregate evidence is skewed toward
  melancholy/romance, quote content and serif styling. It is descriptive, sparse in spatial evidence, uncalibrated and
  not evidence of effectiveness. The 15-photo selection broadens the test rather than treating the profile as a rule.
- Focused public context is recorded in the ignored gallery's `research-notes.md`: a Meta-commissioned India survey
  reports Reels formats such as POV and memes, creator interviews describe candid/POV/behind-the-scenes approaches, and
  a public friendship-Reels index shows vlog/skit/one-shot examples. These sources do not support calling the selected
  backgrounds a current trend.
- Rendered 15 original-placeholder overlays and playable MP4s at 1080x1920, five seconds, 24 fps, x264 CRF 19. Nine
  clips are static and six use a subtle 1.04x zoom. All 15 videos passed FFprobe/full decode validation, all typography
  layers passed shaping/overflow/safe-area checks, and all crops met a 1.0 source-pixels-per-output-pixel minimum. Source
  SHA-256 hashes are unique; pairwise 64x64 grayscale thumbnail distance minimum is 0.13337 (threshold 0.06), followed
  by manual inspection of both source and rendered contact sheets. No renderer implementation changes were needed.
- The review includes background-only crops and a separate technical comparison page. Source assets and reports remain
  Git-ignored. Additional financial expenditure: $0; no AI requests, new dependencies or model downloads.
- The project owner reviewed and explicitly approved the final creative gallery on 2026-12-17. It supersedes the earlier
  integration gallery as the Phase 5 visual acceptance deliverable. Phase 5 is complete; Phase 6 began after explicit owner authorization.
- On the owner's request, removed the unapproved preliminary `final-review/`, `quality-refinement/` and memory-benchmark
  outputs, including generated videos, crops, covers and evaluation photos. Kept the approved `creative-review/` gallery
  and original Phase 2 reference collection. No accepted Phase 2 media or approved Phase 5 gallery files were deleted.
- Final verification before checkpoint: full regression suite 128 passed; `ruff check .` passed; `ruff format --check .`
  passed (75 files already formatted); `git diff --check` passed. `git check-ignore` confirmed `.env.local`, creative
  review HTML, Pexels provenance and rendered media remain excluded. No private evaluation asset is staged.
- Phase 5 added no dependencies, made no AI requests and used no paid service; additional financial expenditure is $0.
  Pexels source pages and license details stay in the ignored local provenance manifest. Do not publish the evaluation
  photos as a ReelStudio stock library.

## Phase 6 implementation record (historical authorization log; final approval recorded below)

- Phase 5 checkpoint verified: `04fe963` (`feat: implement static and animated photograph reel renderer`) is on `main`
  and synchronized with `origin/main`. No Phase 5 visual refinement or code changes were made.
- Added video-specific typed/JSON render specifications, FFprobe inspection and source-quality assessment, fixed 9:16
  crop/focal/protected-region handling, accurate trim/speed controls, reject/shorten policies, full-source hard-cut
  repeat loops with endpoint-difference diagnostics, optional FFmpeg grading/effects, Phase 4 stationary RGBA overlays,
  source-audio removal, silent x264 encoding, covers, full-decode validation, CLI inspection/render/benchmark, and local
  synthetic performance measurement. No dependency, provider call, downloaded asset or billing was added; reported cost $0.
- Full regression after implementation: 140 passed. Coverage includes Phase 5 regression and synthetic real FFmpeg tests
  for MP4/MOV/MKV/WebM, portrait/landscape processing, audio preceding video, rotation and sample-aspect metadata,
  non-BT.709 rejection, crop constraints, speed, grading/effects, stationary typography, short-source
  rejection/shortening, looping, covers and full decode.
  `ruff check .`, `ruff format --check .` (80 files) and `git diff --check` passed without whitespace errors.
- Private synthetic benchmark: `references/reports/moving-renderer/benchmark/benchmark.json` (ignored). It timed 8-second
  normal landscape/portrait renders at 2.97/3.24 s, portrait 1.25x at 3.40 s, graded portrait at 10.79 s and a 12-second
  repeat at 5.24 s. Output sizes were 3.18/7.48/7.63/7.47/11.15 MB. Edge overlay render: 1.11 s. Python tracemalloc
  peak: 184,350 bytes; FFmpeg process memory and Edge browser memory are excluded. These `testsrc2` patterns are timing
  fixtures only, not visual or motion-quality evidence. The synthetic loop endpoint thumbnail difference was 2.293/255.
- `git check-ignore` confirmed the private benchmark MP4/JSON, future evaluation-video path, `.env.local` and local SQLite
  database remain excluded. The working tree contains only Phase 6 source/docs/tests and `.gitignore` changes; nothing is
  committed or staged for a checkpoint.
- The owner later provided 13 Pexels evaluation MP4s. All 13 files had distinct hashes and were inspected for stream
  dimensions, rotation, frame rate, duration, color metadata, audio and estimated vertical crop retention. Eleven SDR
  clips retained at least 1080x1920 source pixels and were rendered as 11 distinct five-second Reels. One 1920x1080
  landscape clip retained only 608x1080 pixels after a 9:16 crop and one BT.2020 HLG clip was refused by the existing
  HDR guard. Source footage and all private output remain Git-ignored.
- Actual rendered MP4s are 1080x1920, 30 fps, 150 frames, five seconds and silent. All passed FFprobe metadata validation
  and full decoding. Thirty-three decoded frames at the start, middle and end were inspected in contact sheets. The
  gallery also has source-only previews and separate native-speed/0.8x comparisons. Real-source clips use no loops.
- Regression after enabling the existing installed WinGet FFmpeg 9.1 and FFprobe 9.1 through `REELSTUDIO_FFMPEG_BIN`:
  140 passed in 32.94 seconds, including real FFmpeg/FFprobe integration tests. `ruff check .`, `ruff format --check .`
  (80 files) and `git diff --check` passed. No software was reinstalled; no AI requests or new dependencies were used.
- The private playable gallery and consolidated validation report are under
  `references/reports/moving-renderer/creative-review/`. The original 15-source visual target is short by four suitable
  sources (13 downloaded, two excluded). Creator attribution remains unverified for six gallery sources because
  Pexels listing pages returned HTTP 403 from this execution context; each numeric listing URL is retained. Phase 6 is
  pending owner review/approval; do not commit or begin Phase 7 before that approval.

## Current phase boundary

Phases 4 - Premium Typography Engine, 5 - Static Background Renderer and 6 - Moving Background Renderer are completed
and approved. Phase 6 has a 15-source local visual-validation gallery; creator attribution remains unverified for eight
sources. Phase 7 - Intelligent Visual Composition is completed, validated and approved.
Phase 8 is completed and owner-approved. Phase 9 is completed, validated and user-approved. Phase 10 was authorized afterward; its current status is recorded at the top and in the Phase 10 record.

### Phase 6 supplied-footage validation update (2026-12-18)

- The owner supplied five additional Pexels MP4s. The combined 18 files were inspected; all 18 SHA-256 hashes are unique.
- Four additions were suitable and rendered as Reels 12–15. The landscape clip `13727955` was excluded because its
  608×1080 center crop would require approximately 1.78× enlargement. Together with the two earlier technical
  exclusions, the gallery now contains 15 distinct playable Reels and the 15-source review target is met.
- All 15 outputs were revalidated as silent 1080×1920, 30 fps, five-second MP4s with 150 frames; FFprobe metadata
  inspection and full decode passed. Forty-five decoded start/middle/end frames were visually inspected.
- The complete suite passed again: 140 tests in 36.49 seconds. The owner subsequently approved Phase 6 on 2026-12-18.
  Pexels listing access returned HTTP 403 here, leaving creator attribution unverified for eight gallery sources;
  per-ID listing links, source hashes, stream metadata and the Pexels license URL are retained in the ignored report.
  No commit/push or Phase 7 work had been performed at the time this validation update was recorded.

## Phase 7 completion record (completed, validated and owner-approved 2026-12-18)

- Implemented validated photo/video composition specs, transformed-frame heuristic analysis, bounded layout scoring,
  safe/protected-area checks, measured adaptive typography, contrast treatments, read-only Phase 3 knowledge guidance,
  `reel compose plan` and `reel compose render`, and integration with existing Phase 5/6 renderers.
- Analysis downsizes transformed frames to 270px wide and samples five video times. It estimates luminance, gradients,
  local detail, negative space, visual interest, contrast and temporal variation. It does not detect faces, objects,
  subjects or scene meaning. Caller-supplied protected regions are required when a subject must be avoided; video
  text placement remains fixed during playback.
- Generated 15 unique-source primary Reels (four static photographs, four subtly animated photographs and seven
  videos) and four matched comparison videos. All 19 passed FFprobe metadata checks and full decode. The owner
  manually reviewed the gallery and approved the rendered compositions. Gallery media and reports remain Git-ignored.
- V07 uses a manually specified 58px top-center line and protected region above the puppy's face. Its contrast estimate
  is below the 4.5:1 target; the rendered dark readability treatment was accepted in visual review. This does not
  implement subject detection or guarantee target contrast for every composition.
- Regression: 149 passed in 72.13s, including real FFmpeg/FFprobe integration. `ruff check .`,
  `ruff format --check .` (86 files) and `git diff --check` passed. No new dependency, AI request, paid service or
  additional financial expenditure was reported. The 15-output sequential render pass took 202.558s; private gallery
  artifacts total 88,753,512 bytes. Detailed timings and caveats remain in the ignored local report.
- The live local Creative Knowledge Base was queried: 120 source records, 1,418 observations, 184 relationships,
  535 terms and 16 profiles. Low-support associations contribute only a capped soft prior.
- Implementation and documentation are checkpointed in the Phase 7 feature commit. Phase 8 was subsequently completed
  and owner-approved. Phase 9 was completed and user-approved at this checkpoint. Phase 10 was authorized afterward; see the current record above.


### Phase 9 prompt-refinement and approval record (2026-12-21)

- Captured the exact original runtime prompts, system templates, schema, temperature, token cap, model, responses and synthetic image in the ignored private comparison folder. The original uses temperature 0.7, per-case max output 300 tokens and a JSON object with response/language/rationale fields.
- Compared original-style and task-specific prompts on the same 12 synthetic tasks: English, Hindi, Hinglish, romance, heartbreak, friendship, nostalgia, motivation, relatable humor, creative reasoning, practical background-search query and visual understanding. Representative creative cases received two independent alternatives. Both Gemini `gemini-3.5-flash-lite` batches passed structured-output validation: baseline 4.828 s (1,857 input/1,550 output tokens) and improved 5.438 s (2,152 input/1,495 output tokens). Scores for the 34 paired completions and 10 original historical responses are subjective task-specific assistant review, not owner review or a statistically validated benchmark.
- A one-batch opt-in comparison using same-provider `gemini-3.8-flash` timed out after two bounded attempts in 181.469 s; no output or token counts were returned. Gemini 3.5 remains the configured model.
- The owner specifically authorized transmitting a sanitized dimension-only KB summary (16 profiles and 81 profile-reference links; broad diversity dimensions only). No exact trait values, source text, reference IDs, evidence or media were transmitted. The attached image was the original local synthetic illustration.
- Private artifacts: `references/reports/ai-intelligence/phase9-prompt-refinement/comparison.md`, `comparison.json`, `original-evaluation-snapshot.json` and `original-synthetic-test-image.png`; ignored by Git. Final regression passed 167 tests in 67.47s; Ruff lint and formatting checks passed (101 files formatted); `git diff --check` passed. No paid service or additional financial expenditure was used.


### Phase 13 owner-reported token update and verification (2026-12-23)

- The owner reports a valid long-lived Meta User token, existing required permissions and ReelStudio Facebook Page authorization. Provided Unix expiry `1803220971` converts to 2027-02-21 14:42:51 UTC; data-access expiry `1805819532` converts to 2027-03-23 16:32:12 UTC. These are owner-reported debugger values.
- Bounded native run `dea49584-5378-485d-9741-f4eb68454b62` attempted one account/request, received zero items and saved zero. Meta returned Graph error code 190 (`token_expired_or_invalid`) despite the reported debugger state. The request log did not retain the provider's detailed subcode/message. No further requests occurred, and credentials were not printed.
- The run verifies that the current configured request path is still blocked; it does not verify API usability or add to the evidence set. Existing 74-record evidence and previous counts are unchanged. Candidate access, improved recency and broader language/category diversity remain unproven. The private report now records both the debugger-reported lifecycle and the contradictory API response.
- Next step is to compare the Graph API Explorer's selected existing ReelStudio app and User with the account/Page configured in `.env.local`, and check that the exact token tested in the debugger is the one locally configured. If they match, inspect Meta's detailed error/subcode through its debugger/Explorer and resolve before retrying. No token or screenshot containing credentials should be shared. The already-authorized bounded validation may run once after correction.
- No additional expenditure, AI inference, media download or new provider was used. These are historical interim findings; the later successful token/request-path and niche-run validation is recorded below.


### Phase 13 request-path diagnosis and final niche validation (2026-12-23; latest status)

- Credential path checks were metadata-only: `load_local_api_key` read the single `.env.local` token entry; no process-environment override existed; no leading/trailing/internal whitespace, wrapper quotes or control characters were found. The loaded credential equaled the file value (not printed). Configured Instagram/Page ID matched the owner-confirmed `17841456963672091`; API version matched `v27.0`.
- A minimal native Python HTTPS GET using the exact Graph Explorer query `business_discovery.username(bluebottle){username,followers_count,media_count}` succeeded: username `bluebottle`, followers_count 520336, media_count 2615. The existing provider using the full configured nested media-field set also succeeded for Blue Bottle. These requests did not print the token URL or headers.
- The earlier Graph code-190 failure occurred at 16:36:05 UTC, while `.env.local` was last written at 16:44:16 UTC, about eight minutes later. That supports the stale prior token being present at the failed request; the updated token then passed both minimal and full-provider requests. Its old subcode/message had not been retained. Current evidence rules out persistent `.env.local` parsing, configured account/version mismatch, and provider-wide authentication/request-construction failure. The code-190 authentication details are now captured in bounded redacted form for future errors; a regression test verifies token and URL redaction.
- One niche run `579c16ab-5c59-46aa-8150-d628d37eaf3d` reached four accounts, received 52 media records, saved 24 new unique records, skipped 28 duplicates, and consumed the 12-request ceiling. Three accounts had new saved records: `dharnaaaaa` (8), `shivannitiwari_` (8), and `alankar.mishra.1276` (8); all 24 were labeled unrelated by the substantive-caption filter, with zero new possible/relevant captions. `deeepshiikhaa` was accessible with no new records; the fifth account was not reached. Account descriptions were not used as evidence. The run is partial due the request cap.
- Consolidated local store is now 98 unique Meta records: 45 possible, 51 unrelated and two tag-only. Publication-age totals are 11/21/48 within 7/14/30 days; possible/relevant totals remain 3/7/16, still concentrated in two creators. No new relevant record demonstrated increased creator/category/language diversity. No media was downloaded, no AI processing occurred, and no additional expenditure was incurred.
- The private report now includes exact request-path findings, token lifecycle dates, prior error caveat, latest-run counts, original Reel links and available metrics. The debugger-reported token expiry is 2027-02-21 14:42:51 UTC and data-access expiry is 2027-03-23 16:32:12 UTC; these dates/type/permissions are owner-provided. The earlier Graph code-190 subcode/message is unavailable because the previous handler discarded it. Phase 13 is conditionally completed for development by owner approval; the niche research-quality limitation remains documented. Phase 14 remains unauthorized.

Final verification after sanitized error capture: **275 tests passed in 106.66s** on native Windows with installed FFmpeg/FFprobe.

## Phase 13 conditional development completion (2026-12-23)

The owner conditionally approved Phase 13 for development completion. This records successful API integration and technical validation while retaining the explicit research-quality and production gates; it does not assert broad or balanced research coverage.

- The owner-reported long-lived Meta User token, permissions and ReelStudio Page authorization were confirmed in the Meta debugger. The configured token passed a minimal native HTTPS/Python request using the same Blue Bottle Business Discovery fields as Graph API Explorer and passed ReelStudio's full-field provider request. Earlier Graph code 190 occurred about eight minutes before the `.env.local` update; chronology supports a stale prior token, but its discarded subcode/message cannot be recovered. No credential was emitted. Owner-reported expiry: 2027-02-21 14:42:51 UTC; data-access expiry: 2027-03-23 16:32:12 UTC. No automatic refresh is implemented.
- Latest bounded niche run `579c16ab-5c59-46aa-8150-d628d37eaf3d`: 12 requests, four accounts reached, 52 items received, 24 new unique records saved, 28 duplicates skipped, zero new relevant captions. Current local Meta store: 98 unique records (45 possible, 51 unrelated, two tag-only). Sixteen possible/relevant items within 30 days remain concentrated in two creators. Caption topic/language labels are heuristic, not verified semantic or audience-response measures.
- Full native Windows regression: **275 passed in 106.66 seconds**, with installed FFmpeg/FFprobe available. Ruff lint passed; formatting check reported 141 files already formatted; `git diff --check` passed. Privacy checks confirmed credentials, local database, watchlist and private report are Git-ignored. No media or AI inference was used; additional expenditure: **$0**.
- Known limits: creator diversity, multilingual coverage, relevance and platform representativeness are insufficient; no visual/on-screen content is retrieved; Meta metrics do not establish effectiveness. Database encryption is absent; expiry is command-triggered, not scheduled; compaction reduces residual logical pages but cannot guarantee physical erasure. Token renewal is manual. Development mode, App Review/Advanced Access, exact DPA/Data Use Checkup duties, and authorization for unattended or wider production operation remain unresolved.
- Phase 14 is now authorized and in progress. It must assess creator-watchlist diversity, multilingual coverage and research relevance through Tavily and watchlist refinement under current terms, free-tier/cost limits, provenance and privacy restrictions. Send only permitted public query intents to supplementary search; never send Meta Platform Data, captions, metrics, IDs, derived creator labels or private references.

## Phase 14 implementation checkpoint (2026-12-23; in progress)

Phase 14 is authorized. Offline implementation now includes a Tavily basic-search-only adapter; public, multilingual query intents; persistent conservative credit reservations and cache; source-aware freshness/relevance classification; non-Meta trend signal analysis; evidence-linked SQLite trend memory with cascade invalidation; safe within-creator engagement comparison utilities that refuse Meta use by default; balanced watchlist candidate prioritization; evergreen recommendation fallback from local generalized Creative Knowledge Base profiles; CLI entry points; and a private Phase 14 report. These are development capabilities and not live evidence or a claim of sufficient research quality.

Official Tavily help/docs reviewed 2026-12-23 show 1,000 monthly free Researcher credits without a card, basic search 1 credit and advanced search 2. The official billing guidance says charges occur only if pay-as-you-go is enabled. Local caps are 4 credits/day, 200/month, 4 queries/run and 5 results/query, with a one-day cache and 30-day evidence retention. The owner configured the local key; it remains ignored and was not printed. Four successful basic searches consumed four local credits. One initial request was blocked by Windows `WinError 10013` before HTTP; its reservation was reconciled to zero only after the socket denial was independently confirmed. Provider-uncertain failures still remain counted. No paid billing was enabled; additional expenditure is $0 reported. Meta-derived analytics remain disabled pending provider-specific use review.

The bounded Tavily pilot returned 20 rows and 19 unique URLs across 13 source domains. Current local relevance filtering leaves eight query-only records and 11 heuristic possibilities, not manually validated evidence. All 19 lack publication timestamps; no direct creator profile lead was verified, and results are labelled as English (13), Hindi-script (5) or unknown (1), with no observed Hinglish result. Categories include text-overlay/creator-format, humour, friendship, nostalgia, motivation and POV cues, but the titles/snippets remain mostly broad web articles and do not demonstrate improved fresh creator coverage. No Tavily trend signal was emitted. The four-credit cap is now exhausted for the current UTC day. No more live calls should be made until reset and only if a redesigned targeted query set is justified.

Alternative-provider check: Brave offers recurring credits but requires a credit card and prohibits retaining API results without a custom plan; Google Custom Search is closed to new users and has a 2027-01-01 transition deadline for existing users; Bing Search APIs retired in 2025. Existing RSS remains supplementary and was not sufficiently relevant. Tavily is the best current fit for the no-card/no-paid constraint, but this pilot did not meet the quality bar.

Final technical validation after the last trend-filter change: native Windows regression **304 passed in 87.64 seconds** with installed FFmpeg/FFprobe. `ruff check src tests` and `ruff format --check src tests` passed (118 files); `git diff --check` passed with line-ending notices. Git ignore checks confirmed `.env.local`, the local research database, watchlist and private report remain ignored. The working tree contains uncommitted Phase 14 implementation/documentation, as required before owner review; no Phase 14 commit or push was made.

Trend memory, expiration cascades, cache invalidation, source-domain corroboration, undated/stale evidence handling, watchlist diversity ordering, HTTP 429 cooldown handling and the Meta analytics fail-closed gate are implemented. Recommendation generation now rejects non-creative feed titles; the local report honestly contains only a few evergreen briefs, below the requested 12-15. The Phase 14 acceptance gate is unmet because fresh evidence, creator diversity, Hinglish and recommendation breadth have not been demonstrated. The private report is `references/reports/internet-research/phase14-review/index.html`. Phase 15 has not begun.

## Phase 14 final quality refinement (2026-12-24; in progress, owner review pending)

The root causes were the original six-query planner mixing purposes and mostly English search framing; candidate language/category hints being stored as creator tags; zero-relevance accounts not being downranked; and a broad title/snippet keyword matcher treating search-result overlap as possible relevance. The original evergreen fallback emitted only a few broad briefs because it depended on eligible web signals and a small Knowledge Base profile set.

The refined planner has eight distinct public query intents across direct Instagram profiles, independent patterns, cultural conversations, niche examples and aesthetic presentation, with English, Devanagari Hindi and Hinglish variants. Direct creator lookup uses an Instagram domain filter; editorial pattern queries include Tavily time-range and publication-date options. Aggregate query-quality feedback is classifier-versioned so results from the earlier weak matcher do not prioritize v2 queries. Creator candidates keep query hints separate from verified language/category tags. Repeated large zero-relevance samples are downranked but not permanently excluded. Authentication, permission, 429 and 503 errors are distinct; uncertain provider failures retain reservations and 429 sets a cooldown.

Run `614da6b8-1095-4bef-b995-06c56151c1ae` completed six uncached basic searches, returning 30 rows, saving 28 unique URLs and identifying one direct public profile lead. Run `85c6c5cc-fcf8-45b0-be0d-9de0677805b6` processed eight planned intents, using cache for six and two additional uncached requests; it returned 40 rows, saved 10 new URLs and skipped 30 duplicates. The monthly store is 57 unique Tavily URLs. A single bounded official Meta Business Discovery request confirmed API accessibility for the profile lead; this does not verify creative suitability. No Meta Platform Data, captions, metrics, IDs or private reference information went to Tavily.

Across 57 unique retained Tavily URLs, publisher dates remain unverified/unknown, independent publisher pages could not be opened by this execution context, source-reviewed relevant observations are zero, and no supported trend is emitted. The initial broad matcher marked 23/30 rows possible; after stricter reclassification, none is considered independently verified evidence. Search-language labels remain title/snippet heuristics. One direct profile lead is API-accessible but not creative-qualified. Creator diversity and recent research relevance therefore remain insufficient.

The private gallery contains 15 distinct original briefs across nine categories (English 4, Hindi 6, Hinglish 5). Each has a human situation, writing structure/tone, narrative direction, background/typography guidance, reading experience and rationale. Sixteen aggregate local KB profiles provide visual-trait cues for all 15; zero briefs has an exact topic/language profile match. The KB is sparse and weighted toward English quote/poetry and serif traits. The recommendations are editorial directions, not current-trend claims or evidence of audience effectiveness.

Current Tavily local caps are 10/day, 300/month and 10 queries/run against the presently documented 1,000 free monthly credits. Eight successful basic searches were used today; the ledger is 12 credits this month with one previous failed reservation retained. No paid billing was enabled; additional expenditure is $0 reported. Final native regression passed **311 tests in 71.06 seconds** with existing FFmpeg/FFprobe; Ruff lint and formatting passed (118 files), `git diff --check` passed with line-ending notices, and Git privacy checks found no tracked ignored files. The Phase 14 acceptance gate remains unmet, Phase 14 is not marked complete, and Phase 15 is not authorized.


### Phase 14 reference-grounded creator audit (2026-12-24)

- Audited the 71 local reference videos and 49 unique reference images using the saved download manifest, source URLs, local Phase 2 analyses, FFprobe metadata, 355 stored video frames (five per video), English Windows OCR and visual contact sheets. OCR found text in 54 sampled video frames and no reliable `@handle`; sparse samples and English-only OCR cannot rule out small, non-English or unsampled watermarks. No ambiguous marks were turned into usernames.
- One image carries a clearly visible `@archiewrites_` credit. It is recorded as a high-confidence reading of the visible attribution, not proof of an Instagram account, original creator, or ownership; it may credit an artist or reposter. A one-request read-only Meta check returned Graph error 110/subcode 2207013 (`Invalid user id`). API accessibility, current activity and creative suitability remain unconfirmed. No reference-grounded creator currently qualifies; one supporting image is insufficient to establish consistent Reel-format suitability.
- A private asset-by-asset gallery is generated at `references/reports/internet-research/phase14-review/reference-creator-discovery.html` and linked from the Phase 14 report. It exposes local previews and source links but omits raw OCR and quote text. The web-search-led comparison yielded no source-reviewed qualified creator; reference-led inspection found one attributable visible mark but still zero qualified creators. This improves provenance specificity, not research quality.
- Knowledge retrieval now normalizes supported language/category variants and computes topic, language and joint support from intersected unique reference IDs, without inventing co-occurrence. Live local examples: Hindi/poetry has 10 topic references, seven language references and four shared references; English/humor and Hinglish/heartbreak have no supported topic term and zero joint matches. Empty evidence remains empty.
- Phase 14 quality acceptance remains unmet. No Phase 15 work, commit or push is authorized by this update. No additional provider credits, AI inference, media downloads or expenditure were used for this audit; one bounded Meta request was made.


### Phase 14 original Reel link resolution (2026-12-24)

- Confirmed all 71 successful video manifest rows have unique canonical original Instagram URLs and matching Reel shortcodes; each can be mapped to a local reference ID. The original URL, not a filename-derived URL, is the identity source.
- Selected three explicit English, three Hindi and three Hinglish references from existing local semantic language labels. The official public page reader could not retrieve any of the nine. This is an execution-context access limitation only; it does not establish that the accounts or posts are unavailable on Instagram. No unofficial scraping or repeated broad search was used.
- Added a private nine-item mapping gallery with local frame/video previews, original links, reference IDs, language/category tags, unknown status and a username field. Its browser-side JSON export includes only completed mappings. Added `reel research watchlist import-reference-mappings <file>` with canonical URL, username, shortcode and schema validation. Imported records confirm the publishing account only for owner-reviewed references; original authorship, current activity, current creative fit and API access remain separate.
- The existing 71-link audit still yields no publicly recovered username from direct page reading. The one previously visible image credit (`@archiewrites_`) remains unverified after a bounded Meta error 110/subcode 2207013. No creator has yet been newly qualified from this link-resolution work. Creator/research quality remains a gate, while technical implementation is ready for the one-time owner mapping.
- Manual owner action is now limited to the nine representative links in `references/reports/internet-research/phase14-review/reference-link-mapping.html`; blank or inaccessible links may be left unresolved. Phase 14 is not complete, and Phase 15 remains unauthorized pending review and the owner?s completion decision.


Final validation for this Phase 14 link-resolution update: **316 native Windows tests passed in 68.06 seconds** with the existing FFmpeg/FFprobe installation. Ruff lint passed; Ruff formatting passed for 146 files; `git diff --check` passed with standard CRLF conversion notices. Ignore checks confirmed `.env.local`, both SQLite databases, the consolidated report and both galleries remain excluded from Git. No media, AI inference, Tavily credit, billing or additional expenditure was used; direct-link access was attempted through the public reader only. The report and nine-link mapping gallery were regenerated and opened locally. Owner mapping and the final conditional-completion decision remain pending.
### Phase 14 owner watchlist and language contract — final technical validation (2026-12-24)

The owner supplied nine candidates with owner-curated provenance: three intended English, three Hindi, and three Hinglish; exact username `rohank.05__` is preserved. The one-pass Meta check used 9/12 local requests. Eight accounts were accessible and each returned one metadata item; `_yktv.neetu` returned sanitized Graph error 110/subcode 2207013 (`Invalid user id`). All eight items were rejected as unrelated, with zero relevant or possible matches. Six publication timestamps were within 30 days. Caption evidence did not establish intended language/category coverage. Creator labels remain preferences, not evidence or production qualification.

Production metadata now separates language, script and presentation. New English, Hindi/Roman Hindi and Hinglish text must use Latin script; Devanagari and Urdu letters are rejected. Prompt v5, requests, candidates, research evidence, recommendations and creative-direction briefs carry these distinctions. Roman Hindi calibration variants remain separate from original examples. Historical reference media, source captions and prior evaluation records were not rewritten. The 15 evergreen briefs passed deterministic script/language consistency checks; none is a trend claim.

Native regression passed **318 tests in 73.23 seconds**, including FFmpeg/FFprobe integration. Ruff lint and formatting passed (118 files); `git diff --check` passed with standard Windows line-ending notices. The private report was regenerated and opened. `.env.local`, local databases, the watchlist and generated reports are Git-ignored. This refinement used nine Meta requests and no Tavily credits, AI inference, downloads, paid services or billing; additional expenditure was $0. Development functionality is technically validated, but demonstrated multilingual research quality remains insufficient. Phase 14 was conditionally completed and checkpointed before Phase 15 implementation began.
# Phase 15 — Music Recommendation Engine (2026-12-24)

Phase 14 is conditionally complete for development and checkpointed at `f6918f2` on `origin/main`.
The last native Phase 14 suite passed 318 tests; no further Phase 14 provider call or expenditure
was needed for the checkpoint.

Phase 15 is implemented and pending creative approval. The offline local engine accepts saved
usable content candidates and typed creative briefs, validates Latin-script production text,
uses category, tone, reading time, language, background atmosphere/mode/motion and optional local
owner preferences, then ranks three varied mood/search directions. It stores recommendation,
preference and feedback data in additive tables in the existing ignored intelligence SQLite file.
Unknown categories and absent providers use an offline reflective fallback.

No song names/artists are asserted because permitted, suitable source evidence is not configured.
Current popularity, Instagram availability, regional eligibility and usage rights remain unknown;
manual checking in Instagram is required. The local KB inspection found zero music/audio profiles
among 16 generalized profiles. The private gallery uses 15 saved usable candidates across English,
Hindi and Hinglish; five Hindi candidates retain historical Devanagari text, and no saved usable
Roman Hindi candidate was found. It covers varied categories and static/moving background
compatibility exercises. No preview asset is linked to the saved candidates, so none is embedded. No audio,
provider request, download, new dependency or expenditure was used.

The private gallery path is
`references/reports/music-recommendation/phase15-review/index.html`. Phase 15 has not been
owner-approved or committed/pushed at that earlier Phase 15 checkpoint. That status was superseded when Phase 16 was authorized and completed (see the current status above).

The completed gallery contains 15 usable saved candidates: English 7, Hindi 5 and Hinglish 3;
the source scripts are Latin 10 and Devanagari 5. No saved usable Roman Hindi candidate was found,
so the five Hindi examples retain their exact historical Devanagari text and are labelled as such.
This does not change the Latin-script requirement for new production content or creative briefs.
The 15 cases cover 11 categories and alternate static-photo/moving-footage compatibility inputs.
These input descriptions are not attached or selected media assets.

Final Phase 15 native Windows verification passed 336 tests in 91.63 seconds using the existing
FFmpeg/FFprobe installation. Ruff lint passed; Ruff formatting reports 153 files already formatted.
`git diff --check` and Git privacy checks passed. The test count is 18 above the Phase 14 baseline
of 318. No new provider call, audio, dependency, paid service or additional expenditure was used.

### Phase 15 identifiable-song refinement (2026-12-24; supersedes the earlier mood-only status)

The local Apple India Store metadata cache contains 247 distinct track identity records gathered
from ten artist searches, with 49 separately editorially tagged for Reel suitability. Title,
performer, Apple record ID, store link, retrieval time, country and album are preserved; optional
version labels are extracted only from the Apple-returned title. Preview/audio/artwork fields are
discarded. Editorial mood, energy, tempo, vocal and category labels are subjective and are not
provider facts. Track language stays unknown where the provider does not supply it.

The offline ranker now evaluates primary and secondary category/tone, mood tags, background atmosphere/motion,
reading pace, energy, language preference, owner favorites, metadata freshness and editorial
confidence. It penalizes recently recommended and owner-selected tracks, and prefers varied
artists and moods. Search directions remain only the explicit fallback. No current popularity
signal or Instagram availability/rights evidence was found; no song is called trending. Store
identity does not establish licensing.

The new 15-case private gallery has five English, five original Roman Hindi evaluation examples,
and five Hinglish cases. Each is associated with an actual locally available Phase 12
evaluation-only background (seven muted video previews, eight photos), with subject, resolution,
provider, creator, source and license reference. It contains 15/15 named-track primaries and 45
named alternatives; generic fallback cases: zero. All backgrounds remain evaluation-only and not
production eligible. No audio, previews, lyrics or artwork are embedded.

This refinement made eleven successful read-only Apple metadata requests: one smoke test and ten
artist searches. Ten sandbox-denied pre-HTTP attempts did not reach Apple. No Tavily/Gemini/Meta
request, billing, paid service or additional expenditure was used. The final native Windows suite
passed 342 tests in 67.33 seconds with installed FFmpeg/FFprobe; Ruff lint passed; 154 files passed
format check; `git diff --check` passed; and credentials, databases, reports, briefs and media
were verified ignored. See `docs/MUSIC_RECOMMENDATION_ENGINE.md` for source/ranking/CLI details.
The owner approved Phase 15 for development completion and authorized its commit/push. Final
regression after the four-second persisted catalog pacing change passed 342 tests in 67.33 seconds
with FFmpeg/FFprobe. Ruff lint, 154-file format check, `git diff --check` and Git privacy checks
passed. Reported additional expenditure is $0. Known limits: no verified Instagram trends,
account/region availability or usage-rights evidence; editorial fit is subjective; humor and
everyday relatability need more refinement; evaluation backgrounds remain non-production assets.
Minor music-ranking work is scheduled for Phase 18 and comprehensive validation for Phase 23.
At the time of this Phase 15 checkpoint, Phase 16 was newly authorized and in progress; its completion and approval are recorded below.

## Phase 15 checkpoint and Phase 16 implementation (2026-12-24)

Phase 15 commit `3089b0741516b1c1a01b50a735dac81c71c6bd44` was pushed to `origin/main`; branch
SHA matched after push. The checkpoint includes named Apple Store metadata recommendations, local
preference and history support, the 15-case English/Roman-Hindi/Hinglish gallery and documentation.
It made no additional paid expenditure. Instagram popularity/trends, account/region availability
and usage rights remain unverified; editorial tags are subjective; evaluation media remains
non-production.

Phase 16 is completed and owner-approved for development on 2026-12-24. New `reelstudio.originality` code defines
typed five-part fingerprints and deterministic layered text/concept/asset/typography/music
signals. Exact normalized candidate text or exact private-reference visible-text hash matches are
hard rejects. Near text, explicit/local mapped concepts, image dHash, track/artist, writing-format
and repeated combinations produce explained warnings/review states. Video frame comparison uses
only supplied hashes; this phase does not decode moving footage to create them. Missing values stay
unknown. Local memory records separate generated, evaluated, rejected, selected, exported and
published states. Default recent-production history includes only latest selected/exported/
published candidates. Owner overrides are audited and cannot clear rights/production gates.

The private gallery now contains 12 synthetic labeled comparisons and eight saved Phase 12 briefs
with eight local muted evaluation-background previews. The assets retain their evaluation-only
status. The 12 expected synthetic decisions agree with the rules; this small authored fixture set
is not an empirical false-positive/false-negative estimate. Eight real briefs have no adjudicated
similarity labels. The focused Phase 16 suite passes 29 tests. Full native regression passed 371
tests in 68.86 seconds with FFmpeg/FFprobe; Ruff lint and formatting passed (162 files). One-candidate
synthetic comparisons took 0.0114/0.1168/0.4643 seconds at 50/500/2,000 history sizes. No Phase 17
work, provider request, paid service, new dependency or additional expenditure was used. Phase 17
is now authorized and in progress; Phase 16 has been checkpointed separately.

## Phase 17 implementation handover (historical; superseded by owner approval below)

Phase 16 checkpoint `8f9c7f1ad22f2ddc283020f391988aba53008666` is pushed to `origin/main`; local
and remote were synchronized with a clean working tree immediately after the push. Phase 17 is
authorized and in progress. Its changes must remain uncommitted pending owner review. Phase 18 is
not authorized.

The `reelstudio.quality` package provides typed, serializable and versioned checks; deterministic
pre-render assessment; post-render FFprobe/FFmpeg probing, full decode and three-frame sampling;
append-only SQLite assessment and feedback storage; and `quality status`, `brief`, `candidate`,
`video`, `latest`, `feedback` and `gallery` commands. Creative quality, technical validity and
production eligibility remain separate. Missing evidence is `not_assessed`. Optional Phase 16
comparisons can be supplied. No inference, network request, dependency or expenditure was added.

The private gallery is `references/reports/quality-assessment/phase17-review/index.html`. It has
nine actual Phase 12 encoded previews with stored brief/composition evidence and eleven synthetic
cases. Historical Phase 12 results are labeled separately; this execution did not newly validate
those encodes. This Codex process could not locate FFmpeg/FFprobe in WinGet Packages, PATH or the
checked standard installation directories despite the local MP4 files being present. As a result,
new post-render checks and the full native multimedia regression remain blocked in this process.
There is no evidence that an MP4 itself is defective. Do not interpret unavailable tools as a
media-quality failure.

The final focused quality suite passed 7 tests in 0.10 seconds. Project Ruff lint passed and 169
Python files passed Ruff formatting checks. A full suite attempt in this process produced 349
passed, 4 failed and 25 skipped in 34.15 seconds. All four failures were reference image analysis
or report tests failing because FFprobe could not be found; 25 FFmpeg/FFprobe integration checks
were skipped for the same tool-discovery limitation. This is not a clean full regression. Rerun
it natively using the previously established process-scoped tool path; do not reinstall FFmpeg:

```powershell
Set-Location C:\ReelStudio
$ffprobe = Get-ChildItem -LiteralPath (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Packages') -Filter ffprobe.exe -File -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $ffprobe) { throw 'Could not find the installed FFprobe executable under WinGet Packages.' }
$env:REELSTUDIO_FFMPEG_BIN = $ffprobe.DirectoryName
$env:PATH = "$($ffprobe.DirectoryName);$env:PATH"
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider --basetemp .pytest-phase17-native
.\.venv\Scripts\python.exe -m reelstudio quality gallery
git diff --check
git check-ignore -v .env.local data/intelligence.sqlite3 references/reports/quality-assessment/phase17-review/index.html
git status --short
```

Assessment fixtures are rule demonstrations and prior rendered outputs, not independent human
ground truth; false-positive and false-negative rates are unavailable. Heuristics cannot robustly
score emotional quality, fluency, humor, semantic background fit, natural motion or beauty. Three
frame samples do not establish continuous readability or pacing. Rights and asset-use approval
remain separate gates. Reported additional expenditure: $0.

The final focused assessment suite passed 7 tests in 0.10 seconds; project Ruff lint passed and
169 Python files passed formatting checks. An in-process loop assessed 200 pre-render inputs in
0.0117 seconds total (about 0.058 ms each), excluding CLI startup, database I/O and post-render
media work.


## Phase 17 refinement handover (historical; superseded by owner approval below)

This entry supersedes the earlier Phase 17 environment-blocked handover above. Phase 17 work is
implemented and remains uncommitted. Phase 18 has not started.

- Evidence associations bind the actual candidate and display text to a brief, exact composition
  report, renderer manifest, source background and encoded MP4. File hashes and measurement
  timestamps are stored; a stale-file check rejects changed artifacts. The prior mismatch between
  Phase 12 refined MP4 previews and root-file render/composition metadata is removed.
- The private gallery now contains nine freshly rendered examples: three English, three Roman Hindi
  and three Hinglish. Static photo, animated photo and moving-footage modes are all present. Each
  output passed its renderer validation and full decode; three representative encoded mobile-size
  frames per Reel are included. Evaluation backgrounds remain production-ineligible.
- Linked composition measurements provide resolved family/size, measured bounds, safe-area result,
  text-region post-treatment contrast, five transformed-background frame metrics and source quality.
  These are render-time measurements, not OCR or measurements reconstructed from the encoded
  composite.
- Post-render checks inspect MP4/MOV container, stream presence, 1080x1920 dimensions, aspect ratio,
  frame rate, duration, silent-audio policy, full decode and five distributed samples. A coarse
  mode-specific frame-delta check warns on possible moving-footage freezes; intentional static-photo
  mode is exempt. Sampling cannot prove continuous readability or catch every short freeze.
- Eight local encoded controls produced their expected check statuses: 320x568 output and all-black
  output fail; moving source frozen after its opening warns; invalid container bytes fail; clipped
  text and oversized text fail measured bounds; 12px text warns; 1.23:1 low-contrast text fails. The
  four synthetic text composites use measured Pillow bounds and known colors, not OCR or the approved
  renderer output.
- Phase 16 compares against local saved history and earlier examples in this set. Phase 15 named
  recommendation metadata is attached and assessed for explicit metadata-level mismatch only; no audio
  or lyrics are retrieved, embedded or acoustically analyzed.
- Decision logic no longer makes optional `not_assessed` creative judgments block every case.
  Required missing checks still require review, and critical failures override dimension scores.
  Scores are reported with measured coverage and do not predict audience response.
- The Phase 16 fingerprint adapter now converts its numeric saved font weight into the string field
  expected by the fingerprint contract; a regression test covers this path.

Native Windows full regression passed **385 tests in 70.48 seconds** using the existing WinGet
FFmpeg/FFprobe installation. The prior baseline was 378. Targeted tests pass 40 with three FFmpeg
checks skipped when run without the native executable path. Ruff lint and format checks passed for
changed source/tests at this checkpoint. Additional final checks: project-wide lint/format, privacy
checks and `git diff --check` are still to be recorded after final documentation edits. Reported
additional expenditure: **$0**; no provider calls, downloads, dependencies or billing were used.

Remaining limitations: the controlled clipping/low-contrast findings use known fixture geometry and
colors, not OCR or pixel inference from arbitrary encoded output; missing-glyph detection is not
demonstrated. For the nine representative Reels, text-region contrast comes from linked composition
measurements. Semantic writing
quality, visual beauty, background subject suitability, natural motion, audio suitability and audience
response remain human-reviewed or unassessed. Asset rights/authorization remain a separate gate.
Owner review is required before any Phase 17 commit/push. Do not begin Phase 18.

## Phase 17 final validation and owner approval (2026-12-24)

The current refinement supersedes the 385-test checkpoint above. Native Windows regression passed
**387 tests in 72.72 seconds** using the existing FFmpeg/FFprobe installation. Ruff lint and
formatting checks passed, as did `git diff --check` and the Git privacy checks. The private gallery
was regenerated after the final implementation changes and contains nine fresh rendered Reels plus
eight encoded defect controls. The nine baseline Reels pass technical validation; the gallery keeps
their originality review and production-ineligible evaluation backgrounds visible as separate
outcomes. The controls exercise wrong resolution, black frames, moving-footage freeze, invalid
container, clipping, tiny text, low contrast and oversized text. Text defect fixtures use known
geometry/color evidence and do not establish general OCR or arbitrary encoded-pixel detection.
All eight controls matched their intended targeted checks (8/8), not a general accuracy benchmark.
All nine Reel scores are 80.6 with 71% coverage, and all nine originality decisions are
`review_required`. Synthetic music-mismatch and duplicate-history cases returned `pass`; targeted
correction and verification are mandatory at Phase 18 opening. Missing-glyph detection, continuous
readability, semantic background suitability, emotional authenticity and subjective aesthetics
remain limited. Evaluation-only backgrounds are production-ineligible; music popularity, Instagram
availability and use rights remain unknown. Per-Reel gallery timing means were 0.010 s pre-render,
1.649 s post-render and 7.409 s render time. No additional expenditure, provider calls, downloads or
dependencies were used. The owner reviewed the refined gallery and approved Phase 17 for
development completion. Existing Phase 23 end-to-end/comprehensive validation requirements remain
in force.

## Phase 18 — Candidate ranking and intelligent regeneration (2026-12-25)

Phase 18 is completed for development and checkpointed at `92b2fda2837e17484f18028dc64a4003d292f6a7` on `origin/main`. A
bounded local evaluation pool joins nine Phase 17 rendered evaluation Reels to nine saved Phase 10
content candidates. The nine rendered candidates span English, Roman Hindi and Hinglish and all
three background modes. Evidence-weighted ranking uses linked content, visual, originality,
named-music, owner-preference and verified-research signals with explicit coverage, confidence,
upper bounds and hard production gates. Pair-aware selection avoids exact and same-language near
duplicates while preferring available diversity without quotas. In the latest session, the nine
rendered candidates score from 53.66 to 55.62 at 64% evidence coverage. It selected one Hinglish
romance case (55.62) and one Roman Hindi nostalgia case (55.44); both remain `review_required` and
production-ineligible. Unrendered content candidates without an
assessment score zero rather than receiving inferred credit; the combined-pool score range is not
a meaningful candidate-quality comparison.

Immutable candidate revisions, append-only session/action history and resumable local persistence
are stored in the ignored intelligence SQLite database. Typed correction planning maps known Phase
17 findings to bounded actions. A synthetic clipped-text control was changed and rendered with the
existing renderer; linked bounds, safe area, technical checks and full decode passed. A local named
music recommendation changed from mismatch warning to pass without an audio download or rerender.
Background correction is blocked because the evaluation pool contains no production-authorized
alternative. These are two successful component-level demonstrations and one blocker, not the
requested six-case benchmark or production efficacy evidence. The Phase 17 gallery now correctly
shows its synthetic humor/music mismatch as a warning and exact duplicate history as a critical
failure.

The private review page is `references/reports/ranking-regeneration/phase18-review/index.html`.
No provider request, inference, media download, dependency or paid service was used; additional
expenditure is $0. Semantic/aesthetic judgments, rights, true production eligibility and likely
audience response remain outside the ranking evidence. Corrections use supplied, exact linked
evidence; unresolved subjective recommendations stay review-required. Final native regression,
code-quality and privacy results are recorded in the Phase 18 final-validation entry below.

### Phase 18 final technical validation (2026-12-25)

Native Windows regression passed **414 tests in 72.03 seconds** using the existing installed
FFmpeg/FFprobe tools. Project Ruff lint passed and all **178 Python files** passed the formatting
check. `git diff --check` passed (Git emitted only expected LF-to-CRLF working-copy notices).
Git-ignore checks confirmed `.env.local`, `data/intelligence.sqlite3`, and the private Phase 18
HTML report are ignored. No tracked ignored artifacts were found. The Phase 17 and Phase 18
private galleries were regenerated after the final implementation changes. Phase 18 completion was owner-authorized, committed and pushed; Phase 19 was then authorized and implemented.


## Phase 19 ? end-to-end pipeline (2026-12-25)

Phase 19 is implemented and awaiting owner review. Phase 18 was finalized first and pushed to `origin/main` at `92b2fda2837e17484f18028dc64a4003d292f6a7`.

The bounded pipeline persists versioned sessions and idempotent stage events in the ignored intelligence database. It connects the existing Knowledge Base and eligible cached research, multilingual content generation, local creative direction/background selection, named music recommendations, pre/post-render quality checks, Phase 16 originality, Phase 18 ranking, one targeted typography correction and final local packaging. CLI entry points are `reel pipeline plan`, `run`, `resume`, and `gallery`. Evaluation accepts evaluation-only assets and marks packages as not production-ready. Production preflight fails closed without an owner-accepted, production-authorized local background; manual song rights/availability remain required.

Fresh live evaluation session `06fb756d-9ddd-4c12-bad4-6113e71bc205` used three sequential Gemini requests on the verified configured free-tier model `gemini-3.5-flash-lite`. It generated nine fresh candidates across English, Roman Hindi and Hinglish; two failed candidate/brief checks, three were shortlisted and rendered, and two were selected for evaluation packages. Gemini reported 3,313 input and 1,225 output tokens. Local ledger now records three successful reservations and one reconciled pre-HTTP sandbox denial. No billing was enabled and reported additional expenditure is $0. A separate offline saved-candidate run `979be3ed-8604-476e-84a8-efe4f514125e` generated no provider requests; it assessed nine saved candidates, rejected two, rendered two, and selected two.

The private primary review page is `references/reports/pipeline/phase19-review/index.html`; session packages and manifests are under the session-specific directory. Evaluation backgrounds remain production-ineligible. The observed batch produced no verified targeted correction, so correction efficacy is not demonstrated by this run. Research quality remains limited and the pipeline uses only already-cached, corroborated, unexpired non-Meta research when available. The six-case correction benchmark, broader score calibration, stronger semantic/aesthetic assessment, originality-history coverage, music evidence and production asset authorization remain open; Phase 23 validation remains required.

Initial post-implementation native regression passed 418 tests in 79.05 seconds with existing FFmpeg/FFprobe. Ruff lint passed and 150 source/test files passed formatting checks. A final complete run after the remaining serialization and metadata fixes is pending below. Phase 19 remains uncommitted and unpushed pending owner review. Phase 20 has not started.


### Phase 19 final verification (2026-12-25)

After correcting the Hindi typography target to remain within the 48 px minimum, the persisted live session was resumed without additional Gemini requests. Final live funnel: 9 generated, 2 rejected, 3 shortlisted, 3 rendered, 2 selected. It used 3 successful Gemini reservations with 3,313 input and 1,225 output tokens. The separate offline saved-candidate run selected 2 from 9 using zero provider requests. The live session's selected packages pass the aggregate quality decision and local originality check; they still fail the background production-eligibility gate and remain evaluation-only. No targeted correction was triggered, so correction efficacy is not claimed by the E2E sample.

Final full native Windows regression passed **421 tests in 70.53 seconds** with installed FFmpeg/FFprobe. Ruff lint passed; all **150 source/test files** passed formatting check; `git diff --check` passed with only normal line-ending notices. `.env.local`, the local SQLite database, generated private galleries and pytest artifacts were confirmed ignored. No tracked ignored artifacts were found. Additional expenditure is $0. Phase 19 remains pending owner review and uncommitted/unpushed. Phase 20 has not started.

### Phase 19 final refinement and integration validation (2026-12-26)

Supersedes the earlier 421-test and no-correction checkpoint above. Fixed shortlist reporting and
candidate event history (current operation state remains upserted; append-only transition history
retains failed-to-complete transitions). Corrected layout recovery so a shrink action lowers the
renderer maximum and fit floor, not only its preferred size. Verification now compares new critical
failures against existing checks, so a pre-existing production authorization blocker does not
invalidate a successful visual correction. Render duration is measured around the renderer call
instead of defaulting to zero when the renderer omits an elapsed-time field.

The persisted live session remains 9 generated, 2 rejected, 3 shortlisted/rendered and 2 evaluation
selections from three sequential Gemini requests, with 3,313 input and 1,225 output tokens. Its
988.441s wall duration includes interruption and recovery; timing was incomplete for that run.
A new offline saved-only session `c26d9ca0-c371-4f92-9868-06f693153dbc` completed in 38.769s with
9 saved candidates, 3 shortlisted, 2 rendered/selected and zero provider requests. The third
shortlisted render was rejected by static-photo frame-consistency validation (mean absolute frame
difference 1.2987; 14.89% of pixels changed above threshold 3), so it was not packaged. Its
measured active-stage total was 28.324s: two renders 16.358s and 7.364s, assessments 1.440s and 1.432s,
briefs about 0.56s, shortlist 0.129s and packaging 1.046s.

Explicit mode session `4e6f8c4d-b7cb-410e-b5e1-c4444834a968` rendered static photo,
animated-photo and moving-footage examples. All three were 1080x1920 H.264, 8.2s and passed
FFprobe/full decode and post-render quality assessment. Each mode was explicitly requested. Their
local asset provenance is carried through briefs, composition/render metadata, quality evidence,
ranking and manifests; the assets remain pending owner acceptance and production-ineligible.

Controlled correction case A session `correction-fixture-709de276` failed layout planning before
encoding, applied a bounded typography correction, rendered again and passed post-render assessment
with 2 render attempts. The first plan produced no MP4. Case B session `edaaf98c-5de6-4a1a-9aab-f7527eb23966`
replaced a synthetic heartbreak-mood recommendation on a humor fixture with the local catalog's
“Adventure of a Lifetime” (Coldplay; editorial metadata “playful, bright, lively”). Both music
checks passed; the existing silent MP4 was reused without rerender. Case C found zero
owner-accepted production-authorized alternative backgrounds and blocked replacement. These are
targeted fixtures, not the Phase 18 six-case benchmark. No AI/provider calls or music downloads
were used for these refinements.

Final native Windows regression passed **426 tests** with installed FFmpeg/FFprobe. The three
explicit mode files and the corrected Case A MP4 passed FFprobe and full decode. Project source/test
Ruff and formatting checks, `git diff --check`, Git ignore/privacy checks and tracked-ignored-file
checks are recorded after this entry. Additional expenditure is **$0**. Phase 19 remains pending
owner approval, uncommitted and unpushed. Phase 20 has not started.

Final checks: **426 passed in 70.15s**; `ruff check src tests` passed; all **150** source/test files
passed `ruff format --check src tests`; `git diff --check` passed with standard LF-to-CRLF notices.
`.env.local`, `data/intelligence.sqlite3`, the private Phase 19 gallery and
`.pytest-phase19-final` are ignored; `git ls-files -ci --exclude-standard` returned no tracked
ignored artifacts. HEAD and `origin/main` both remain `92b2fda2837e17484f18028dc64a4003d292f6a7`.
Phase 19 edits remain unstaged and uncommitted. The pre-existing untracked `UI_assets/image.png`
was left untouched and is outside the Phase 19 change set.

## Phase 19 owner approval and Phase 20 implementation (2026-12-26)

The owner approved Phase 19 for development completion and authorized its checkpoint before
Phase 20. Commit `bff4652a421d1b92664c9f919d5d981b2109ef57` (`feat: integrate end-to-end reel
generation pipeline`) is on `origin/main`; local HEAD and `origin/main` were verified equal. Its
recorded evidence remains the 426-test native run, three live Gemini requests (3,313 input and
1,225 output tokens), nine candidates, three renders/two evaluation selections, three explicitly
validated background modes, controlled typography and music corrections, a blocked unauthorized
background replacement, and the documented static-photo frame-consistency and production gates.
No additional expenditure was reported.

Phase 20 implements one responsive React/TypeScript/Vite page served with its API from a
loopback-only Python standard-library HTTP server. It reads the existing pipeline session store
and output manifests, persists supported preferences/reviews/idempotency/revision lineage in
additive tables in the ignored intelligence database, and enforces media path and production
export gates server-side. Generation defaults to saved-only and a malformed non-boolean `live`
field cannot enable inference. The UI uses actual stage records, native 9:16 MP4 playback, saved
history, music copy/alternatives, creative review, background provenance, output export and the
implemented local music-only revision path. Other regeneration actions return a blocker; no
fictitious success is recorded. Details and deferred behavior are in
`docs/LOCAL_WEB_APPLICATION.md`.

Browser verification resumed saved-only session `31370947-a171-434e-9de1-21141cc6af16` after its
initial sandboxed encoder access failure. The same persistent session completed with nine
generated, three rendered and two selected evaluation outputs; it used zero provider requests.
The initial failure was the Codex sandbox's denied access to the existing WinGet FFmpeg binary,
not provider or render input failure. Launching the server with the installed tool accessible
allowed the saved session to resume. Edge loaded the two actual MP4s as 1080x1920, 8.2-second
videos. Browser measurements at 1920, 1440, 1366 and 390 pixels reported no horizontal overflow.
No browser request left the loopback server. A supported music-only regeneration created a
traceable local revision and reused the silent MP4. Synthetic browser approve/reject and settings
save/reload actions passed against a disposable database; no owner review decision was recorded
on a real candidate.

The complete native Windows regression passed **433 tests in 72.37 seconds** with installed
FFmpeg/FFprobe. Focused web/pipeline tests passed **17 tests in 2.42 seconds**. Ruff lint passed
and all **152** Python source/test files passed formatting checks. Frontend `npm run typecheck`,
`npm run lint` (Biome 2.6.12), and `npm run build` passed. The production bundle emitted two
non-fatal Lucide module-level `use client` directive warnings. `git diff --check` passed with
ordinary LF-to-CRLF notices. `.env.local`, the intelligence database, private review screenshots,
pytest temp data, `web/node_modules` and `web/dist` are Git-ignored; no tracked ignored files were
found. `UI_assets/image.png` remains unmodified and untracked. Reported additional expenditure is
**$0**.

At the time of this initial record, Phase 20 awaited owner review. The owner later approved the
interface and authorized its commit/push. The private browser screenshots are in
`references/reports/webapp/phase20-review/`; open the app at `http://127.0.0.1:8765/`. Phase 21
scheduling is now separately authorized. Known limits include blocked
content/background/layout/complete regeneration paths, no safe immediate cancellation, no
scheduling or publication integration, and existing creative-quality, production-background and
music-rights gates.

### Phase 20 visual refinement from owner feedback (2026-12-26)

Refined the existing SPA after the owner said its typography felt dull and requested stronger
regional pink light, smooth transitions, a branded reload state and continuous page motion. Replaced
unavailable named font preferences with locally installed Book Antiqua serif headings and Segoe UI
interface text. Concentrated stronger pink/lavender glow around the hero title, generation controls
and main Reel cards, while leaving broad surfaces light. Added coordinated hover/press/entry
transitions, a softly drifting ambient gradient, a floating spark mark, pulsing readiness and active
pipeline indicators, and a centered ReelStudio overlay on first load/reload that remains until the
local state request completes and then fades. Existing reduced-motion handling reduces animation
and transition durations.

Edge verified the logo overlay on first load and refresh. Computed styles showed the installed-font
stacks and active ambient/spark/readiness animations; `prefers-reduced-motion: reduce` reduced the
ambient animation to 0.01 ms. Desktop and mobile browser widths (1920, 1440, 1366 and 390 pixels)
had no horizontal overflow. No external browser requests were made. Latest private screenshots are
in `references/reports/webapp/phase20-review/` (`reload-transition.png`, `reload-on-refresh.png`,
and `main-refined-*`). `npm run lint`, `npm run typecheck` and `npm run build` pass. The two
non-fatal Lucide directive warnings are unchanged. These are frontend-only changes; the full native
Windows Python regression most recently passed 433 tests in 72.37 seconds in the preceding
Phase 20 verification. No provider calls or additional expenditure were made. Phase 20 remains
pending owner approval, uncommitted and unpushed.

### Phase 20 Reel provenance layout correction (2026-12-26)

Moved “Details and provenance” out of the card content flow into a fixed, viewport-level dialog
rendered through a React portal. The former inline disclosure increased the shared Reel grid row
height when opened, causing both stretched player wrappers to resize and shift. The dialog now
overlays the page while the two cards and players retain their original coordinates and dimensions.
Native Edge checks opened and closed the dialog from each Reel at 1440 px and 390 px widths. In all
four cases, both player bounding boxes remained unchanged, the dialog fit within the viewport, and
the page had no horizontal overflow. The private screenshot is
`references/reports/webapp/phase20-review/details-modal-position-stable.png`. Frontend Biome lint,
TypeScript/Vite production build and `git diff --check` passed. The build retains the existing two
non-fatal Lucide `use client` directive warnings. No backend code, live API calls or paid services
were involved; additional expenditure remains $0. The owner subsequently approved Phase 20 and
authorized its checkpoint before Phase 21 work.

### Phase 20 song-alternatives and type-size refinement (2026-12-26)

Replaced the inline expanding song-alternatives disclosure with a viewport-level dialog rendered
through a React portal, matching the fixed-position provenance panel. The alternatives list no
longer contributes to the Reel grid row height. Increased the smallest interface text sizes by one
pixel (9→10, 10→11, 11→12 px) and used clearer spacing and track/artist hierarchy in the dialog.
Native Edge checks opened both the provenance panel and song alternatives from both Reel cards at
1440 px and 390 px viewport widths. In all eight checks, both player bounding boxes remained
unchanged, each dialog fit within the viewport, and horizontal overflow stayed false. The private
song-alternatives screenshot is
`references/reports/webapp/phase20-review/song-alternatives-position-stable.png`. Biome lint,
TypeScript/Vite build and `git diff --check` passed; the same two non-fatal Lucide directive build
warnings remain. No backend/provider calls or extra costs were involved. The owner approved Phase
20 and authorized its checkpoint before Phase 21 work.

### Phase 20 final approval and checkpoint validation (2026-12-26)

The owner approved the current Phase 20 visual design and authorized its commit and push before
Phase 21 implementation. Final native Windows regression passed **433 tests in 71.55 seconds**
with the installed WinGet FFmpeg/FFprobe. The first attempted test invocation hit an inaccessible
repository-local pytest temp directory; the successful run used a fresh `%TEMP%` base and the
existing WinGet `bin` directory via a process-only `REELSTUDIO_FFMPEG_BIN`/`PATH` setting. Ruff
lint passed and all **187 Python files** passed formatting checks. Frontend Biome lint, TypeScript
build/typecheck and Vite production build passed; Vite retains two non-fatal Lucide `use client`
directive warnings. Browser checks on both provenance and alternatives overlays at 1440 px and
390 px confirmed both player boxes unchanged, dialogs within the viewport and no horizontal
overflow. `git diff --check` passed with ordinary line-ending notices. The Phase 20 commit stages
only app, test and documentation files; the separate untracked `UI_assets/image.png` is excluded.
Credentials, private references, local databases, reports, downloaded/generated media, `web/dist`
and `web/node_modules` remain ignored. Additional expenditure is **$0**. Phase 21 is authorized
only after this checkpoint; recurring generation remains disabled unless the owner explicitly
activates it.

### Phase 21 scheduling implementation and native validation (2026-12-26)

Phase 20 is checkpointed at `ea4cae4ae31f34d14f7d154df87cbc21c0a55d70` and synchronized with
`origin/main`. The owner approved Phase 21 for development completion and authorized the checkpoint.
The recurring task is disabled, no generation time is set, and no production or fresh inference
task was activated.

The scheduler reuses Phase 19 `PipelineEngine` and Phase 20's local service/API boundary. It stores
validated settings and daily occurrence records in additive tables in ignored
`data/intelligence.sqlite3`; claims are transactional and a durable cross-process lease prevents
overlap among scheduled, CLI and UI pipeline work. A new occurrence gets a new session; a failed
occurrence resumes its saved session after bounded cooldown. Live scheduled generation uses fresh
content and existing provider budgets. Saved candidates require explicit offline evaluation test
mode. Production preflight blocks before provider calls when required authorization is absent.

Native Windows evidence:

- A one-time offline evaluation occurrence completed with nine saved candidates assessed, two
  rendered and two selected in 38.94 seconds. The ledger reports zero provider requests. Its
  Task Scheduler action was manually started while on battery and Windows reported
  `LastTaskResult=0`.
- The first one-time timer did not fire while the laptop was on battery. The task was Ready, and
  inspection showed Windows' default `DisallowStartIfOnBatteries=True`; the current battery state
  confirmed the condition. A separate status-only task with explicit allow-on-battery settings
  automatically fired at 2026-12-26 22:19:41 Asia/Kolkata, with `LastTaskResult=0` and zero missed
  runs. No provider request or render occurred in that status smoke. Both temporary tasks were
  removed. The recurring generation task remains AC-only, `WakeToRun=False`, and uses
  `StartWhenAvailable`; its daily timed trigger was not tested while connected to AC.
- Current native Task Scheduler status after cleanup: available, disabled, unregistered and no
  next run. The execution ledger retains the test-only evaluation result.
- Edge/Playwright opened the actual Settings modal and captured the Automation panel at 1600 px
  and 390 px. Both viewports had zero horizontal overflow and no page errors. This exposed and
  fixed a `null`-preferences frontend crash; schedule API responses now provide an empty object.
  Saved package cards now identify scheduled, manual or offline-test origin separately from
  evaluation/production status; an API test verified scheduled-session attribution from SQLite.

Final native Windows regression passed **447 tests in 78.19 seconds** with the existing WinGet
FFmpeg/FFprobe; zero failed and zero skipped. Ruff passed across `src` and `tests`, and all **158**
Python source/test files passed formatting. Frontend Biome lint, TypeScript checks and Vite build
passed; two existing non-fatal Lucide `use client` directive warnings remain. `git diff --check`
passed with ordinary line-ending notices. The private review and screenshots are under
`references/reports/scheduling/phase21-review/` and remain Git-ignored. Additional expenditure is
  **$0**.

Limitations: normal fresh live scheduling has not been exercised and made no provider call. The
daily generation task waits for AC power and an interactive signed-in user; it does not wake a
powered-off or sleeping laptop. Its automatic timer still needs an owner-approved AC-connected
validation. Browser generation freshness, broad creative quality and production readiness remain
Phase 23 work; resource optimization is authorized as Phase 22. Do not activate recurring
generation or begin Phase 23 without explicit owner direction.

### Phase 22 reliability implementation update (2026-12-27)

Phase 21 was checkpointed to `origin/main` at `a296ecdf4119dba97ef16472d017690d4d9726f9` before
Phase 22 work. Phase 22 is authorized and remains uncommitted, unpushed and not approved. No Phase
23 work or recurring live task activation occurred.

Implemented local-only `reel reliability health` and `storage`, a 256 MiB pre-run free-space guard,
bounded JSONL pipeline transition logging that omits arbitrary payloads, consistent SQLite online
backup plus isolated restore verification, and H.264 static sampling of exact-index P frames within
one GOP. Provider credentials are presence-only in diagnostics; there are no health-check API
requests. Backups include the SQLite state and allowlisted config, exclude `.env.local` and media,
and refuse existing destinations. No cleanup of owner content is performed.

The saved-only run `3c2cf3e2-4f4f-4be9-8edc-caf78dc4f008` assessed nine saved candidates, rendered
three, selected two and used zero provider requests in 40.262 s active/41.026 s wall. The historical
38.769 s run rendered two; these runs are not comparable. New render durations were 16.313, 9.556
and 7.403 s. The static case passed with within-GOP mean differences 0.0033 and changed-pixel
fractions 0.0. One saved candidate also passed all three explicit background modes. All outputs
remain evaluation-only.

Native read-only checks confirmed FFmpeg/FFprobe resolution and SQLite `quick_check`. The DB
reported nine session rows marked running/interrupted with no active pipeline lease; health reports
`review_required` and does not auto-resume or clear them. The SQLite backup and isolated restore
each passed `quick_check`; the active DB was not overwritten. Storage inventory measured 259.46 GB
free, 33.25 MB data, 15.04 MB cache, 4.05 KB logs and 837.85 MB private reports. The laptop power
status was `Offline`, so AC-connected scheduler validation was not performed. No provider request,
new dependency or additional expenditure occurred.

Six focused reliability tests cover backup/restore, credential omission, log redaction, low-space
blocking and encoded static/moving H.264 fixtures. One earlier full-suite attempt before the
legacy test-double fallback had 449 passes and two failures; the compatibility fix passed both in a
focused rerun. Final native Windows regression then passed **453 tests in 77.50 seconds** with the
installed FFmpeg/FFprobe. Ruff lint passed and all **162 Python files under `src` and `tests`**
passed formatting checks. Frontend Biome lint, TypeScript typecheck and Vite build passed; the build
retains two non-fatal Lucide `use client` directive warnings. `git diff --check` passed with
ordinary line-ending notices. Git ignore checks confirmed `.env.local`, the SQLite database,
private gallery and pipeline log are ignored, and no tracked ignored files exist. The private
report is `references/reports/reliability/phase22-review/index.html`. The repository-wide Ruff
format check was blocked by access denied on the pre-existing `.pytest-phase17-focused` directory;
the requested source/test scope passed. Phase 22 remains in progress and uncommitted pending owner
review. Process-tree CPU/peak memory, temp peak, matched performance, a broader fault matrix, safe
cleanup, provider-expiry/budget status and AC timer validation remain open.

### Phase 22 final-refinement update (2026-12-27)

Conservative cleanup and a read-only recovery preview are implemented. The preview distinguishes
lease/process status, saved-only or persisted generation, local recovery candidates, fixture orphans
and uncertain external outcomes. One local pre-generation session was resumed with explicit
`--saved-only`; it rendered three and selected two using zero provider requests. Other historical
rows were not resumed or deleted. Temp cleanup is limited to aged recognized temporary files under
fixed output/cache roots, requires `--apply --confirm`, acquires the shared operation lock, rechecks
size/mtime, and reports locked files. No real file was eligible; isolated cleanup tests passed.

Three repeats of each explicit background mode and three full saved-only runs measured wall time,
process-tree CPU and sampled peak working set. Full-pipeline medians: 42.391 s wall (42.289–42.554),
56.844 s sampled process-tree CPU (55.953–60.203), 1,331,863,552 B sampled peak working set
(1,331,216,384–1,380,519,936). Mode render medians were 11.142 s static, 15.136 s animated and
9.544 s moving footage. A session temp-pattern sample peaked at 3,198,726 B; full session artifacts
peaked at 9,178,710 B. Sampling may miss short-lived children. Historical Phase 19/22 runs rendered
different counts, so no matched before/after speedup is claimed. Renders and quality assessment
dominated measured stages; no optimization rewrite was justified.

Static validation combines within-GOP predictive frames (existing 1.5 full-resolution bound) with
blurred quarter-size cross-GOP structure (2.0 bound). Identical detailed encoded frames measured
1.0326 cross-GOP difference; a controlled one-pixel-per-GOP slow shift measured 3.1279–6.3684 and
was rejected. Full FFprobe/decode checks remain. One combined regression invocation received
`KeyboardInterrupt` at the cross-GOP fixture; that fixture passed separately. Bounded native test
groups covered all 465 collected tests (181 + 86 + 15 + 129 + 54). Ruff lint and formatting passed
(162 source/test files). Frontend Biome/typecheck/build passed earlier in this refinement; two
non-fatal vendor Lucide warnings remain. No provider calls, new dependencies or added expenditure.

Phase 22 is completed, validated and owner-approved; its checkpoint is authorized. Phase 23 is
authorized after the checkpoint. The one-time AC-connected Task Scheduler validation could not run while the laptop was on
battery; exact later instructions are in `RELIABILITY_AND_PERFORMANCE.md`. The 256 MiB free-space
check is a safety floor, not a workload-sized completion guarantee. Process telemetry is sampled,
provider token expiry is not stored, and historical session/provider correlation can remain
uncertain. The private gallery is `references/reports/reliability/phase22-review/index.html`.
