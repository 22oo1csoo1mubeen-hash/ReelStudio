# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.

**Current work:** Phase 23 has conditional owner approval for development completion and is being checkpointed before Phase 24 work. Four independent normal website-started fresh sessions generated 36 candidates across English, Hindi and Hinglish; eight evaluation packages were selected. The latest selected pair is Hindi and Hinglish, with named local-catalog song options, local originality evidence, and verified source-to-render transformation lineage. Their H.264 videos passed native FFprobe and full decode at 1080×1920. Controlled fixtures cover all six regeneration pathways; production background replacement still fails closed. The AC-only offline scheduler test fired naturally, succeeded, and was removed; recurring scheduling remains disabled. The private latest-output gallery is `references/reports/phase23-review/index.html`; the consolidated background review contains 22 downloaded assets. All outputs remain evaluation-only pending individual review and applicable rights. Native regression passed 490 tests; Ruff, Biome, TypeScript, Vite build, and diff checks passed. Phase 24 is authorized for implementation after the Phase 23 checkpoint; recurring generation and Instagram publication remain disabled.

Phase 16 has an offline fingerprint/similarity engine, lifecycle-aware SQLite memory, CLI review
commands and a private 20-case gallery combining synthetic fixtures with eight saved Phase 12
evaluation briefs. Its comparisons are heuristic and do not establish copyright or global
uniqueness. The full native regression passed 371 tests with FFmpeg/FFprobe, and Ruff lint/format
checks passed. Phase 16 is approved for development completion. See
[Originality and diversity engine](docs/ORIGINALITY_AND_DIVERSITY_ENGINE.md).

Phase 17 refinement now has a fresh nine-Reel gallery (three English, three Roman Hindi and three
Hinglish) across static, animated and moving backgrounds. Each encoded output is linked to its
candidate, brief, composition, background and renderer manifest by validated hashes. Five-point
encoded frame checks, linked typography/contrast/safe-area evidence, Phase 16 local originality
history and persisted named music metadata are integrated. Eight encoded controls demonstrate
wrong-resolution, black, moving-freeze, invalid-container, clipped, tiny, low-contrast and oversized
text detection. Native Windows regression passed 387 tests in 72.72 seconds with existing
FFmpeg/FFprobe. Ruff lint, formatting, diff and Git privacy checks passed. The owner approved Phase
17 for development completion; its implementation is checkpointed on `origin/main`. All nine
examples score 80.6 with 71% assessment coverage, so the score currently does not differentiate
them. All nine originality decisions remain `review_required`; evaluation backgrounds remain
production-ineligible. Text defect fixtures use supplied bounds/colors rather than general OCR or
arbitrary encoded-pixel detection. Subjective creativity, missing-glyph detection, continuous
readability, music mismatch and duplicate-history behavior need further validation. See
[Quality assessment engine](docs/QUALITY_ASSESSMENT_ENGINE.md).

Phases 0-14 are completed for development, with Phase 13/14 research and production limits recorded. Phase 15's private review catalog contains 247 Apple India Store identity records and 49 locally editorially tagged tracks. It recommends exact titles and artists, but makes no popularity, Instagram availability, or rights claim. See [Phase 15 music guidance](docs/MUSIC_RECOMMENDATION_ENGINE.md).

The private reference collection contains 121 files (50 image files, one an exact duplicate, and 71 videos) representing 120 unique references (49 images and 71 videos), with 100% technical and semantic coverage, 1,418 observations and 184 creative relationships. Reported financial expenditure through Phase 3 was $0. Original multilingual content generation, end-to-end pipeline integration and the local scheduling implementation are available; comprehensive end-to-end validation remains Phase 23 work.

- Phase 12 adds local, explainable and autonomous creative direction from saved Phase 10 candidates, relevant aggregate Knowledge Base guidance and locally available evaluation assets. The nine-sample gallery has distinct backgrounds and covers static photos, subtle photo motion and moving footage, adaptive multilingual typography, measured placement and contrast. The final aesthetic refinement restored more natural text sizing, placement, text flow and quiet background pairing while retaining the readability floor and sampled contrast checks. All nine actual 1080x1920 MP4s passed FFprobe and full decode; final sampled contrast ranged from 4.546:1 to 18.174:1. Full-resolution frames, 360x640 mobile views and before/after comparisons are in the private gallery. No AI calls, provider searches, downloads, dependencies or additional expenditure were used. Evaluation backgrounds are not production-cleared. See [Creative direction engine](docs/CREATIVE_DIRECTION_ENGINE.md).

- Phase 13 is conditionally completed for development: bounded, read-only Meta Business Discovery, local caption heuristics, freshness windows, privacy controls and a private evidence report are implemented and live-validated. The latest bounded run reached four accounts; 24 new records were saved and all were classified unrelated. The 98-record store contains 45 possible, 51 unrelated and two tag-only items; 16 possible/relevant items in the last 30 days remain concentrated in two creators. This is not evidence of adequate relevance, creator diversity or multilingual coverage. SQLite uses secure-delete and compaction after expiry but remains application-unencrypted with command-triggered cleanup. Broader production access, unattended collection and applicable compliance determinations remain gated. Phase 14 was conditionally completed for development on 2026-12-24. Its priorities are creator diversity, multilingual coverage and relevance through a bounded Tavily pilot, watchlist refinement and evidence-aware trend memory. A bounded live Tavily pilot has run. It adds public editorial leads but has not yet demonstrated fresh, relevant creator or language improvement. See [Phase 14 trend analysis](docs/TREND_ANALYSIS_AND_MEMORY.md). See [research documentation](docs/AUTOMATIC_INTERNET_RESEARCH.md).

- Phase 15 uses local compatibility ranking, a rate-paced metadata adapter, additive ignored SQLite persistence, repetition controls and local owner feedback. Apple verifies track identity only; current popularity, Instagram availability and use rights remain unknown. It does not retrieve or embed audio, previews, artwork or lyrics.

## Phase 18: Candidate ranking and regeneration

Phase 18 adds a local evidence-weighted candidate ranking engine, strict selection gates, pair-aware
diversity, immutable correction revisions, bounded retries, and a private review gallery. Its
18-record evaluation pool links nine existing rendered Reels and nine saved candidates; selections
are evaluation-only and production authorization remains separate. One clipped-text control was
rerendered and passed linked bounds/safe-area and full-decode checks. One local-catalog humorous
music mismatch was corrected without downloading audio. The pool has no production-authorized
background replacement, so that correction is explicitly blocked. Phase 18 is completed for development and checkpointed at `92b2fda`. Phase 19 is completed and checkpointed at `bff4652`; see [Candidate ranking and regeneration](docs/CANDIDATE_RANKING_AND_REGENERATION.md) and [End-to-end pipeline](docs/END_TO_END_PIPELINE.md).

## Requirements

- Windows 11
- Python 3.11 or newer
- Git
- FFmpeg and FFprobe for later rendering and local media inspection

## Setup

```powershell
py -3.12-arm64 -m venv .venv
.\\.venv\\Scripts\\python -m pip install --upgrade pip setuptools wheel
.\\.venv\\Scripts\\python -m pip install -e ".[dev]"
```

## CLI

```powershell
reel --help
reel --version
reel doctor
reel status
reel knowledge --help
reel knowledge build
reel knowledge status
reel knowledge profiles
reel knowledge query --emotion example-mood --category example-category
reel knowledge validate
reel knowledge report
reel typography --help
reel compose --help
reel content --help
reel content generate --language hindi --category romance --count 5
reel content generate --count 12 --offline
reel content evaluate --live
reel content gallery
reel background --help
reel background provider-status
reel background discover --category nostalgia --concept "quiet autumn walk" --type mixed
reel background gallery
reel research --help
reel research sources
reel research watchlist list
reel research watchlist seed
reel research meta-run --max-creators 5 --per-creator 10 --refresh-verified
reel research runs
reel research report <run-id>
reel research delete-local-data
reel music status
reel music catalog-search "Prateek Kuhad" --limit 20
reel music curate-track <apple-track-id> --categories heartbreak --moods reflective,melancholic --energy low --tempo unhurried --vocal soft_vocals --rationale "Editorial fit for a restrained heartbreak Reel."
reel music recommend <candidate-id>
reel music brief <creative-brief.json>
reel music gallery
reel reliability health
reel reliability storage
reel reliability backup --destination "$env:USERPROFILE\ReelStudioBackups\backup-2026-12-26"
reel reliability restore-test --backup "$env:USERPROFILE\ReelStudioBackups\backup-2026-12-26" --destination "$env:USERPROFILE\ReelStudioRestoreCheck\backup-2026-12-26"
```

Reliability backups include the existing intelligence SQLite database and allowlisted local
configuration, but exclude `.env.local`, credentials and media. `restore-test` requires a new
isolated directory and refuses to overwrite the live project. See the reliability guide for limits.

## Local web application

Build once and launch from the repository root:

```powershell
Set-Location C:\ReelStudio\web
npm ci
npm run build
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe ui
```

The application opens at `http://127.0.0.1:8765/`. Press `Ctrl+C` in the server terminal to stop
it. Add `--no-open` to keep the browser closed, or `--port 8766` to use another port. See
[Local web application](docs/LOCAL_WEB_APPLICATION.md) for supported controls and limitations.

## Verification

```powershell
.\\.venv\\Scripts\\python -m pytest
.\\.venv\\Scripts\\python -m ruff check .
.\\.venv\\Scripts\\python -m ruff format --check .
```

Documentation:

- [Project vision](docs/PROJECT.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md)
- [Progress](docs/PROGRESS.md)
- [Environment](docs/ENVIRONMENT.md)
- [Technical feasibility](docs/FEASIBILITY.md)
- [Style guide](docs/STYLE_GUIDE.md)
- [Architecture decisions](docs/DECISIONS.md)
- [Persistent Codex instructions](AGENTS.md)
- [Phase 3 readiness gate](docs/PROGRESS.md#phase-3-readiness-gate)
- [Automated semantic reference analysis](docs/SEMANTIC_ANALYSIS.md)
- [Creative Knowledge Base](docs/CREATIVE_KNOWLEDGE_BASE.md)
- [Typography engine](docs/TYPOGRAPHY_ENGINE.md)
- [Automatic internet research](docs/AUTOMATIC_INTERNET_RESEARCH.md)
- [Research policy hosting draft](docs/RESEARCH_POLICY_HOSTING.md)
- [Music recommendation engine](docs/MUSIC_RECOMMENDATION_ENGINE.md)

## Known limitations

- Phase 4 provides local multilingual typography overlays. Phase 5 provides validated static and optionally animated photo-based Reels; its 15-source private creative-review gallery is approved as an internal visual benchmark. Later production pipeline stages remain unimplemented.
- Gemini was used for Phase 2B semantic analysis; Phase 3 and Phase 4 do not make AI-provider calls.
- Phase 4 uses a local browser and local font assets; provider API keys are not required for typography.
- Phase 4 commands include `reel typography fonts`, `presets`, `knowledge`, `render`, `validate`, `render-spec`, `gallery`, `refinement-gallery`, `final-gallery` and `benchmark`.
- Phase 5 commands are documented in [Static background renderer](docs/STATIC_BACKGROUND_RENDERER.md).
- Phase 6 video inspection and rendering are documented in [Moving background renderer](docs/MOVING_BACKGROUND_RENDERER.md).
- The approved 15-source creative benchmark is retained under `references/reports/static-renderer-gallery/creative-review/`. Unapproved preliminary Phase 5 galleries and their generated media were removed; the evaluation photographs are not bundled as a stock library.
- Phase 6 can render local MP4, MOV, WebM and MKV sources. Its private 15-Reel review gallery was approved on 2026-12-18.
- Phase 7 provides background-aware placement, adaptive typography, contrast analysis and visual composition integrated with the Creative Knowledge Base and Phase 5/6 renderers. Fifteen primary Reels and four matched comparisons passed FFprobe and full-decode validation; the owner approved the gallery after manual visual review. The full suite had 149 passing tests at that checkpoint. Heuristic analysis does not detect subjects, samples video at discrete times, and has a documented V07 contrast exception. Zero additional expenditure was reported. See [Intelligent visual composition](docs/INTELLIGENT_VISUAL_COMPOSITION.md).
- Phase 8 completes the unified `ReelRenderer` API/CLI, aesthetic defaults and local optimizations. Its 15 primary Reels and supplemental V07 passed FFprobe/full decode; 45 encoded frames were inspected at mobile size. V07 measured 4.503:1 against its 4.5:1 sampled target with a feathered local treatment. The full suite passed 154 tests. The final same-input run took 196.88s versus a 227.47s baseline; median was 10.34s versus 14.15s. The owner reviewed and approved the revised gallery on 2026-12-21. Peak process-tree memory and temporary-disk peaks were not reliably measured. See [Phase 8 renderer refinement and benchmarking](docs/RENDERER_REFINEMENT_AND_BENCHMARKING.md).
- Phase 9 delivered a provider-independent intelligence API, dated free-tier model allowlist, capability routing, structured validation, local usage/cooldown ledger and synthetic evaluation. Original and task-specific prompts were compared across 12 tasks; both Gemini 3.5 Flash Lite batches passed schema validation, and the opt-in Gemini 3.8 Flash batch timed out after bounded retries. A dimension-only Knowledge Base aggregate was explicitly authorized; no private media or exact source content was transmitted. The unblinded qualitative review found mixed creative quality. Phase 9 was approved. See [AI intelligence layer](docs/AI_INTELLIGENCE_LAYER.md).
- Phase 10 provides concept-first English/Hindi/Hinglish generation, dynamically selected approved calibration examples, aggregate writing-structure guidance, optional manually curated research context, deterministic language/originality safeguards, persistence/resume and private review artifacts. The v4 pilot completed 12 generated candidates (four per language); the owner approved the direction. Final validation accepts 11 and rejects an English-only Hinglish-labelled sample. One v2 Hinglish label was also reclassified. The 54-candidate evaluation was not run. The full regression passed 193 tests, including video integrations; Ruff lint and formatting passed. The current local ledger is 11/16 reservations and 14,456/20,000 estimated-plus-reserved tokens. Reported additional expenditure is $0. See [Multilingual content generation](docs/MULTILINGUAL_CONTENT_GENERATION.md).
- Phase 11 implements user-invoked, subject-led Pixabay/Openverse discovery; synonym-aware required-subject filters; separate soft aesthetic guidance; provider-specific 24-hour caching; explainable relevance/crop/duration scoring; provenance; bounded downloads; photo/video integrity checks; private SQLite persistence; cooldowns; rejection/event reports; and review/use controls. Twenty distinct videos passed FFprobe/full decode; the owner approved 10 selected videos and two Openverse photos. The reduced photo pilot was explicitly accepted. Openverse anonymous search limits constrain further work and some advertised-large files resolved to smaller derivatives; Pixabay full-resolution photo access is pending; no Pexels key is configured and issuance is paused. Final regression and quality-check results are recorded in [Background discovery engine](docs/BACKGROUND_DISCOVERY_ENGINE.md). Phase 11 is completed and approved, with provider access and per-asset production authorization limitations documented.


Phase 14's 2026-12-24 reference-grounded creator audit reviewed all 71 local videos and 49 unique images without uploading reference media. It recovered one visible image credit (`@archiewrites_`), but one bounded Meta request returned Graph error 110/subcode 2207013 and the creator remains unverified and unqualified. Sparse five-frame-per-video, English-only OCR cannot establish that no other watermark exists. A private linked gallery and exact reference-term support retrieval are available locally; no demonstrated qualified-creator or overall research-quality improvement is claimed. Phase 14 is conditionally complete for development; Phase 15 is authorized and in progress. See [Automatic internet research](docs/AUTOMATIC_INTERNET_RESEARCH.md).


Phase 14 original-link resolution confirmed 71 unique saved Reel URLs. Nine representative English, Hindi and Hinglish links were inaccessible to the available public page reader. A private one-time owner mapping gallery and validated watchlist JSON importer are available; no new creator identity was recovered and research quality remains unresolved. See [Automatic internet research](docs/AUTOMATIC_INTERNET_RESEARCH.md).

Final Phase 14 link-mapping validation: 316 native Windows tests passed; Ruff lint and formatting passed (146 files); `git diff --check` passed. Private reports, galleries, databases and credentials remain Git-ignored. This earlier status was superseded by the owner's conditional Phase 14 completion approval on 2026-12-24.
### Production language and script

New generated Reel text supports English, Hindi as Roman Hindi, and Hinglish. All production output is Latin script. Keep content language separate from writing script and presentation: Hindi is `language=Hindi`, `script=Latin`, `presentation=Roman Hindi`; Hinglish must mix Hindi and English naturally. Devanagari and Urdu-script production text are rejected. Original references, source captions, and historical evaluations retain their original scripts.
### Phase 14 owner-curated watchlist result (2026-12-24)

One bounded Meta pass checked nine owner-selected creators using nine of twelve local requests. Eight were API-accessible and each returned one metadata item; one failed with Graph 110/subcode 2207013. All eight items were unrelated under the local caption filter; no intended language/category coverage was established. Six timestamps were within 30 days. This is API and recency evidence, not creative qualification or trend proof. Current engineering changes require Latin-script output for English, Hindi/Roman Hindi and Hinglish, with language/script/presentation tracked separately. Final native validation passed 318 tests in 73.23 seconds; Ruff and diff checks passed. The owner conditionally completed Phase 14 for development; the checkpoint is `f6918f2`. Phase 15 is now implemented and awaiting owner creative approval.
