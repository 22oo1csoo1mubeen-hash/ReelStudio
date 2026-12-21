# ReelStudio Development Instructions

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
`2973e64`. Phase 7 - Intelligent Visual Composition - was completed, validated and approved by the owner on 2026-12-18. Phase 8 - Renderer Refinement, Optimization and Benchmarking - is completed and technically validated. Personal owner review of its revised gallery is not claimed. Stage 2 Premium Video Rendering is complete; 9 of 25 phases are complete (36%). Do not begin Phase 9.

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
remain ignored. Phase 7 was approved on 2026-12-18 after manual review of 15 primary Reels and four matched comparisons; all 19 passed FFprobe and full decode, and 149 tests passed. Phase 8 reuses those renderer boundaries and adds a unified request path, batched typography measurements, cached font data/coverage and midpoint covers. Final aesthetic updates include feathered contrast treatment, a softer selective shadow, a modest size increase for minimalist text and a soft font/background pairing score. Its 15 primary Reels and supplemental V07 passed FFprobe/full decode; 45 encoded frames were checked at mobile size, and 154 tests passed. V07 reached 4.503:1 in its sampled frames. Private galleries/reports remain ignored; revised-output personal owner review is not claimed. Rerun regression, Ruff and formatting after changes. Do not begin Phase 9 without explicit authorization.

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

Phase 3 is the persistent, extensible, queryable Creative Knowledge Base: generalized profiles, relationships, retrieval, incremental learning, evidence, confidence and local reporting. It depends on meaningful Phase 2 observations, not merely resolution, duration, brightness or colour statistics. Phase 3 was approved and checkpointed on 2026-12-14. Phases 4 and 5 are completed, approved and checkpointed. Keep all actual reference-derived records private. Phase 6 and Phase 7 are completed, approved and checkpointed. Phase 8 is completed and technically validated; personal owner review of revised output is not claimed. Do not begin Phase 9 without explicit authorization.

Phase 2B is an authorized corrective subphase before Phase 3 and does not alter the seven-stage, 25-phase roadmap. It may add automated semantic analysis for local reference images and representative video frames. Cloud providers must remain opt-in for each run and must never receive private media until the user explicitly approves transmission. Pilot review is a hard gate before processing the full collection. Local models must not be downloaded without the user's approval.

For full project requirements and the current handover, read `README.md`, `docs/PROJECT.md`, `docs/ARCHITECTURE.md`, `docs/ROADMAP.md`, `docs/PROGRESS.md`, `docs/STYLE_GUIDE.md`, `docs/ENVIRONMENT.md`, `docs/DECISIONS.md`, `docs/FEASIBILITY.md` and `.github/copilot-instructions.md`.
