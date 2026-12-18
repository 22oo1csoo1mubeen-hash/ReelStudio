# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
Phase 0 — Environment and Feasibility Analysis, Phase 1 — Project Initialization and Phase 2 — Reference Collection and
Analysis are completed and approved. Phase 2A technical analysis and Phase 2B Gemini semantic analysis are completed
and approved. Phase 3 — Creative Knowledge Base and Phase 4 — Premium Typography Engine are completed and approved.
Phase 5 — Static Background Renderer and Phase 6 — Moving Background Renderer are completed and approved. Overall
progress is 7 of 25 phases completed (28%); Stage 1 Foundation is 100% complete and Stage 2 Premium Video Rendering
is 60% complete. Phase 7 — Intelligent Visual Composition is the active authorized phase. The collection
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
- Phase 7 composition design and implementation are documented in [Intelligent visual composition](docs/INTELLIGENT_VISUAL_COMPOSITION.md).
