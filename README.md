# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.

Phases 0-13 are completed and validated; Phase 13 is conditionally approved for development completion. Meta integration passed the exact minimal native Python query and the existing provider request using the owner-verified long-lived User token. A bounded niche watchlist run reached four accounts in 12 requests, received 52 items, saved 24 new unique records and skipped 28 duplicates; all 24 new captions were classified unrelated. The local store has 98 unique records (45 possible, 51 unrelated, two tag-only); 16 possible/relevant records in the last 30 days remain concentrated in two creators. The latest run did not improve relevant creator diversity. The full native regression passed 275 tests; Ruff lint/format and privacy checks passed. No media or AI inference was used and additional expenditure was $0. Research quality and production authorization remain limited; Phase 14 is not started or authorized.

The private reference collection contains 121 files (50 image files, one an exact duplicate, and 71 videos) representing 120 unique references (49 images and 71 videos), with 100% technical and semantic coverage, 1,418 observations and 184 creative relationships. Reported financial expenditure through Phase 3 was $0. Autonomous content and the full production pipeline remain unimplemented.

- Phase 12 adds local, explainable and autonomous creative direction from saved Phase 10 candidates, relevant aggregate Knowledge Base guidance and locally available evaluation assets. The nine-sample gallery has distinct backgrounds and covers static photos, subtle photo motion and moving footage, adaptive multilingual typography, measured placement and contrast. The final aesthetic refinement restored more natural text sizing, placement, text flow and quiet background pairing while retaining the readability floor and sampled contrast checks. All nine actual 1080x1920 MP4s passed FFprobe and full decode; final sampled contrast ranged from 4.546:1 to 18.174:1. Full-resolution frames, 360x640 mobile views and before/after comparisons are in the private gallery. No AI calls, provider searches, downloads, dependencies or additional expenditure were used. Evaluation backgrounds are not production-cleared. See [Creative direction engine](docs/CREATIVE_DIRECTION_ENGINE.md).

- Phase 13 is conditionally completed for development: bounded, read-only Meta Business Discovery, local caption heuristics, freshness windows, privacy controls and a private evidence report are implemented and live-validated. The latest bounded run reached four accounts; 24 new records were saved and all were classified unrelated. The 98-record store contains 45 possible, 51 unrelated and two tag-only items; 16 possible/relevant items in the last 30 days remain concentrated in two creators. This is not evidence of adequate relevance, creator diversity or multilingual coverage. SQLite uses secure-delete and compaction after expiry but remains application-unencrypted with command-triggered cleanup. Broader production access, unattended collection and applicable compliance determinations remain gated. Phase 14 is not started or authorized. Its opening priorities are creator diversity, multilingual coverage and relevance through Tavily evaluation/integration and watchlist refinement, subject to provider terms and data safeguards. See [research documentation](docs/AUTOMATIC_INTERNET_RESEARCH.md).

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
```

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
