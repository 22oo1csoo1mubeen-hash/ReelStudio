# ReelStudio Architecture

## Current implementation

Phase 1 provides:

- A standard `src` Python package.
- A Typer CLI with `--help`, `--version`, `doctor` and `status`.
- Centralized YAML configuration with validation.
- Project directory resolution and local directory creation.
- Phase documentation and automated tests.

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

Phase 1 must remain usable when Playwright, OpenCV, AI SDKs and large optional components are absent. Future modules will
declare dependencies in their own phases rather than being installed by initialization.

## Local-first and resource strategy

SQLite and YAML/JSON hold project knowledge. FFmpeg and Pillow/OpenCV perform only needed local operations. Models and
downloads must be optional, bounded, and selected for Windows ARM64/x64 compatibility. CPU and memory limits remain
configuration-driven.

## Failure handling

Configuration errors must be explicit. Missing required tools must be reported by `reel doctor`. Optional dependencies must
not make Phase 1 fail. Future pipelines will isolate provider failures, preserve checkpoints and avoid destructive cleanup.
