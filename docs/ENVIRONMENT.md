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

The project virtual environment is Python 3.12.9 ARM64. Phase 1 runtime dependencies were installed as ARM64 wheels.
Playwright 1.66.0 and its ARM64 driver were tested in an isolated temporary target with the machine's installed ARM64
Microsoft Edge; no bundled browser was downloaded.

The FFmpeg 9.1 executable is an x64/AMD64 PE binary, not an ARM64 build. It ran the required local synthetic-media tests
successfully on Windows 11 ARM64, so it is operating under Windows x64 emulation. This is a working compatibility result,
not native-ARM64 performance evidence. Edge and Chrome executables inspected are ARM64.

Pillow 13.0.0 and NumPy 2.5.5 have `win_arm64` Python 3.12 wheels and passed isolated runtime checks. PyPI publishes
Windows ARM64 wheels for OpenCV and ONNX Runtime, but neither was installed or runtime-tested. The current PyTorch
release's Windows wheels are x64-only, so sentence-transformers is not a straightforward native ARM64 option.

## Missing prerequisites

- Python 3.11 was not explicitly verified.
- No API credentials, OCR binary, embedding model or production AI/vision dependency was installed.

## Phase 2 local dependencies

- Pillow 13.0.0 and NumPy 2.5.5 are declared in the project virtual environment.
- FFmpeg and FFprobe are used for validation and representative-frame extraction.
- SQLite is stored at ignored `data/references.sqlite3`.
- Cached frames are stored below ignored `cache/references/frames/`.

## Installed Phase 1 dependencies

- ReelStudio: 0.1.0 editable install
- PyYAML: 6.0.4
- Typer: 0.29.3
- Pytest: 8.4.2
- Ruff: 0.17.7
- Supporting transitive packages: Pydantic, Rich, Shellingham, Pluggy, Iniconfig, Colorama,
  Packaging and Pygments

The project `.venv` remains unchanged by Phase 0 experiments. Pillow, NumPy and Playwright were installed only into an
ignored disposable experiment directory and were removed after verification. OpenCV, Tesseract, AI SDKs, model weights
and Playwright browser binaries were not installed.

## Reproducible setup

```powershell
py -3.12-arm64 -m venv .venv
.\\.venv\\Scripts\\python -m pip install --upgrade pip setuptools wheel
.\\.venv\\Scripts\\python -m pip install -e ".[dev]"
```

## Resource limitations

The system is intended for a limited laptop with no dedicated GPU assumptions. A synthetic FFmpeg proof peaked at roughly
220–366 MiB working set per encode. Current free RAM fluctuates (4.29 GiB at the latest sample), so no local language model
is recommended as a mandatory component. See [FEASIBILITY.md](FEASIBILITY.md) for measurements and estimates.
