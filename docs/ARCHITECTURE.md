# ReelStudio architecture

## Product status

ReelStudio is a local-first Windows application for preparing original multilingual Reels for human review. The development roadmap through Phase 24 is complete. Development completion does not grant media rights, make recommendations publishable, or enable scheduled generation or Instagram publication.

## Runtime shape

- `src/reelstudio/` is the Python package and Typer CLI.
- `web/` is the React, TypeScript and Vite single-page UI.
- `config/` contains validated YAML defaults. Secrets are loaded from the ignored project `.env.local` or process environment.
- `data/` contains ignored SQLite stores for reference knowledge, provider ledgers, pipeline state, and local feedback.
- `assets/`, `references/`, `output/`, `cache/`, `temp/`, and `logs/` hold local fonts/media, private source material, generated packages, caches and diagnostics. Keep their established paths; route and recovery code depends on them.
- `workspace/` is ignored and holds private cleanup archives. It is not a product runtime dependency.

## Python package boundaries

| Package | Responsibility |
|---|---|
| `core`, `config`, `storage` | Shared contracts, settings, path resolution and persistence |
| `references`, `knowledge` | Private source analysis and generalized local knowledge retrieval |
| `intelligence`, `creativity`, `direction` | Guarded AI access, content creation and creative briefs |
| `media`, `rendering`, `typography`, `composition` | Discovery/provenance, typography, background modes and encoding |
| `music`, `originality`, `quality`, `ranking` | Metadata recommendations, local similarity, assessment and candidate selection |
| `pipeline` | End-to-end orchestration, resumability, revision lineage and package generation |
| `research`, `trends` | Permitted public research, local evidence memory and conservative signal analysis |
| `feedback` | Explicit local ratings and bounded preference summaries |
| `scheduling`, `reliability` | Windows scheduling controls, health, backup, recovery and safe cleanup |
| `webapp`, `cli.py` | Loopback HTTP API/UI integration and command-line entry point |

Package-specific behavior and operating constraints are in the [engine index](README.md#engine-references).

## Data flow

1. The owner starts a run through the CLI or loopback UI. Normal runs request fresh content; saved-candidate reuse is an explicit offline-evaluation mode.
2. The pipeline validates configuration and resource budgets, retrieves local knowledge, and calls only the explicitly configured provider path. Provider usage is recorded locally and bounded by configured limits.
3. Candidate content is checked for language/script, local similarity, quality evidence and pair diversity. Human review remains required.
4. Creative direction and permitted local background candidates feed the existing static-photo, animated-photo or moving-footage renderer. Rendering is sequential and uses installed Edge/Playwright plus FFmpeg/FFprobe.
5. Package manifests retain candidate/revision lineage, asset provenance, checks and authorization state. The UI reads saved pipeline state and does not implement a second generation pipeline.
6. Feedback is optional and local. It can supply bounded soft preferences but cannot bypass hard safety, rights or production gates.

## State and compatibility

SQLite databases and private files are Git-ignored. Keep schema migrations additive and preserve identity, hashes, provenance, ledgers, feedback and authorization records. Existing runtime locations and CLI/API contracts are compatibility boundaries. Any future migration must use an isolated copy, update all path consumers, and verify restore before touching active data.

## Safety boundaries

- Never send private references, extracted reference text, credentials or private owner feedback to providers unless a task explicitly authorizes the exact transfer.
- Provider API access, free-tier status and account quotas are separate facts. Do not enable billing or exceed local pacing/budgets.
- Background metadata is not reliable scene recognition. Every asset needs provenance, license/rights review and owner acceptance for production.
- Named-track metadata does not establish Instagram availability or rights. ReelStudio does not embed audio or publish.
- Recurring scheduling stays disabled until the owner activates it. Publication remains manual.
- Historical references are descriptive evidence, not causal proof or trend validation.

## Maintainer references

- [Development decisions](DECISIONS.md)
- [Environment and setup](ENVIRONMENT.md)
- [Roadmap](ROADMAP.md) and [current status](PROGRESS.md)
- [Operational gaps](operations/open-issues.md)
- [System pipeline](engines/end-to-end-pipeline.md)
