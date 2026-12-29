# ReelStudio development guide

## Project status

All 25 planned development phases (0–24) are complete. Work now focuses on repository maintainability and real product-use evidence, not another numbered phase. Development completion is distinct from creative acceptance, production authorization, and long-term operational readiness. Keep recurring generation disabled and never publish to Instagram from development work.

## Read first

Before code or path changes, inspect `README.md`, `docs/README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md`, the relevant engine document, current tests, `git status`, and recent history. `docs/PROGRESS.md` and the phase evidence retain historical measurements and qualifications.

## Architecture boundaries

- Preserve the installable `src/reelstudio` package, Typer command names, local SQLite state, config contracts, React/TypeScript/Vite app, loopback API routes, media-serving behavior, scheduling and export gates.
- Existing domain packages are organized by responsibility. Do not move or rename runtime modules just for appearance. Preserve dynamic imports, package resources, entry points, tool configuration and all documented CLI/API contracts.
- Runtime paths currently use `config/`, `assets/`, `data/`, `references/`, `cache/`, `logs/`, `output/`, and `temp/`. Do not migrate these directories without an isolated copy, path-reference audit, schema/data integrity validation, rollback plan, and tests against both the copy and existing compatibility paths.
- Keep the approved single-page interface visually and behaviorally unchanged unless the user separately requests a UI change.
- Prefer small, mechanical organization changes. Do not rewrite business logic as part of cleanup. Remove a file or dependency only after checking CLI entry points, dynamic loading, resources, build/test usage, docs, and runtime references.

## Coding and configuration

- Python: typed, cohesive modules; existing Ruff rules; Windows/Python 3.12 compatibility. Frontend: existing React, TypeScript, Biome and CSS conventions.
- Reuse current dependencies and installed FFmpeg/FFprobe. No broad upgrades, framework migration, new heavyweight package, paid service, model download, or provider substitution without explicit authorization.
- Keep provider pacing, usage accounting and provider-error backoff intact. ReelStudio-local daily Gemini request/token ceilings are disabled by owner direction; Google Free Tier limits remain authoritative. Do not enable billing or make live inference/search requests for repository cleanup.
- Preserve SQLite schemas and records. Use the existing backup and isolated restore-test commands before any operation affecting local state.

## Privacy and creative safeguards

- Keep API keys, `.env.local`, access tokens, databases, source references, extracted reference text/media, downloaded backgrounds, owner feedback, generated Reels, reports, backups, caches and logs out of Git.
- Never upload private reference media or exact reference text without explicit, informed authorization. Personalized prompt guidance may contain only supported sanitized aggregate traits; never send owner notes, candidate IDs, or saved Reel text.
- Preserve per-asset provenance, license, source-authorization, originality, technical-quality and production-eligibility gates. A favorite or transformation grants no rights.
- Music recommendations are metadata until the owner checks availability and use rights in Instagram. Do not embed audio or publish automatically.
- Keep the existing `UI_assets/` owner directory untouched and uninspected unless the owner explicitly authorizes it.

## Testing and repository hygiene

When the user asks for validation, run the relevant full regression, including FFmpeg/FFprobe integration in bounded groups if needed. Do not weaken assertions or omit failing tests. Current pytest configuration stores temp files under `temp/tests/` and cache under `cache/pytest/`; keep test output out of the root. Cache and temp cleanup must use documented allowlists, respect active processes and Windows access errors, and leave uncertain data untouched.

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
Set-Location C:\ReelStudio\web
npm run lint
npm run typecheck
npm run build
Set-Location C:\ReelStudio
git diff --check
```

Check `git status`, staged file names, ignored sensitive paths and `git diff --cached` before any commit. Do not use destructive `git clean`, reset, force-push, permission changes, or blanket directory deletion. Preserve untracked owner files. Commit/push only when the user authorizes those actions for the current task.

## Product-use limitations

No genuine Phase 24 feedback has yet established real-world personalization effectiveness. Research relevance, natural multilingual quality, originality across the wider internet, full component-specific regeneration, background authorization, music availability/rights, and a 14-day operating trial remain open. Recurring Task Scheduler generation is disabled.
