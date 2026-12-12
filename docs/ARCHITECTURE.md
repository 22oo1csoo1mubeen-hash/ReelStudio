# ReelStudio Architecture

## Current implementation

Phase 1 provides:

- A standard `src` Python package.
- A Typer CLI with `--help`, `--version`, `doctor` and `status`.
- Centralized YAML configuration with validation.
- Project directory resolution and local directory creation.
- Phase documentation and automated tests.

Phase 2 provides:

- Recursive reference discovery, SHA-256 identity and exact duplicate inventory.
- FFprobe/FFmpeg media validation and content-stable local SQLite storage.
- Representative video-frame extraction with cache integrity checks.
- Pillow/NumPy image measurements and sparse-frame low-confidence temporal comparisons.
- Human annotation persistence and provenance.
- Local JSON/HTML reference reports.
- A provider-neutral semantic analyzer interface; no external AI provider is currently called.

## Planned modules

- `core`: shared types, configuration and orchestration primitives.
- `knowledge`: reference metadata and permanent creative knowledge.
- `rendering`: typography and still/moving visual rendering.
- `creativity`: multilingual and creative-direction intelligence.
- `media`: authorized media discovery and processing.
- `trends`: permitted internet research and trend memory.
- `music`: legally appropriate music recommendations.
- `quality`: originality, diversity and automated evaluation.
- `pipeline`: end-to-end candidate generation and ranking.
- `storage`: SQLite persistence and local asset management.

## Data flow

Reference analysis and trend inputs feed creative knowledge. A future pipeline will combine that knowledge with content
direction and licensed background media, render multiple candidates, evaluate and rank them, and publish only local outputs.
Temporary intermediates remain in `cache/`; final assets remain in `output/`.

## Dependency relationships

Phase 1 remains usable when optional components are absent. Feasibility tests verified Python Playwright with the installed
ARM64 Edge browser, plus Pillow and NumPy on ARM64. FFmpeg currently runs as an x64 binary under Windows emulation.
Future modules will declare dependencies in their own phases; do not add these experiments to runtime dependencies.

## Local-first and resource strategy

SQLite and YAML/JSON hold project knowledge. FFmpeg and Pillow/OpenCV perform only needed local operations. Models and
downloads must be optional, bounded, and selected for Windows ARM64/x64 compatibility. CPU and memory limits remain
configuration-driven.

Use the tested CPU-based `libx264` path as the baseline. Do not assume Qualcomm GPU acceleration from encoder/filter listings.
For typography, the tested approach is Playwright with an existing ARM64 Edge browser and local fonts; avoid installing a
separate browser until an explicit need is established.

## Failure handling

Configuration errors must be explicit. Missing required tools must be reported by `reel doctor`. Optional dependencies must
not make Phase 1 fail. Future pipelines will isolate provider failures, preserve checkpoints and avoid destructive cleanup.
