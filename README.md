# ReelStudio

ReelStudio is a local-first Python system planned to generate premium, original Instagram Reels.
This repository is in **Phase 1: Project Initialization**. Rendering and content generation are not implemented yet.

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

Documentation is maintained in [docs/](docs/).

## Known limitations

- No generation pipeline is implemented in Phase 1.
- Browser automation and AI providers are deferred to later phases.
- No API keys are required or requested for Phase 1.
