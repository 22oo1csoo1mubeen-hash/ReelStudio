# ReelStudio Roadmap

The project is delivered in 7 stages and 25 phases. All phases 0–24 are now complete for
development. Completion means implementation and documented phase validation are finished; it does
not mean every feature has passed owner creative acceptance, received production authorization, or
demonstrated long-term operational readiness.

Phase 1 was completed and approved before the remaining Phase 0 feasibility work. Phase 0 and Phase 1 are completed and
approved. Phase 2A Reference Collection and Technical Analysis and corrective subphase 2B Automated Semantic Reference
Analysis and Phase 3 Creative Knowledge Base are completed and approved. Phase 4 Premium Typography Engine was approved
on 2026-12-16, Phase 5 Static Background Renderer on 2026-12-17, and Phase 6 Moving Background Renderer on 2026-12-18.
Stage 1 Foundation, Stage 2 Premium Video Rendering and Stage 3 Creative Intelligence are complete. All 25 phases are complete for development, with their phase-specific limitations retained below. Phases that were conditionally accepted remain conditional in their evidence and production scope; roadmap completion does not remove research-quality, rights, operational, or creative-quality gates. Phase 14 research still has zero independently source-reviewed relevant observations and zero supported current trend signals in its recorded pilot; Phase 15 music rights and Instagram availability remain unverified.

## Stage 1 — Project Foundation

### Phase 0: Environment and feasibility analysis
- Objective: Verify environment and test the zero-cost, ARM64, multimedia and provider assumptions.
- Deliverables: Hardware/software report, isolated FFmpeg and typography/image POCs, provider/license research, resource
  estimates, failure fallbacks and `docs/FEASIBILITY.md`.
- Dependencies: Windows, Python, Git, FFmpeg/FFprobe and official provider documentation.
- Acceptance: Measurements are separated from estimates; external services without keys remain documented/conditional;
  no reference media is uploaded and no production engine is implemented.

### Phase 1: Project initialization
- Objective: Establish structure, environment, CLI and documentation.
- Deliverables: Installable package, validated config, tests and security foundation.
- Dependencies: Compatible Python, Typer, PyYAML.
- Acceptance: All Phase 1 criteria pass or blockers are explicit.

### Phase 2: Reference collection and analysis
- Objective: Import authorized reference Reels and build reproducible technical and meaningful semantic analyses.
- Deliverables: Reference ingestion, metadata, technical/visual measurements, semantic observations, evidence-backed
  creative relationships, provenance and private local persistence.
- Dependencies: Approved references, Pillow/OpenCV, storage.
- Acceptance: Analysis is reproducible, source provenance is retained, and technical plus semantic coverage is validated.
- Phase 2A status: Completed and approved. The 121 files consist of 50 image files (49 unique; one exact duplicate) and
  71 videos, representing 120 unique references. Technical analysis coverage is 100%.
- Phase 2B status: Completed and approved. Gemini-based semantic coverage is 100% across the 120 unique references,
  yielding 1,418 observations and 184 creative relationships. The representative five-reference pilot passed quality
  review before full processing. The full semantic database remains local and Git-ignored.
- Verification: 74 automated tests passed; reported financial expenditure is $0.

### Phase 3: Creative Knowledge Base (completed and approved)
- Objective: Persist reusable patterns without rigid templates.
- Deliverables: Private SQLite aggregate schema, taxonomy normalization, generalized evidence-supported profiles,
  relationship aggregation, local multi-trait retrieval, incremental-safe rebuilds and local reports.
- Dependencies: Phase 2A and Phase 2B, completed and approved. Phase 3 was approved by the project owner on 2026-12-14.
- Acceptance: Knowledge is searchable, local and traceable.
- Completion evidence: schema v6; 120 sources; 535 normalized terms; 16 recurring profiles; 184 retained relationship
  records; ten real retrieval examples (seven matches, three insufficient-evidence responses); 81 passing tests; local
  reports are ignored by Git. The project owner reviewed and approved Phase 3 on 2026-12-14.

## Stage 2 — Premium Video Rendering

### Phase 4: Premium typography engine (completed and approved)
- Objective: Render elegant, multilingual text.
- Deliverables: Validated reusable multilingual text specs with fixed/shrink/opt-in grow sizing; local licensed font catalog; measured/fitted transparent RGBA overlays; Phase 3 typography guidance; CLI, synthetic and locally reviewed supplementary galleries, browser tests, resource benchmarks and documentation.
- Dependencies: Playwright/Chromium, fonts.
- Acceptance: Text fitting and safe-area metrics, contrast inspection, Hindi shaping, offline font/license provenance, regression/browser tests and owner review of actual gallery outputs are validated.
- Status: Approved by the project owner on 2026-12-16; implementation is checkpointed separately from Phase 5.
- Completion evidence: Five OFL font families with retained notices/provenance; Edge/Playwright shaping and fit
  measurement; English, Hindi, Hinglish and mixed scripts; fixed/shrink/opt-in grow sizing; multi-block rich text;
  transparent overlays; final 24-composition gallery with 24/24 valid layouts; 113 passing tests; Ruff and Git diff
  checks passed; reported additional expenditure is $0.

### Phase 5: Static background renderer (completed and approved 2026-12-17)
- Objective: Produce complete 9:16 Reels from manually supplied photographs, with genuinely static mode and optional
  subtle photograph-only motion, while preserving stationary Phase 4 typography.
- Deliverables: Validated image preparation/cropping, configurable photographic processing, FFmpeg encoding, cover
  generation, CLI integration and private actual-video evaluation gallery.
- Implementation evidence: local renderer, validated 1080x1920 MP4 output, controls for crop/focal point/protected regions,
  optional grade/effects and photo-only motion, stationary Phase 4 overlay, covers and FFmpeg/FFprobe validation.
- Owner-reviewed creative evidence: 15 distinct Pexels-listed-free photographs, each used once in the primary gallery;
  nine static and six subtly animated clips; 15/15 videos and typography overlays validated; exact and near-duplicate
  checks passed under the documented threshold. The private gallery is an internal benchmark, not a bundled stock library.
- Dependencies: Existing Pillow, NumPy, Playwright/Edge and FFmpeg/FFprobe; no new service or model is authorized.
- Acceptance: Actual 1080×1920 MP4 outputs, static and optional motion validation, multilingual typography integration,
  cover images, visual review, full regression tests, measured performance and owner approval — completed. The project
  owner approved Phase 5 on 2026-12-17. Phase 6 was approved on 2026-12-18 after visual review; Phase 7 is authorized.

### Phase 6: Moving background renderer (completed and approved 2026-12-18)
- Objective: Render manually supplied moving footage into technically validated silent Reels with stationary Phase 4 text.
- Deliverables: Video inspection/quality warnings, trim, vertical crop/focal/protected regions, speed and duration policies,
  optional full-source repeat, explicit grading/effects, FFmpeg encoding, cover/output validation, CLI and private review.
- Dependencies: Existing FFmpeg/FFprobe, Phase 4 typography, approved Phase 5 rendering conventions, and locally held
  licensed evaluation videos. No new runtime dependency is currently required.
- Acceptance: Multiple supported containers, tested trim/crop/speed/audio policy, real playable output, source quality
  reporting, full decode, diverse private visual gallery, production-resolution measurements and owner review — met.
  Eighteen local evaluation videos were inspected; 15 suitable distinct sources rendered, with two low-resolution
  landscape crops and one unsupported HDR source excluded. All 15 outputs and 45 decoded representative frames passed
  review; 140 tests passed. Creator attribution remains unverified for eight evaluation sources. See
  `docs/MOVING_BACKGROUND_RENDERER.md` and the ignored local validation report.

### Phase 7: Intelligent visual composition
- Objective: Adapt text composition to an already selected photograph or video and supplied text using explainable
  visual measurements, typography fit, readability and optional Creative Knowledge Base evidence.
- Deliverables: Validated composition specs, output-coordinate background analysis, placement regions, protected regions,
  bounded layout candidates, contrast-aware typography, temporal checks, renderer integrations, diagnostics and private
  visual comparisons.
- Dependencies: Phases 4–6.
- Status and completion: Completed, validated and owner-approved on 2026-12-18 after manual visual review.
- Evidence: 15 primary Reels (four static photos, four subtly animated photos, seven moving videos) and four matched
  comparison videos. All 19 passed FFprobe and full-decode validation; the full regression suite passed 149 tests,
  and Ruff lint/format plus Git diff checks passed. No additional expenditure was reported.
- Capabilities: Heuristic background-aware text placement, adaptive typography, contrast analysis and composition,
  integrated with read-only Creative Knowledge Base evidence and the existing Phase 5/6 renderers.
- Limitations: Visual measurements do not detect subjects, faces, objects or scene meaning. Video analysis samples
  five discrete times and text remains fixed. V07 uses manual 58px top-center placement and a supplied protected
  region; its contrast estimate remains below the 4.5:1 target although the rendered dark treatment passed visual review.
- At this Phase 8 checkpoint, Phase 9 was next and Phase 10 had not yet been authorized; the current Phase 10 status is recorded below.

### Phase 8: Renderer refinement and benchmarking
- Objective: Consolidate the existing rendering paths behind a consistent local interface, refine measurable weaknesses and establish repeatable quality/performance evidence.
- Deliverables: Unified `ReelRenderer` Python interface and `reel render reel` CLI; batched composition typography measurement; local font-byte and glyph-coverage caches; consistent midpoint cover selection in the unified profile; resumable 15-case benchmark and private playable gallery.
- Dependencies: Phases 4–7.
- Status: Completed, validated and owner-approved on 2026-12-21 after review of the revised gallery. At this Phase 8 checkpoint, Phase 10 was not yet authorized.
- Acceptance evidence: 15 final Reels and supplemental V07 passed FFprobe/full decode. Forty-five encoded frames were inspected at 360x640 start/mid/end. V07 sampled 4.503:1 against its 4.5:1 target with feathered treatment. The same-input run took 196.88s versus 227.47s baseline; median changed from 14.15s to 10.34s. The full suite passed 154 tests; Ruff lint, formatting and `git diff --check` passed. Zero additional expenditure or dependencies.
- Resource limits: Sequential CPU-only operation on the owner Windows ARM64 environment; Python planning allocation is measured, while peak memory for the Edge/FFmpeg process tree and peak temporary-disk use were not reliably sampled. V05 and V02 were slower than baseline, chiefly in background sampling/transform and encode/validation. No subject detection, temporal tracking, automatic asset selection or seamless loop work is included.

## Stage 3 — Creative Intelligence

### Phase 9: AI model integration
- Objective: Build a centralized, provider-independent intelligence API for later creative modules while enforcing free-only routing and protecting private reference-derived knowledge.
- Deliverables: Shared request/response and model capability contracts; provider adapters reusing Phase 2B transport; dated model registry; capability routing; versioned prompts; structured JSON validation; synthetic offline/live evaluation; private usage, pacing and cooldown ledger; Knowledge Base context retrieval with a fail-closed external-transmission gate; CLI diagnostics and evaluation.
- Dependencies: Existing Phase 2B Gemini credential and transport; Phase 3 Creative Knowledge Base.
- Status: Completed, validated and user-approved on 2026-12-21. Changes are committed and pushed. Phase 10 was authorized afterward and its current state is recorded below.
- Current provider decision: Gemini `gemini-3.5-flash-lite` is documented by Google as Standard Free Tier, and the project owner confirmed the configured key belongs to the unbilled Free tier project. Exact account quota values are not visible. Groq is not enabled as fallback because the previously used project returned HTTP 403 and current account eligibility is unverified.
- Initial evidence: 10 deterministic offline cases passed; 10/10 live synthetic cases passed structured validation (21.078 s, 1,717 input and 633 output tokens). Refinement evidence: matched original/improved prompt batches covered 12 tasks and 17 completions each at temperature 0.7; both Gemini 3.5 Flash Lite batches passed local schema validation (4.828 s, 1,857 input/1,550 output tokens baseline; 5.438 s, 2,152 input/1,495 output tokens improved). An opt-in Gemini 3.8 Flash batch timed out after two bounded attempts (181.469 s), with no response/token usage. A dimension-only aggregate derived from 16 profiles/81 profile-reference links was transmitted under specific owner authorization; no private media, exact trait values, reference text, IDs or evidence was sent. Final refinement regression: 167 passed in 69.97s; Ruff lint passed, formatting check passed (101 files), and `git diff --check` passed.
- Privacy/resource limits: Evaluation used synthetic text/image plus the owner-authorized dimension-only aggregate; no exact Knowledge Base values or source content left the laptop. Google may use free-tier prompts and outputs to improve products. Local safeguards cap each provider at 16 reservations/day and 20,000 estimated input plus reserved output tokens/day, pace requests by 1.5 seconds and make at most two attempts. These are local limits, not Google account quotas. Gemini 3.8 remained an opt-in comparison candidate; 3.5 remains the configured default.

### Phase 10: Multilingual content generation
- Objective: Generate original English, Devanagari Hindi and Roman Hinglish content for Reels.
- Deliverables: Typed candidates, category/tone/format controls, concept-first structured prompts, dynamically selected owner-approved few-shot examples, aggregate writing-structure context, optional manually curated research inputs, language/originality checks, local persistence/resume, CLI and private review artifacts.
- Dependencies: Phase 3 Knowledge Base and Phase 9 intelligence layer.
- Acceptance: Representative live output passes a documented qualitative review across languages, themes and formats; technical schema validity alone is insufficient.
- Status: Completed, regression-validated and owner-approved on 2026-12-22. Prompt v4 generated 12 candidates, four each in English, Hindi and Hinglish; the owner approved its creative direction. A final check accepts 11/12 and rejects one English-only sample labelled Hinglish. The same validation corrected one prompt-v2 sample; all six v3 samples pass. Prompt v1/v2/v3/v4 histories remain distinct. The planned 54-candidate evaluation was not run. Local reference text was inspected only to derive line/length/POV/question/quote structure counts; category-specific guidance is used only with sufficient matching evidence, otherwise labeled language-level. Full native Windows regression: 193 passed in 65.32s with FFmpeg/FFprobe integrations; Ruff lint, formatting and diff checks passed. The local quota-day ledger then held 11/16 reservations and 14,456/20,000 estimated-plus-reserved tokens. No billing or additional expenditure. Phase 11 was authorized on 2026-12-23, after this Phase 10 checkpoint.

### Phase 11: Background discovery engine
- Objective: Find suitable licensed real-world backgrounds.
- Deliverables: Provider adapter, search-query generation, local cache and provenance, explainable suitability, bounded download and validation, private local library, review/use controls and gallery.
- Dependencies: Owner-provided free Pixabay API key and existing FFmpeg/FFprobe; Pixabay full API access for photo variants meeting portrait resolution requirements is pending.
- Acceptance: Permitted source and license are recorded; candidates meet configured crop, duration, size and decode checks; no private reference content is transmitted; search is paced/cached and rate-limit aware; owner visually reviews the private gallery.
- Current status: Completed, validated and owner-approved on 2026-12-23. The owner approved the reduced private gallery of 10 selected videos and two high-resolution Openverse photos, explicitly accepting the smaller photo sample. Twenty distinct video files passed FFprobe/full decode. The engine supports subject synonyms, normalized phrase/token matching, user-invoked paced discovery, caching, cooldowns, technical gates and categorized diagnostics. Pixabay video discovery is operational; Pixabay full-resolution photo access remains pending. Openverse photo discovery was demonstrated but anonymous rate limits constrain future searches; Pexels integration awaits key availability. No provider access is assumed to authorize unattended search. Each asset still needs explicit local acceptance and applicable license/third-party-rights review before production use.
- Detailed status and limits: [Background discovery engine](BACKGROUND_DISCOVERY_ENGINE.md).

### Phase 12: Creative direction engine
- Objective: Coordinate category, mood and visual direction.
- Deliverables: Typed creative briefs, local content/KB/media resolution, background-mode selection,
  typography and renderer integration, validation/override CLI, and a private playable review gallery.
- Dependencies: Phases 3, 9–11.
- Status: Completed and technically validated after the owner authorized a final targeted aesthetic refinement. The final revised outputs are not represented as personally reviewed by the owner.
- Evidence: Nine actual 1080x1920 silent MP4s from usable Phase 10 candidates cover English, Hindi and Hinglish,
  eight themes and all three background modes. The gallery selects all nine assets without supplied mode, asset,
  typography or layout overrides; all assets are distinct. FFprobe and full decode passed for all nine. Each has a
  full-resolution encoded midpoint, 360x640 preview, and a previous-versus-refined comparison. Sampled 10th-percentile
  contrast ranges from 4.546:1 to 18.174:1 in the final run. The final native regression, Ruff, privacy and diff checks are recorded
  in `docs/PROGRESS.md`.
- Limitations: Decisions use local heuristics over candidate metadata and provider tags. Search-query text is a weak
  tie-breaker only and cannot establish scene suitability. They do not detect
  subjects, faces, text-safe regions or semantic scene meaning. Evaluation assets are not production-cleared.
  Reference-derived profiles are used only when a recurring match has at least three unique-reference supports;
  unsupported requests are labeled as insufficient evidence.
- Gate: Phase 12 is complete. Phase 13 was separately authorized and conditionally completed for development on 2026-12-23.

## Stage 4 — Trend Intelligence

### Phase 13: Instagram-first creative signal collection
- Objective: Collect fresh, permitted signals from a selected set of relevant Instagram professional creators and clearly separated supplementary sources.
- Deliverables: Meta Business Discovery adapter, configurable local watchlist, bounded cursor pagination and request pacing, caption/metric evidence, conservative metadata labels, provider-specific retention and private report.
- Dependencies: Owner-authorized Meta credentials and applicable access.
- Status: Conditionally completed for development on 2026-12-23; owner accepted research-quality limitations, which Phase 14 must address.
- Live evidence: prior run `d80a850f-f847-477f-84ec-a17da29b31d2` remains the only successful collection (65 records received, 44 new unique saves, 21 duplicate skips, 34 possible caption matches, four accessible accounts, one invalid-user-id; 12 requests). The owner reported a debugger-valid long-lived User token (expires 2027-02-21 14:42:51 UTC; data access expires 2027-03-23 16:32:12 UTC). The earlier one-request Graph code-190 result did not reproduce: a native Python request matching the successful Blue Bottle query and the existing provider both succeeded. The latest bounded niche run `579c16ab-5c59-46aa-8150-d628d37eaf3d` reached four accounts, received 52 records, saved 24 new records and skipped 28 duplicates at the 12-request limit. All 24 new records were classified unrelated; zero new relevant records were added. The current 98-record active set is classified as 45 possible, 51 unrelated and two tag-only. Current publication-age counts are 11/21/48 total records and 3/7/16 possible/relevant records at <=7/14/30 days; the 16 recent relevant records remain concentrated in two creators.
- Refinement: added provenance-backed comedy (`dharnaaaaa`) and Roman-Hinglish/work-life (`shivannitiwari_`) candidates, removed broad `student`/`relatable` relevance terms, separated direct-caption from RSS explanations, refreshed stale Trends labels, and separated recent, historical and excluded evidence in the private report. The two added accounts were API-accessible but did not yield substantive relevant captions.
- Limitations/gates: metadata only; no media or visuals. The owner-reported app remains in Development mode. Owner-reported debugger values are documented; current token loading and app account/version pairing checks passed, and minimal and full-field provider calls succeeded. The earlier code-190 request preceded the `.env.local` write by about eight minutes, supporting a stale prior token as the cause; its subcode/message was not captured. Token loading, minimal Python and full-provider calls now succeed. New-account metadata had no substantive matching caption terms, leaving the requested diversity/relevance improvement unproven. Production/app-review access and exact DPA applicability remain unverified. Expiry cleanup is command-triggered; SQLite secure-delete and post-expiry compaction are enabled, but app-level encryption is not. Tavily is the Phase 14 supplementary search provider and its local key is configured. Four basic searches returned 19 unique URLs; all lack publication dates, no direct creator leads were verified and fresh relevance improvements remain unproven.
- Acceptance: Review actual Reel links/evidence, approve the watchlist and evidence quality, and accept documented privacy, credential and operational limitations. Regression/privacy checks must pass. No long-term trend claim.
- Details: [Instagram-First Creative Signal Collection](AUTOMATIC_INTERNET_RESEARCH.md).

### Phase 14: Trend analysis, memory and research quality
- Objective: Improve Phase 13 relevance, creator and language diversity; analyze permitted fresh evidence; persist explainable trends and recommend original creative briefs.
- Deliverables: Bounded Tavily adapter, balanced/qualified creator watchlist, provider-specific relevance and freshness logic, trend analysis, dependency-aware local trend memory, creative recommendation interface and private review report.
- Dependencies: Phase 13; owner explicitly authorized Phase 14 on 2026-12-23.
- Development status: Completed for development and conditionally owner-approved. Eight purpose-separated Tavily intents cover direct creator profiles, niche examples, cultural conversations, independent patterns and aesthetic presentation across English, Hindi and Hinglish. Across the recorded 57 unique URLs, strict reclassification left zero source-reviewed relevant observations; provider dates were unverified/unknown, and no current signal was emitted. One direct profile candidate passed an API-accessibility check, but creative suitability was unverified. Fifteen original briefs covered nine categories (English 4, Hindi 6, Hinglish 5); local profile retrieval had zero exact topic/language matches and only broad visual-trait support. The research-quality gate remains unmet and is an explicit post-development issue.
- Acceptance: Evidence must demonstrate meaningful relevance, freshness, creator and language improvements; no popularity claims from search rank; persistent memory expires/invalidates dependencies; unsupported findings return insufficient evidence; all cost/privacy/production gates remain intact. The first pilot did not satisfy these quality criteria. Longitudinal forecasting is deferred to later actual observations.

### Phase 15: Music recommendation engine (completed and owner-approved for development)
- Objective: Pair each Reel with up to three identifiable, emotionally suitable songs.
- Deliverables: Offline Apple India Store metadata catalog, 49 editorially tagged identities,
  category/context ranking, exact Instagram search phrases, artist/mood diversity, recommendation
  and selection repetition controls, local feedback, bounded provider pacing, and private gallery.
- Evidence: The 15-case gallery has 15/15 named-track primaries (five English, five Roman Hindi,
  five Hinglish) and 45 named options. Real Phase 12 evaluation-only backgrounds are linked and
  provenance is shown. Popularity/trend, Instagram availability and licensing stay unknown.
- Validation: Native Windows suite passed 342 tests in 67.33s with FFmpeg/FFprobe; Ruff lint,
  formatting (154 files), diff and Git-ignore checks passed.
- Acceptance: The owner approved the gallery and authorized the Phase 15 commit/push on 2026-12-24.
  Current Instagram trends, account/region availability and usage rights remain unverified. Minor
  ranking refinements are scheduled for Phase 18; comprehensive validation is scheduled for Phase 23.

## Stage 5 — Quality Intelligence

### Phase 16: Originality and diversity engine (completed and owner-approved for development)
- Objective: Detect textual, concept, asset and combined-pattern repetition while keeping distinct
  creative work eligible and preserving ReelStudio's aesthetic identity.
- Deliverables: Typed serializable fingerprints, calibrated local similarity signals, perceptual
  asset checks where supported, lifecycle-aware rolling creative memory, explainable warnings and
  variation guidance, CLI review and private evaluation gallery.
- Dependencies: Phases 3, 10-15; reuse existing local SQLite, asset provenance, candidate and music
  history. Large embedding models and external vector services are out of scope.
- Acceptance: Reliable exact matching; measured near-duplicate behavior; cross-language and
  Roman-Hindi limits honestly stated; diverse fixtures avoid routine false rejection; persistent
  history and lifecycle/override behavior are tested; private gallery and full native validation
  pass. Owner review is required before checkpointing.
- Current implementation evidence: Typed fingerprints, local reference hash-only exact checks,
  layered content/concept/background/typography/music comparisons, indexed lifecycle memory, CLI
  commands, 12 synthetic labeled cases and eight saved Phase 12 evaluation briefs are present.
  Full-project native regression passed 371 tests in 68.86s with FFmpeg/FFprobe; Ruff lint and
  162-file formatting passed. Owner approval is recorded on 2026-12-24.

### Phase 17: Automated quality evaluation
- Status: Completed for development and owner-approved; checkpointed on `origin/main`.
- Objective: Assess content, typography, readability, compatibility, originality, technical
  validity and eligibility independently, with evidence and actionable feedback.
- Deliverables: Hash-linked candidate-to-render evidence; stage-aware checks and scoring coverage;
  five-point temporal samples; current-language nine-Reel gallery; and controlled encoded defects.
  Eight controlled encoded defect cases matched their intended targeted check outcomes (8/8):
  resolution, black output, moving freeze, invalid container, clipping, tiny text, low contrast and
  oversized text. Text controls use supplied fixture measurements rather than general OCR or
  arbitrary encoded-pixel analysis. All nine representative Reels scored 80.6 with 71% assessment
  coverage; all nine originality outcomes remain `review_required`. Two synthetic music-mismatch
  and duplicate-history cases returned `pass`, requiring correction and targeted verification.
  Native regression passed 387 tests in 72.72 seconds; Ruff, formatting, diff and Git privacy checks
  passed. See
  `QUALITY_ASSESSMENT_ENGINE.md`.
- The owner approved Phase 17 for development completion. This does not establish production
  readiness. The text controls do not establish general encoded-pixel detection or missing-glyph
  detection; continuous readability, semantic background suitability, emotional authenticity and
  subjective aesthetics remain incompletely assessed. Evaluation-only backgrounds remain blocked
  from production; music popularity, Instagram availability and rights are unverified.

### Phase 18: Candidate ranking and regeneration
- Status: Completed for development and checkpointed at `92b2fda2837e17484f18028dc64a4003d292f6a7` on `origin/main`.
- Deliverables: Evidence-weighted ranking, hard eligibility gates, pair-aware selection, immutable revisions, bounded correction plans and private review.
- Evidence: 18 candidates evaluated, including nine rendered Reels. Rendered scores were 53.66 to 55.62 at 64% evidence coverage; two evaluation candidates were selected. Music mismatch and exact duplicate-history handling were corrected. Two targeted component corrections were verified.
- Validation: 414 native Windows tests passed in 72.03s; Ruff lint/format, diff and privacy checks passed. Additional expenditure $0.
- Limits carried forward: the six-case correction benchmark remains outstanding; content/music scoring differentiation, originality/research/owner-preference evidence and production asset eligibility are incomplete. Evaluation winners are not production-ready. Phase 19 integration must retain these gates; comprehensive validation remains Phase 23 work.
- See `CANDIDATE_RANKING_AND_REGENERATION.md`.

## Stage 6 — Complete System Integration

### Phase 19: End-to-end pipeline integration
- Status: Completed for development, owner-approved and checkpointed at `bff4652` on `origin/main`.
- Objective: Connect existing generation, direction, rendering, music, quality, originality, ranking and persistence stages.
- Deliverables: Versioned resumable sessions, `reel pipeline plan/run/resume/gallery`, bounded candidate funnel, package manifests and private review gallery. Production mode fails closed without owner-accepted production-authorized backgrounds.
- Live evaluation: Nine candidates across English, Roman Hindi and Hinglish; two were rejected, three shortlisted/rendered and two evaluation packages selected from three sequential Gemini free-tier requests (3,313 input and 1,225 output tokens). The original live run's wall time was 988.441s including recovery/interruption; this is not active execution time.
- Offline evaluation: A fresh saved-only run assessed nine saved candidates, shortlisted three and selected two in 38.769s with zero provider requests. Two renders completed; the third was rejected by static-photo frame-consistency validation (mean absolute frame difference 1.2987; 14.89% of pixels changed above threshold 3) and was not packaged. Measured active stage time was 28.324s, including two renders at 16.358s and 7.364s, two post-render assessments at 1.440s and 1.432s, 0.129s shortlist and 1.046s packaging. Brief preparation totaled about 0.56s. The older live run has incomplete per-stage timing.
- Background modes: Explicit local evaluation rendered static photo, animated photo and moving footage. All three 1080x1920 H.264, 8.2s MP4s passed FFprobe/full decode and post-render technical checks. Mode was explicitly requested; this does not establish autonomous selection across modes. All remain production-ineligible with authorization pending owner acceptance.
- Corrections: A controlled layout-planning failure was corrected by lowering the renderer's actual maximum as well as target/minimum, then reassessed as passing (two render attempts; first was rejected before encoding, so no defective MP4 exists). A synthetic humor/music mismatch was locally replaced with a named catalog recommendation; both music checks passed without rerender. A production-background replacement was blocked with zero eligible alternatives. These are three targeted cases, not the Phase 18 six-case benchmark.
- Validation: 426 native Windows tests passed; see the final Phase 19 progress entry for current project-wide lint/format/privacy results. Additional expenditure $0.
- Limitations: Evaluation packages remain production-ineligible. The mode test used explicit modes. Music availability/rights, semantic/aesthetic quality, originality-history coverage and broad score calibration remain limited; see Phase 23 requirements and `END_TO_END_PIPELINE.md`.

### Phase 20: Output management and user controls
- Status: Completed, visually reviewed, owner-approved and checkpointed at `ea4cae4ae31f34d14f7d154df87cbc21c0a55d70` on `origin/main`.
- Objective: Provide a polished, local single-page interface for generation, session recovery, Reel review, supported regeneration, output history and gated export.
- Deliverables: React/TypeScript/Vite frontend; loopback-only standard-library Python HTTP API; real pipeline sessions, preferences, owner review events, revision lineage, media playback and server-enforced production export gates. See `LOCAL_WEB_APPLICATION.md`.
- Validation: Two real 1080x1920 MP4s loaded in Edge; saved-only generation completed with zero provider requests; supported music-only regeneration reused the silent MP4. Synthetic browser checks exercised approval, rejection and preference persistence. The refined UI uses installed editorial/system fonts, region-specific pink glow, continuous ambient motion, smooth controls and a centered reload overlay; reduced-motion behavior and mobile layouts were checked. Final regression results are in `docs/PROGRESS.md`.
- Limits: Only music recommendation regeneration is executable in the UI; other component actions explain their blocker. Cancellation is not implemented. Evaluation backgrounds remain production-ineligible; named song availability and rights remain unverified. Phase 23 subsequently verified fresh UI generation across four independent website-started sessions; broader ongoing quality and operation remain untested.
- Dependencies: Phase 19.
- Acceptance: Outputs are traceable and safely managed.

### Phase 21: Automatic daily scheduling
- Status: Completed, technically validated, owner-approved for development, and checkpointed at `a296ecdf4119dba97ef16472d017690d4d9726f9` on `origin/main`. The recurring task is disabled and no daily time is configured; only the owner can activate it.
- Objective: Schedule local daily generation.
- Deliverables: Persistent local schedule configuration and occurrence ledger, user-scoped Windows Task Scheduler commands, headless CLI, UI controls, offline test mode, bounded missed-run and retry policy, and a shared SQLite pipeline lock. See `AUTOMATIC_SCHEDULING.md`.
- Dependencies: Reliable Phase 19 pipeline.
- Acceptance: A native Task Scheduler status-only timer fired successfully, and a one-time offline pipeline execution completed. The daily-generation timer remains untested while connected to AC; the task deliberately waits for AC power and owner activation before registration.

### Phase 22: Reliability and resource optimization
- Status (2026-12-27): Completed, validated and owner-approved; checkpointed at `fac7c1d23295d9cf102b962e22d5cd035a0fb236` on `origin/main`. Phase 21 is checkpointed at `a296ecdf`.
- Objective: Improve recovery and resource use without weakening quality, cost, rights or production gates.
- Deliverables: Read-only health, storage, budget and recovery diagnostics; a 256 MiB safety floor; protected confirmed cleanup of aged recognized temp files under fixed roots; rotated redacted stage logs; SQLite backup and isolated restore; within-GOP and cross-GOP static-photo checks; repeated offline benchmarks and a private reliability report.
- Dependencies: Full pipeline.
- Evidence: Three matched repetitions per background mode and three saved-only pipeline runs are recorded in `RELIABILITY_AND_PERFORMANCE.md`, including wall, process-tree CPU, sampled peak working set, stage durations, artifact and temp sizes. All three modes passed. No before/after speedup is claimed because the historical workload differs. Cross-GOP structural sampling detects controlled slow motion while suppressing high-detail encoding variation. Safe resume, cleanup, budget, provider-fault, backup and operational cases have regression coverage. All 465 native tests passed across bounded groups, with Ruff lint/format and diff check passing.
- Remaining limits: The one-time AC/offline scheduled trigger was later run and its temporary task removed; recurring generation remains disabled. The historical unmatched orphan remains unchanged; the single cross-GOP fixture passed separately after a combined test invocation received `KeyboardInterrupt`; process telemetry is sampled and may miss short-lived subprocess peaks. Phase 22 is checkpointed at `fac7c1d23295d9cf102b962e22d5cd035a0fb236`.

## Stage 7 — Final Validation and Improvement

### Phase 23: Comprehensive system testing
- Status (2026-12-27): Completed for development and checkpointed at `d677f0adf9f89910c1c7981c897d7f5d8a9339b6`. Four independent normal website-started fresh sessions generated 36 English, Hindi and Hinglish candidates; eight packages were selected. The latest session selected one Hindi and one Hinglish Reel. Local song identities, originality history and transformation lineage are exposed in the package API. Six controlled correction cases are recorded; production background replacement remains blocked. The AC-only one-time offline schedule test completed naturally with zero provider calls and the temporary task was removed; recurring automation remains disabled. Final bounded native regression passed 490 tests; Ruff, Biome, TypeScript, Vite and diff checks passed. The latest selected MP4s passed FFprobe and full decode at 1080×1920.
- Deliverables: Prioritized issue register; fresh-generation pilots; actual encoded Reel gallery; correction case evidence; actionable per-asset background review; operational validation plan and explicit unresolved gates.
- Dependencies: Phases 19–22.
- Acceptance: Native and frontend validation passes; owner reviews actual creative outputs; rights, production eligibility and long-run limits remain explicit. Passing development checks do not establish production readiness.
- Remaining limits: Production background rights/owner authorization, music availability/rights, genuine owner feedback, broader research/quality calibration and real 14-day operation remain open. Development completion does not establish production readiness. Phase 24 is completed below.

### Phase 24: Performance feedback and continuous improvement
- Status (2026-12-27): Completed for development, owner-approved, and checkpointed on `origin/main`. No genuine owner ratings are present in the Phase 24 store, so real-world personalization effectiveness remains unverified.
- Objective: Learn conservatively from genuine local owner feedback without weakening originality, diversity, safety, or eligibility.
- Deliverables: Revision-bound feedback, safe import, reversible preference memory, explainable pipeline influence, UI feedback controls, owner guide, readiness checklist, issue register, and a 14-day manual trial plan.
- Dependencies: Phase 23.
- Validation: The native suite collected 500 tests and bounded groups covered the complete suite; the feedback/webapp/video group passed 36 tests with installed FFmpeg/FFprobe. Ruff lint/format, frontend Biome, TypeScript, Vite build, `git diff --check`, and Git privacy checks passed. No additional expenditure occurred.
- Expenditure: ₹0 additional expenditure.
- Remaining limits: Real feedback effectiveness and 14-day operations remain untested; background/music authorization, current-trend relevance, semantic vision, and some regeneration actions remain open. Recurring generation and publication stay disabled.

### Phase 23 final checkpoint (supersedes earlier in-progress wording)

Phase 23 was conditionally completed for development and pushed as
`d677f0adf9f89910c1c7981c897d7f5d8a9339b6` to `origin/main`. Six controlled correction cases and
the one-time AC/offline scheduler test were completed; recurring scheduling remains disabled.
All 490 native tests and the recorded Python/frontend checks passed. Production readiness is not
claimed. See `PHASE23_VALIDATION.md` and `PHASE23_ISSUE_REGISTER.md`.

### Phase 15 latest implementation status (2026-12-24)

The identifiable-track implementation and private review gallery are ready for owner review. The
local Apple India Store cache contains 247 parsed identity records, of which 49 have separate
ReelStudio editorial fit tags. Fifteen primary evaluations (5 English, 5 Roman Hindi, 5 Hinglish)
each have three named options, paired with seven muted local video previews and eight photos from
existing evaluation-only backgrounds. No audio, artwork, lyrics, current trend claim, Instagram
availability claim or rights guarantee is present. Full native regression passed 342 tests in
67.33s; Ruff lint, 154-file formatting, `git diff --check` and Git-ignore checks passed. Phase 15
is owner-approved for development and authorized for its checkpoint. Phase 16 was subsequently
completed and owner-approved; its checkpoint is described in the latest Phase 16 handover. Phase 17
is now authorized and in progress.


### Phase 14 status update (2026-12-24)

Phase 14 is conditionally complete for development. Reference-link resolution and owner-curated watchlist checks are documented. Research-quality and production gates remain open; this does not assert reliable trend identification. Phase 15 is authorized.
Phase 14 final focused update (2026-12-24): production text now separates language, script and presentation and requires Latin script for English, Roman Hindi and Hinglish. The owner-curated 9-account Meta pass used nine requests; eight were accessible, all eight sampled items were unrelated, and one account failed with Graph 110/subcode 2207013. Six of eight timestamps were within 30 days; caption evidence did not establish the intended language coverage. Development functionality passed 318 native tests with FFmpeg/FFprobe, Ruff lint/format and diff checks. Research-quality acceptance remains unmet. Phase 14 is conditionally complete for development and checkpointed at `f6918f2`; Phase 15 is authorized and implemented, pending owner creative review.
