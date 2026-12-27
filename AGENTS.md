# ReelStudio Development Instructions

## Superseding Phase 23/24 handover (2026-12-27)

Phase 23 was conditionally completed for development and is checkpointed at
`d677f0adf9f89910c1c7981c897d7f5d8a9339b6` on `origin/main`. The six-case local correction
benchmark and one-time AC/offline scheduler validation are complete; recurring scheduling remains
disabled. Its native regression passed 490 tests and Python/frontend checks passed. Phase 24 is
approved for development completion and checkpointed on `origin/main`. Exact-revision feedback, Phase 23
ratings import, reversible preference memory, conservative soft influence, existing-card/Settings
controls, startup script, owner guide, final readiness checklist, issue register, and 14-day manual
trial plan are in place. No genuine Phase 24 owner ratings are present; synthetic evidence uses
isolated test databases. No provider calls, downloads, or audio retrieval are part of Phase 24.
All 25 planned phases are complete for development, with phase-specific limitations preserved.
Production media/song rights, full component regeneration, current research quality, real feedback
effectiveness, and a real 14-day run remain open. Do not activate recurring scheduling or publish
content. See `docs/PHASE24_FEEDBACK_PERSONALIZATION.md` and `docs/FINAL_READINESS_CHECKLIST.md`.
Current Phase 24 validation collected 500 native tests and covered them in bounded groups; the
feedback/webapp/video group passed 36 tests using installed FFmpeg/FFprobe. Ruff lint/format,
frontend Biome/typecheck/build, and `git diff --check` passed. Private report and screenshots are
under `references/reports/phase24-review/` and remain Git-ignored.

The later handover above supersedes stale status text in historical phase notes below. Preserve
`UI_assets/` without inspection or modification.

## Current Phase 23 handover (2026-12-27)

Phase 22 is completed, approved and pushed to `origin/main` at
`fac7c1d23295d9cf102b962e22d5cd035a0fb236`. The owner conditionally approved Phase 23 for
development completion and authorized its checkpoint. Phase 24 is authorized after that checkpoint;
keep its changes uncommitted/unpushed pending owner review. The owner approved the current text size
and placement; preserve it. Four independent normal website-started fresh sessions generated 36
candidates across English, Hindi and Hinglish; eight evaluation packages were selected. The latest
session selected one Hindi and one Hinglish Reel. Both expose named local song options and a local
originality pass over 12 comparisons with zero similarity signals; this is not proof of global
uniqueness. Source and derived-render hashes and treatment lineage are available through the current
API. The AC-only one-time offline test fired naturally and completed with nine saved evaluation
candidates, three renders, two selections and zero provider calls. Its exact temporary task was
removed; recurring scheduling remains disabled. The private downloaded-asset review has 22 assets.
Latest actual videos and blank candidate/revision-keyed rating controls are in
`references/reports/phase23-review/index.html`. All packages remain evaluation-only; per-asset
rights/owner approval, some correction benchmark cases, and a real multi-day run remain open. See
The final native regression passed 490 tests in bounded groups; Ruff lint/format, Biome lint,
TypeScript, Vite production build and `git diff --check` passed. Latest selected MP4s passed
FFprobe and full decode at 1080×1920. See `docs/PHASE23_VALIDATION.md`. Phase 24 may begin after
the Phase 23 checkpoint; recurring generation remains disabled.
## Current Phase 20/21 handover (2026-12-26)

Phase 20 is owner-approved and checkpointed at `ea4cae4ae31f34d14f7d154df87cbc21c0a55d70` on
`origin/main`. Phase 21 is owner-approved for development completion and authorized for its GitHub
checkpoint. Recurring scheduling is disabled and no execution
time is configured. Normal scheduled runs use fresh content generation and the existing pipeline;
only the explicit offline test flag permits saved-candidate reuse. The one-time Task Scheduler test
uses evaluation artifacts and zero provider requests. See `docs/AUTOMATIC_SCHEDULING.md` for
commands, current Windows test evidence and limitations. The Phase 23 handover above supersedes
this historical status; Phase 23 is active and Phase 24 has not started.

## Superseding Phase 20/21 handover (2026-12-26)

Phase 19 is completed for development, approved and pushed to `origin/main` at `bff4652`.
Phase 20's local React/TypeScript/Vite single-page UI and loopback Python API are implemented,
visually reviewed and owner-approved for development completion. The app uses installed Book Antiqua/Segoe UI
system fonts, stronger region-specific pink/lavender glows, responsive button/card transitions, a
centered branded reload overlay and restrained continuously moving ambient accents. Reduced-motion
preferences disable the movement. The owner authorized committing and pushing Phase 20 before
implementing Phase 21. Phase 21 scheduling is authorized for development; recurring generation
must remain disabled until the owner explicitly activates it. Read `docs/LOCAL_WEB_APPLICATION.md`
for exact commands, supported controls, security boundaries and limitations.

The server uses the existing pipeline and ignored SQLite database. Browser review confirmed a
saved-only run resumed into three rendered and two selected evaluation packages with zero provider
requests, actual 1080x1920 MP4 playback, responsive desktop/mobile layouts, saved-only music
regeneration with silent MP4 reuse, and synthetic approval/rejection and preference persistence
in a disposable database. No real owner decision was recorded by the synthetic checks. The server
must be launched with access to the already installed FFmpeg/FFprobe when rendering is needed;
the first sandboxed launch could not access the WinGet binary, while direct/native access succeeded.
Do not claim production readiness: only music regeneration is implemented, other regeneration
actions remain blocked, cancellation and publication are absent, evaluation media remains
production-gated, named-song rights/availability remain unverified, and UI generation has not yet
demonstrated fresh content independently from saved evaluation candidates. Phase 21 is required to
use fresh live generation for normal scheduled runs, while an explicitly selected offline test mode
may reuse saved evaluation candidates. Exact validation and Git privacy evidence is in
`docs/PROGRESS.md`.

Read this file and the applicable project documentation before changing code. The project documentation is the source of truth for prior decisions; inspect Git status and recent history first. Do not recreate the project, replace working implementations, discard architecture, overwrite unrelated work, or claim a phase is complete merely because code exists.

## Project vision

ReelStudio is a local-first system intended to create two original, premium Instagram Reels each day. Creative areas include romance, heartbreak, emotional and relatable situations, humour, friendship, motivation, life experiences, nostalgia, Shayari and other relevant categories. English, Hindi and Roman-script Hinglish are supported. The long-term system should combine persistent creative knowledge, permitted current trend research, original writing, suitable licensed backgrounds, intentional visual direction, premium rendering, quality and originality checks, diversity, candidate ranking and continuous improvement. Its motto is **Learn from references. Discover what's trending. Create something original.**

Learn generalized creative patterns from references; never copy their quotes, media, creator identities, watermarks, branding or distinctive designs. The references are private and must not be uploaded externally without the user's explicit approval.

## Approved phase status

As of 2026-12-14, the project owner has reviewed and approved Phase 2A (reference collection and technical analysis) and
Phase 2B (automated semantic reference analysis). Final evidence: 121 reference files (50 image files, including one
exact duplicate, and 71 videos), 120 unique references (49 unique images and 71 videos), 100% technical and semantic
coverage, 1,418 semantic observations, 184 evidence-backed creative
relationships, 74 passing tests, Gemini semantic analysis, and zero reported financial expenditure. Preserve the private
semantic records in the ignored local SQLite database for Phase 3.

Phase 3 — Creative Knowledge Base was completed, validated and approved by the project owner on 2026-12-14. Its
implementation is checkpointed separately. Phase 4 — Premium Typography Engine was reviewed and approved on
2026-12-16, then committed and pushed to the existing `main` branch. Its 24-composition gallery and validation record
remain in ignored local reports.

Stage 1 Foundation (Phases 0–3) is complete and approved. Phase 4 — Premium Typography Engine was approved on
2026-12-16. Phase 5 — Static Background Renderer was approved on 2026-12-17 and is checkpointed on `main`. Phase 6 —
Moving Background Renderer was approved on 2026-12-18 after review of its 15-Reel gallery and checkpointed on `main` at
`2973e64`. Phase 7 - Intelligent Visual Composition - was completed, validated and approved by the owner on 2026-12-18. Phase 8 - Renderer Refinement, Optimization and Benchmarking - was completed, validated and approved by the owner on 2026-12-21. Stage 2 Premium Video Rendering is complete; Phases 9-17 are completed for development and owner-approved with their respective documented limitations. Phase 11 Background Discovery was completed, validated and owner-approved on 2026-12-23 after the owner accepted a reduced visual evaluation of 10 videos and two Openverse photos. Pixabay full-resolution photo access remains pending, Openverse anonymous quotas constrain additional searches, and Pexels integration depends on API key availability. Provider access does not authorize unattended searching. Each asset still requires local acceptance and applicable rights review before production use. Phase 12 is complete and technically validated following owner-authorized final refinement; the revised gallery is not represented as personally reviewed. Phase 13 Instagram-First Creative Signal Collection was conditionally approved for development completion on 2026-12-23. The owner-verified long-lived token passed both a minimal native request and the full-field provider request. The bounded niche run reached four accounts; 24 new records were saved and all were caption-classified unrelated. Current store: 98 unique Meta records (45 possible, 51 unrelated, two tag-only); 16 relevant records in the last 30 days remain concentrated in two creators. The native regression passed 275 tests. No media or AI inference was used; additional expenditure was $0. Research relevance, creator diversity, multilingual coverage and production/compliance gates remain unresolved. Phase 14 is conditionally complete for development as of 2026-12-24. A capped Tavily pilot completed four successful basic searches (19 unique URLs, 13 domains); all results lack publication dates, and no verified direct creator leads or Hinglish result evidence were found. Research-quality acceptance remains unmet.

Phase 4 uses `src/reelstudio/typography`, installed local Edge, Playwright, and five OFL-licensed font families with
retained notices and provenance. Verified features include English, Hindi, Hinglish and mixed scripts, explicit
font-size preservation, fixed/shrink/opt-in grow fitting, flexible alignment and position, rich text, multi-block
layouts, measured bounds, safe areas and transparent RGBA overlays. The 24-example final gallery passed layout
validation; 113 tests passed. Keep all generated galleries, previews, actual specs, reports and benchmarks ignored.

Phase 5 is a local, zero-cost photo renderer using existing Pillow/NumPy, Edge/Playwright and FFmpeg/FFprobe. Private
reference crops may be used only for clearly labeled internal evaluation; they are not production-licensed backgrounds.
Do not add provider calls, automatic asset discovery, AI subject detection, Phase 7 composition selection, or unnecessary
dependencies. Implement only explicitly specified static or subtle photo-only motion, then composite typography as a
stationary independent layer. The implementation also has a private 15-source creative-review gallery at
`references/reports/static-renderer-gallery/creative-review/`, containing unique licensed evaluation photos, varied
everyday scenes, original Phase 4 text overlays, background-only previews and separate technical comparisons. All 15
videos and typography overlays passed their render/decode/safe-area checks without crop upscaling; the owner approved the
gallery on 2026-12-17. Phase 6 was approved on 2026-12-18 after its 15-Reel gallery review; evaluation media and reports
remain ignored. Phase 7 was approved on 2026-12-18 after manual review of 15 primary Reels and four matched comparisons; all 19 passed FFprobe and full decode, and 149 tests passed. Phase 8 was approved on 2026-12-21 after the owner reviewed its revised gallery; its 15 primary Reels and supplemental V07 passed FFprobe/full decode, 45 encoded frames were checked at mobile size, 154 tests passed, and V07 reached 4.503:1 in sampled frames. Phase 9 was owner-approved on 2026-12-21. Its evaluation used synthetic tasks/image and a specifically authorized dimension-only aggregate of Creative Knowledge Base diversity; no private media, exact trait values, reference text, IDs or evidence were transmitted. The final regression passed 167 tests; Ruff lint, formatting (101 files) and `git diff --check` passed. Private reports remain ignored.

Phase 10 was completed, validated and owner-approved on 2026-12-22. Prompt v4 generated 12 candidates, four each in English, Hindi and Hinglish. The owner approved the creative direction. Final language validation accepts 11/12 and rejects one English-only humor candidate labelled Hinglish. Review of nine stored Hinglish-labelled candidates also rejected one English-only v2 candidate; seven others passed. The full 54-candidate evaluation was not run. Full native Windows regression passed 193 tests in 65.32 seconds including FFmpeg/FFprobe integration; Ruff lint, formatting and `git diff --check` passed.

Prompt v4 uses a concept-first structured workflow and selects at most four relevant owner-approved calibration examples by language, theme and format. All saved candidates are locally checked against all examples; 36 records were checked and none exceeded the close-match rejection threshold. Reference grounding inspects local visible-text shape and supplies only coarse structural labels and unique-reference support counts (minimum three); reference IDs, source text, evidence and media are not sent. Category-specific structures are used only where supported; otherwise guidance is explicitly language-level. Optional manually curated format/topic/trend-note inputs are supported, but no automatic trend research or current-trend claim is implemented.

Local Gemini caps remain 16 reservations and 20,000 estimated-input-plus-output-reservation tokens per midnight-Pacific quota day. Current ledger: 11 reservations (9 successful, 2 failed), 7,292 provider-reported input and 3,792 output; 9,432 estimated input + 5,024 reserved/reported output = 14,456 counted and 5,544 tokens/five request slots remaining. One confirmed pre-inference denial was reconciled; HTTP 503 reservations remain counted. No Google account quota is visible here. No paid billing was enabled and reported additional expenditure is $0. Phase 11's user-approved reduced evaluation includes 10 videos and two Openverse photos. Pixabay full-resolution photo access remains pending, Openverse anonymous limits constrain additional searches, and Pexels use depends on key availability. Searches are user-invoked, sequential and cached; no private reference material is sent to discovery providers. Provider access does not authorize unattended searching, and per-asset local acceptance and license/third-party-rights review remain production gates.

## Historical Phase 14 handover (updated status supersedes this section)

**Superseded status update (2026-12-24):** Phase 14 is conditionally complete for development and
checkpointed at `f6918f2` on `origin/main`. Phase 15 is authorized and implemented for owner
creative review. Its private review page is
`references/reports/music-recommendation/phase15-review/index.html`. It uses local heuristics and
saved candidate/brief inputs; no track provider is configured, and no audio is retrieved or
embedded. Verified track, current popularity, Instagram availability and rights remain unknown.
The local KB inspection found zero music/audio profiles among its 16 aggregate profiles. Do not
commit/push Phase 15 until the owner approves the gallery, and do not begin Phase 16.

Phase 14 is explicitly authorized and remains in progress; Phase 15 is not authorized. The owner configured the free-tier Tavily key locally. Four capped basic searches completed: 20 rows, 19 unique URLs across 13 domains, eight query-only records and 11 heuristic possibilities pending source review. All 19 lack publication dates; no direct creator lead or Hinglish-language result was verified, and only a few evergreen briefs were available. The research-quality acceptance gate is unmet. Trend analysis emits no current Tavily signal from undated evidence, and irrelevant general RSS titles are filtered out. Meta-derived trend and engagement analysis remains disabled pending provider-specific permission. Four successful credits count against the local daily cap; one confirmed pre-HTTP Windows socket denial was reconciled to zero. No paid billing was enabled; additional expenditure is $0 reported. The private report is `references/reports/internet-research/phase14-review/index.html`. The final native Windows regression passed 304 tests in 87.64 seconds with installed FFmpeg/FFprobe. Ruff checks passed. Do not commit/push or begin Phase 15 before owner review/approval.

## Architecture and constraints

- Preserve the existing Python `src` package, Typer CLI, configuration, SQLite/local-first approach and established module boundaries. Review `docs/ARCHITECTURE.md` and `docs/DECISIONS.md` before architectural changes.
- Preserve the seven-stage, 25-phase roadmap. Implement only the explicitly authorized current phase and its prerequisites. Do not begin a later phase without explicit user approval.
- Target Windows ARM64, Python 3.12, about 16 GB RAM, and existing FFmpeg/FFprobe capabilities. Keep CPU, memory and storage bounded; do not assume GPU support.
- Keep software and services zero-cost. No paid APIs, subscriptions, dedicated server, large model downloads, custom training or unnecessary dependencies. Reuse installed dependencies and justify any addition, including Windows ARM64 compatibility.
- Keep reference assets, URLs, extracted frames, contact sheets, thumbnails, raw OCR, private annotations, actual analysis records, private knowledge databases/reports, credentials, secrets, personal information and machine-specific paths out of public Git. Use synthetic fixtures for public tests and examples. Check `.gitignore` and `git check-ignore` for sensitive artifacts before any commit.
- Do not add production rendering, content generation, background downloading, live trend research, music recommendations, ranking, scheduling or Instagram integration outside their roadmap phases.

## Development workflow

1. Inspect `git status`, recent commits, documentation, configuration, dependencies, tests and existing implementation before edits.
2. Verify acceptance criteria and prerequisite phase evidence. For the Phase 2 to Phase 3 gate, distinguish technical measurements from semantic creative understanding. If substantial prerequisite work remains, do not implement dependent Phase 3 features; report the evidence and blocker clearly.
3. Make focused, maintainable changes consistent with existing conventions. Add type hints, validation, error handling, provenance and confidence where relevant. Avoid unnecessary dependencies and unrelated restructuring.
4. Do not run tests, lint or format checks unless the user or task explicitly asks for verification. When asked, report exact commands and actual outcomes. Never invent successful results, benchmark numbers, analysis coverage or functionality.
5. Update relevant documentation after implementation. Record architectural decisions and known limitations. Do not mark future phases complete or claim approval on the user's behalf.
6. Preserve user changes. Do not commit or push phase work until the user has reviewed and approved it. Never force-push.

## Human assistance

When a task needs manual judgment, authentication, system permission, manual installation, API registration, credentials or another user action, present:

**MANUAL ACTION REQUIRED**

- Task:
- Reason:
- Exact step-by-step instructions:
- Official download or registration link, if applicable:
- Expected outcome:
- Verification method:
- Dependent tasks:

Wait for confirmation before dependent work. Continue independent work. Do not repeatedly retry blocked actions, invent inferior workarounds, or claim unverified success. Never ask the user to paste credentials into source code or logs.

## Quality, privacy and reporting

- Favor original, intentional, flexible creative output over generic templates. Use evidence-backed patterns, preserve uncertainty and provenance, and do not treat correlation as proof of effectiveness.
- Use authorized media and retain provenance. Fail closed when licensing, access or cost is uncertain. Never upload private reference media without explicit informed approval.
- Keep logs and reports free of secrets and private reference content unless they are local-only and explicitly intended for that data.
- Be transparent about partial analysis, failures, unsupported inputs, limitations, resource use and blockers. Do not fabricate implementation, testing, linting, formatting, security or benchmark results.
- Keep Git changes reviewable; inspect the final diff and working tree. Do not commit or push until the user approves the completed phase.

## Phase 3 boundary

Phase 3 is the persistent, extensible, queryable Creative Knowledge Base: generalized profiles, relationships, retrieval, incremental learning, evidence, confidence and local reporting. It depends on meaningful Phase 2 observations, not merely resolution, duration, brightness or colour statistics. Phase 3 was approved and checkpointed on 2026-12-14. Phases 4-8 are completed, approved and checkpointed. Keep all actual reference-derived records private; free-tier Gemini inputs may be used to improve Google products. Phases 9-11 are completed, validated and owner-approved. Phase 11 has documented provider-access and per-asset production-use limitations. Phase 12 is complete and technically validated; the revised gallery is not represented as personally reviewed. Phase 13 is conditionally completed for development, with owner acceptance of its documented research-quality limitations. Phase 14 is conditionally complete for development as of 2026-12-24. Preserve its boundary: do not start Phase 15. First address creator diversity, multilingual coverage and relevance through a carefully bounded Tavily pilot, watchlist refinement and evidence-aware trend memory.

Phase 2B is an authorized corrective subphase before Phase 3 and does not alter the seven-stage, 25-phase roadmap. It may add automated semantic analysis for local reference images and representative video frames. Cloud providers must remain opt-in for each run and must never receive private media until the user explicitly approves transmission. Pilot review is a hard gate before processing the full collection. Local models must not be downloaded without the user's approval.

Phase 9 AI integration uses only models currently verified for free-tier inference. Keep the model registry dated, local daily budgets conservative, and API credentials in ignored local environment files. For completed Phase 10, only coarse writing-structure labels and unique-reference support counts derived locally may enter prompts; never include source text, IDs, evidence, source associations or media. Owner-approved calibration examples are configurable, selected by language/theme/format, and checked locally for close reuse. Optional manually curated research context is not evidence of a current trend. Phase 11 uses Pixabay and Openverse for public query metadata and individually downloaded media; preserve provenance and attribution, respect response caching and provider limits, enforce configured size and crop gates, and retain private candidate/library data outside Git. Provider titles and tags are weak metadata, not reliable semantic understanding. The owner accepted a reduced gallery evaluation of 10 videos and two photos, and Phase 11 is approved with outstanding provider and per-asset use limitations documented. Phase 12 is complete and technically validated following owner-authorized final refinement; the revised gallery is not represented as personally reviewed.

Current handover (2026-12-23): Phases 11-13 are conditionally completed and validated for development. Phase 14 is authorized and remains in progress. The Tavily adapter, capped ledger/cache, conservative public-source filtering, non-Meta signal analysis, linked SQLite memory, recommendation fallback and private report are implemented. Four successful basic searches returned 20 rows (19 unique URLs across 13 domains); eight were query-only, 11 remain heuristic possibilities pending source review, all 19 lack publication dates, and no direct creator lead was verified. No fresh trend, creator-diversity or Hinglish improvement is established. One sandbox-denied socket attempt was classified as pre-HTTP and its unused local reservation reconciled; four successful credits are counted against today's cap. Meta-derived trend/performance analysis stays disabled pending provider-specific permission. Do not begin Phase 15.

Phase 12 validation: nine autonomous multilingual MP4s passed FFprobe and full decode; final sampled contrast ranged from 4.546:1 to 18.174:1. The native regression passed 242 tests; Ruff lint and formatting (128 files), `git diff --check` and Git privacy checks passed. The private gallery is Git-ignored. The owner authorized completion without claiming personal review of the revised outputs.

Phase 13 handover: `research/meta.py` uses read-only Business Discovery, bounded manual requests, local persistence and captions-only heuristics. The prior successful pilot (`d80a850f-f847-477f-84ec-a17da29b31d2`) received 65 records, saved 44 unique records and found 34 possible matches across four accessible accounts under 12 requests. Run `579c16ab-5c59-46aa-8150-d628d37eaf3d` reached four accounts, received 52 items, saved 24, skipped 28 and used 12 requests; all 24 new captions were classified unrelated. The 98-record active store has 45 possible, 51 unrelated and two tag-only. Current caption heuristics: 10 Devanagari, one Roman-Hindi marker, seven English-like but unverified, 27 mixed-script but unverified; category totals remain poetry-heavy. The two new humour/work-life candidates were API-accessible but yielded no substantive caption matches. Reference provenance supplied no handles. No media or AI processing occurred. SQLite secure-delete and compaction after expiry are enabled, but encryption and timed/offline cleanup are not. Token type/scopes/expiry and production/DPA access remain unresolved. Tavily was not integrated at the Phase 13 checkpoint. The owner conditionally approved Phase 13 completion for development despite the relevance/diversity limitation. Phase 14 is now authorized and in progress.

For full project requirements and the current handover, read `README.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/PROGRESS.md`, `docs/STYLE_GUIDE.md`, `docs/ENVIRONMENT.md`, `docs/DECISIONS.md`, `docs/FEASIBILITY.md`, `docs/AUTOMATIC_INTERNET_RESEARCH.md` and `.github/copilot-instructions.md`.

Phase 13 conditional completion record (2026-12-23): the owner-approved development status is recorded in `docs/PROGRESS.md`, `docs/AUTOMATIC_INTERNET_RESEARCH.md` and ADR-036. Evidence includes a successful minimal and full-provider Meta request using the owner-verified long-lived token and 275 passing native regression tests. The latest 12-request niche run reached four accounts, saved 24 new unique records and found zero new relevant captions; recent relevant evidence remains concentrated in two creators. Do not describe this as sufficient research quality or production authorization. Phase 14 is now explicitly authorized; prioritize creator diversity, multilingual coverage and relevance through Tavily evaluation and watchlist refinement. Preserve Meta data/privacy constraints and all production gates.

Phase 14 final quality refinement (2026-12-24): the planner now separates eight research purposes, keeps query-language hints separate from creator tags, and records versioned aggregate query-quality feedback. The relevance classifier rejects generic quote lists, SEO/marketing, creator tools, unrelated platform-feature news and Instagram post pages as independent evidence. Repeated sizable zero-relevance watchlist samples are downranked but not excluded. Eight live basic searches were completed today (12 local ledger credits this month); the daily/monthly local caps are 10/300. One direct public profile lead passed a single Business Discovery accessibility check; creator suitability remains unverified. Across 57 unique Tavily records, the final report has zero source-reviewed relevant observations, zero publisher-verified dates and zero supported trend signals. Fifteen distinct briefs cover English (4), Hindi (6), Hinglish (5) and nine categories. They use historical visual traits from 16 local KB profiles, but zero exact topic/language profile matches; the KB is sparse and weighted toward English quote/poetry and serif traits. No private reference or Meta data was sent to Tavily. External publisher pages could not be opened in this execution context. Phase 14 quality acceptance remains unmet; do not mark complete, commit/push, or start Phase 15 before owner review.

Final validation on 2026-12-24 passed 311 native Windows tests in 71.06 seconds with existing FFmpeg/FFprobe. Ruff lint passed; 118 files passed Ruff formatting check; `git diff --check` passed with only standard line-ending notices. Git privacy checks found no tracked ignored files. The private Phase 14 report remains ignored. Phase 14 is still in progress pending owner review.


Latest Phase 14 creator-discovery update (2026-12-24): 71 reference videos and 49 unique reference images were inspected locally. Five stored frames per video and English Windows OCR produced no reliable video @handle; this is sparse and language-limited evidence, not proof that watermarks are absent. One image visibly credits `@archiewrites_`; the mark may identify an artist or reposter. One bounded Meta request returned Graph error 110/subcode 2207013; profile/access/current activity/creative fit remain unverified. No reference-grounded account qualifies. A private gallery is linked from the Phase 14 report. Reference term retrieval now normalizes supported language/category variants and intersects source IDs for joint counts. Phase 14's quality gate remains unmet. No Phase 15, commit or push.


Phase 14 original-link update (2026-12-24): all 71 video source URLs are unique and mapped to reference IDs. Nine language-labelled links (3 English, 3 Hindi, 3 Hinglish) were inaccessible through the available public reader; this does not prove Instagram-side unavailability. The private `reference-link-mapping.html` offers local previews, source links and JSON export; `reel research watchlist import-reference-mappings <file>` validates and imports owner-reviewed publisher mappings while keeping original authorship/current activity/API access separate. No creator was recovered by the automated link pass. Phase 14 remains pending owner review/conditional completion decision; Phase 15 is not authorized.

Final Phase 14 link-mapping validation: 316 native Windows tests passed; Ruff lint and formatting passed (146 files); `git diff --check` passed. Private reports, galleries, databases and credentials remain Git-ignored. Owner mapping or conditional completion approval is still required before Phase 14 can be finalized.
## Production language contract

New production Reel text supports English, Hindi as Roman Hindi, and Hinglish. All output uses Latin-script letters (`script=Latin`); Hindi is recorded as `language=Hindi`, `presentation=Roman Hindi`. Hinglish must contain genuine Hindi and English lexical content. Reject Devanagari and Urdu-script output. Preserve source captions, reference text and historical evaluation records in their original scripts.
Phase 14 current validation (2026-12-24): owner-curated Meta pass checked 9 candidates, found 8 accessible accounts, and received eight single-item samples. All eight were locally unrelated; six dates were within 30 days, and intended language coverage was not established. The 318-test native suite passed with FFmpeg/FFprobe; Ruff lint/format and `git diff --check` passed. No cost was added. Keep Phase 14 pending the owner’s conditional-completion decision; do not commit/push or begin Phase 15 before approval.

## Historical Phase 19 refinement handover (superseded by Phase 20 handover above)

Phase 19 is refined and technically validated for owner review; it is not committed/pushed and
Phase 20 has not started. The 426-test native Windows regression and three explicit local
background-mode renders passed. A controlled layout-planning correction now lowers the renderer's
actual maximum size and fit floor, then reassesses the encoded output. A synthetic music mismatch
was replaced from the local named-track catalog without rerender; an unavailable production
background correction remains blocked. Keep the six-case benchmark, subjective creative review,
background authorization, music rights/availability, user approval/rejection controls and web UI
as open work. The saved-only session, corrected MP4 and mode artifacts/reports remain private and
Git-ignored. See `docs/END_TO_END_PIPELINE.md` for results and limitations.

## Latest phase handover (2026-12-24)

Phase 14 conditional development completion is checkpointed at `f6918f2` on `origin/main`. Phase 15 is completed and owner-approved; its checkpoint is `3089b07`. Phase 16 is completed and owner-approved for development; its checkpoint is `8f9c7f1`. Phase 17 Automated Quality Assessment is completed for development and owner-approved. Phase 18 was later finalized at `92b2fda` on `origin/main`; current Phase 19 status is recorded in the superseding handover below.

Phase 15 final verification (2026-12-24): 342 native Windows tests passed in 67.33 seconds with existing FFmpeg/FFprobe; Ruff lint, formatting, diff and privacy checks passed. The private gallery has 15 cases and 45 named options. Reported additional expenditure is $0.

## Phase 15 latest handover — identifiable-song refinement (2026-12-24)

The earlier Phase 15 mood-only handover is superseded. The local catalog now contains 247 parsed
Apple India Store identity records and 49 separate editorially curated suitability records. The
private review gallery has 15 cases (five English, five original Roman Hindi evaluation examples,
five Hinglish), 15/15 named-track primaries and 45 named options. It pairs each candidate with an
actual existing Phase 12 evaluation-only background (seven muted videos, eight photos) and shows
source/licensing provenance plus the unchanged evaluation-only limitation.

The deterministic offline engine considers emotional/category and editorial mood fit, background
atmosphere and motion, reading pace, soft language preference, energy, owner preference, metadata
freshness, recent recommendations/selections, and artist/mood diversity. Apple identity metadata
is separate from subjective editorial tags. No reference-derived music identities/preferences,
current popularity/trend evidence, Instagram availability or rights evidence exists. All songs
must be checked manually in the user's Instagram account/region and for intended use. The adapter
discards Apple preview/artwork data; no audio or lyrics are stored or embedded. Eleven successful
read-only Apple requests were made during this refinement; no Tavily/Gemini/Meta inference or paid
service was used. Additional expenditure is $0.

Final native Windows regression passed 342 tests in 67.33 seconds with installed FFmpeg/FFprobe;
Ruff lint passed, 154 files passed formatting checks, `git diff --check` passed, and `.env.local`,
SQLite databases, reports, briefs and evaluation media were verified Git-ignored. The owner approved
Phase 15 and authorized its commit/push. This older Phase 16 handover is superseded by the
completion record below. The Phase 17 status in this historical note is superseded by the final
owner-approved completion record at the end of this file.

Phase 16 handover (2026-12-24): owner approved development completion. It adds typed fingerprints,
hash-only local reference checks, layered heuristics, lifecycle memory and a 20-case private gallery
(12 synthetic fixtures and eight Phase 12 evaluation briefs). Twenty-nine focused tests and 371
full native tests passed with FFmpeg/FFprobe; Ruff and formatting passed. Its change set is the
authorized Phase 16 checkpoint. The Phase 17 status in this historical note is superseded by the
final completion record at the end of this file. Preserve Latin-script production text for English,
Roman Hindi and Hinglish.

Phase 16 checkpoint `8f9c7f1ad22f2ddc283020f391988aba53008666` is pushed to `origin/main`.
The pending Phase 17 and unavailable-FFmpeg statements in this earlier handover are superseded by
the final native validation and owner approval below. Quality checks keep creative quality,
technical validity and production eligibility separate. Do not begin Phase 18.


Superseding Phase 17 completion handover (2026-12-24): Phase 17 is completed for development and owner-approved. Its private gallery contains nine new current-language renders (three English, three Roman Hindi, three Hinglish), with all static/animated/moving modes, exact hash-verified candidate/brief/composition/manifest/encoded associations and three mobile frames per Reel. Eight controlled encoded cases matched their intended targeted check outcomes (8/8). Each Reel scored 80.6 with 71% assessment coverage and has an originality decision of `review_required`; two synthetic music-mismatch/duplicate-history fixtures incorrectly remain `pass`. The assessment uses five distributed frame samples, FFprobe/FFmpeg integrity checks, renderer-measured text bounds/safe-area/contrast/background metrics, Phase 16 local originality history, and Phase 15 persisted named music metadata. Native Windows regression passed 387 tests in 72.72 seconds; Ruff lint/format, diff and Git privacy checks passed. Missing-glyph detection, continuous readability, semantic/aesthetic assessment and rights clearance remain limited.

## Historical Phase 18 handover (superseded by the current Phase 18/19 handover below)

Phase 18 — Candidate Ranking, Intelligent Regeneration and Final Creative Selection — is
completed for development and checkpointed at `92b2fda`; Phase 19 later began under separate authorization. Its local
evidence-weighted selector, hard gates, pair-aware diversity and immutable revision corrections
are documented in `docs/CANDIDATE_RANKING_AND_REGENERATION.md`. The private gallery is
`references/reports/ranking-regeneration/phase18-review/index.html`.

The bounded evaluation pool combines nine Phase 17 rendered evaluation-only candidates (English,
Roman Hindi and Hinglish; static, animated and moving backgrounds) with nine saved Phase 10
candidates. In the latest session, rendered scores range 53.66–55.62 at 64% evidence coverage.
Selection chose a Hinglish romance case (55.62) and a Roman Hindi nostalgia case (55.44); both
remain `review_required` and production-ineligible. Two component fixes are
demonstrated: a synthetic clipped-text control was rerendered and passed linked typography,
safe-area and full-decode checks; a humor/music mismatch was corrected using the local catalog.
Background selection is blocked because no production-authorized alternative exists. This is not a
six-case benchmark, and subjective quality, true background suitability and audience response are
not established. Keep all evaluation content, media, databases, revisions and reports private and
Git-ignored. No API calls, downloads, new dependencies or expenditure were used. Final native test,
lint, format and privacy results are recorded in `docs/PROGRESS.md`. Do not commit or push before
owner approval; do not begin Phase 19.


## Phase 18 and Phase 19 current handover (2026-12-25)

Phase 18 is finalized for development at commit `92b2fda2837e17484f18028dc64a4003d292f6a7` on `origin/main`; its documented scoring, evidence, six-case correction-benchmark and production limitations remain. Phase 19 is implemented and pending owner review, uncommitted and unpushed. The fresh run used three sequential Gemini requests and produced nine candidates, two rejected, three rendered and two evaluation selections. A separate offline saved-candidate run used zero provider requests and produced two selections. See `docs/END_TO_END_PIPELINE.md` and the Phase 19 progress record. Final native validation passed 421 tests; Ruff, formatting, diff and Git privacy checks passed. Production still fails closed without owner-accepted authorized backgrounds; music availability/rights and broad aesthetic/originality evidence remain incomplete. Do not begin Phase 20.

## Superseding current handover (2026-12-27)

Phase 21 is completed and pushed to `origin/main` at
`a296ecdf4119dba97ef16472d017690d4d9726f9`; the recurring Task Scheduler task remains disabled.
Phase 22 implementation and validation are ready for owner review, still unapproved, uncommitted
and unpushed. Read `docs/RELIABILITY_AND_PERFORMANCE.md` and the private report for full evidence.
It now includes read-only health/storage/recovery, provider-budget snapshots, the 256 MiB safety
floor, fixed-root confirmed temp cleanup, redacted rotating logs, backup/restore, within/cross-GOP
static-photo validation, repeated offline benchmarks and operational fault coverage. All 465
collected native tests passed across bounded groups; the final slow-motion fixture passed separately
after combined invocations intermittently received `KeyboardInterrupt`. Ruff lint and format passed
for 162 source/test files. Frontend lint/typecheck/build passed earlier in the refinement. No
matched historical before/after speedup is claimed. One historical orphan remains uncertain and
untouched; one local session safely resumed saved-only. The machine was on battery, so the AC timer
test remains manual. No provider calls, new dependencies or additional expenditure occurred. Do not
commit/push Phase 22 or start Phase 23 before owner approval. Keep recurring live generation off.
