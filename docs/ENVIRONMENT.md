# ReelStudio Environment

## Verified environment

- OS: Microsoft Windows 11 Home Single Language
- Architecture: Windows 11 ARM64
- CPU: Qualcomm Snapdragon X - X126100, 8 cores / 8 logical processors
- Memory: approximately 15.61 GB visible RAM
- GPU: Qualcomm Adreno X1-45
- Disk: approximately 240.57 GB free on C:
- Host Python: 3.12.10; ARM64 interpreter available
- Project virtual environment Python: 3.12.9 ARM64
- Git: 2.54.0
- FFmpeg: 9.1 full build available
- FFprobe: available
- Node.js: 24.15.0
- npm: 11.12.1

## Compatibility

Python 3.12 ARM64 is used because no Python 3.11 ARM64 installation was verified. The project declares Python 3.11 or newer,
but dependencies must be validated for ARM64. Native FFmpeg is available and no emulation dependency is known.

## Missing prerequisites

- No existing project virtual environment was present.
- Python 3.11 was not explicitly verified.
- No Phase 0 evidence was present.

## Installed Phase 1 dependencies

- ReelStudio: 0.1.0 editable install
- PyYAML: 6.0.4
- Typer: 0.29.3
- Pytest: 8.4.2
- Ruff: 0.17.7
- Supporting transitive packages: Pydantic, Rich, Shellingham, Pluggy, Iniconfig, Colorama,
  Packaging and Pygments

Playwright and OpenCV are intentionally absent. No AI SDK, browser binary, embedding model or
database dependency was installed in Phase 1.

## Reproducible setup

```powershell
py -3.12-arm64 -m venv .venv
.\\.venv\\Scripts\\python -m pip install --upgrade pip setuptools wheel
.\\.venv\\Scripts\\python -m pip install -e ".[dev]"
```

## Resource limitations

The system is intended for a limited laptop with no dedicated GPU assumptions. Future model and browser downloads will remain
deferred and ARM64 compatibility will be checked before installation.
