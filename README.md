# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
Phase 0 — Environment and Feasibility Analysis, Phase 1 — Project Initialization and Phase 2 — Reference Collection and
Analysis are completed and approved. Phase 2A technical analysis and Phase 2B Gemini semantic analysis are completed
and approved. The collection contains 121 files (50 image files, one an exact duplicate, and 71 videos) and 120 unique
references (49 images and 71 videos), with 100% technical and semantic coverage, 1,418 observations and 184 creative
relationships. Reported financial expenditure is $0. Phase 3
has not started. Rendering and content generation are not implemented.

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

## Known limitations

- No generation pipeline is implemented in Phase 1.
- Browser automation and AI providers are deferred to later phases.
- No API keys are required or requested for Phase 1.
