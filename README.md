# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
Phase 0 — Environment and Feasibility Analysis, Phase 1 — Project Initialization and Phase 2 — Reference Collection and
Analysis are completed and approved. Phase 2A technical analysis and Phase 2B Gemini semantic analysis are completed
and approved. Phase 3 — Creative Knowledge Base and Phase 4 — Premium Typography Engine are completed and approved.
Phases 5-10 are completed, validated and owner-approved. Phase 10 generated and reviewed a 12-candidate prompt-v4 pilot with four candidates each in English, Hindi and Hinglish. Final deterministic validation accepts 11/12; one English-only response labelled Hinglish was rejected, and one earlier v2 Hinglish label was also corrected. The planned 54-candidate evaluation was not run. Approved progress is 11 of 25 phases (44%); Phase 11 is not authorized.
contains 121 files (50 image files, one an exact duplicate, and 71 videos) and 120 unique
references (49 images and 71 videos), with 100% technical and semantic coverage, 1,418 observations and 184 creative
relationships. Reported financial expenditure through Phase 3 is $0. Autonomous content and full production pipeline
generation remain unimplemented.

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
