# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
Phase 0 — Environment and Feasibility Analysis, Phase 1 — Project Initialization and Phase 2 — Reference Collection and
Analysis are completed and approved. Phase 2A technical analysis and Phase 2B Gemini semantic analysis are completed
and approved. Phase 3 — Creative Knowledge Base is completed and approved. Phase 4 — Premium Typography Engine is
active. Overall progress is 4 of 25 phases completed (16%); Stage 1 Foundation is 100% complete. The collection
contains 121 files (50 image files, one an exact duplicate, and 71 videos) and 120 unique
references (49 images and 71 videos), with 100% technical and semantic coverage, 1,418 observations and 184 creative
relationships. Reported financial expenditure through Phase 3 is $0. Production video rendering and generation remain
unimplemented.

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

## Known limitations

- The production Reel-generation pipeline is not implemented; Phase 4 currently covers typography only.
- Gemini was used for Phase 2B semantic analysis; Phase 3 and Phase 4 do not make AI-provider calls.
- Phase 4 uses a local browser and local font assets; provider API keys are not required for typography.
