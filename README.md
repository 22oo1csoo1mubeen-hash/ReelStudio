# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
Phase 0 — Environment and Feasibility Analysis and Phase 1 — Project Initialization are completed and approved. Phase 2
reference-analysis engineering is in progress. Rendering and content generation are not implemented.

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

## Known limitations

- No generation pipeline is implemented in Phase 1.
- Browser automation and AI providers are deferred to later phases.
- No API keys are required or requested for Phase 1.
