# Repository cleanup and maintainability report

This cleanup focused on repository organization and reproducible temporary-file placement. No
application implementation, API contract, UI behavior, runtime path, database schema, dependency,
or provider setting was changed.

## Before and after

| Measure | Before | After | Result |
|---|---:|---:|---|
| Root directories | 155 | 19 | 136 fewer |
| Root files | 6 | 6 | Within the requested 10-file maximum |
| Python source files | 134 | 134 | No files moved or removed |
| Markdown files in `docs/` | 42 | 36 | Six obsolete docs removed; remaining guides grouped |
| Temporary-directory candidates | 137 | 0 at root | 51 disposable folders/caches removed, 86 private folders archived |
| Confirmed disposable test artifacts | 1,777 files / 49,405,520 bytes | 0 retained from removed directories | Removed |
| Confirmed obsolete source files | 0 | 0 | None identified |
| Confirmed obsolete documents | 0 | 6 removed | Superseded plans/reviews and stale feasibility/readiness copies |
| Duplicate implementation removed | 0 | 0 | None confirmed |
| Dependencies removed | 0 | 0 | All remain in use or support optional operations |
| Runtime directories migrated | 0 | 0 | Existing paths preserved |

The root count includes hidden directories and local development/runtime directories. All old
phase/test directories were moved out of the root into the ignored private
`workspace/archive/test-runs/` folder (23 review-sensitive folders were moved first and the owner
then moved the remaining 63 using a collision-free destination). Their contents were preserved.
The confirmed Ruff cache and an empty scratch directory were removed. The final root contains no
phase-named pytest/test directories. `docs/` now has nine core files, 19 component guides under
`docs/engines/`, seven owner guides under `docs/operations/`, and the detailed Phase 23 validation
record under `docs/history/`.

## Organization decisions

- Kept the existing `src/reelstudio/` package boundaries. The 134 Python modules are already
  separated by product responsibility; moving them would create import and packaging risk without
  a confirmed cohesion problem.
- Moved 27 maintained subsystem/operations documents into focused folders and renamed them with
  concise kebab-case names. Updated internal links and verified there are no broken local Markdown
  links.
- Removed six superseded documents: the draft background-discovery plan, old Phase 0 feasibility
  report, Phase 14 review snapshot with stale pending status, Phase 23 issue register superseded by
  current open issues, Phase 23 trial plan superseded by the Phase 24 manual trial, and a duplicate
  final-readiness checklist. Detailed Phase 23 validation remains in `docs/history/`.
- Replaced append-only progress, roadmap and architecture handovers with current summaries. Earlier
  versions remain in Git history; current subsystem guides and architecture decisions remain.
- Kept `data/`, `cache/`, `logs/`, `output/`, and `references/` at their current paths. The running
  application, media routes, backup/recovery, scheduler, reports, and stored records use these
  locations. No isolated migration was justified by this clutter-only task.
- Left scripts, configuration keys, Python/frontend dependencies, generated owner assets, and
  `UI_assets/` intact. No confirmed duplicate implementation or obsolete operational script was
  found for removal.
- Updated pytest defaults so test temporary directories use `temp/tests`, the pytest cache uses
  `cache/pytest`, and successful temporary cases are not retained. Added ignore patterns for
  legacy phase-specific pytest/test temporary folders and the private `workspace/` archive.
- Rewrote the root README as a shorter product and setup overview and consolidated `AGENTS.md` into
  practical repository maintenance guidance.

## Preservation and recovery

Before cleanup, the existing reliability backup command created a private backup and its isolated
restore verification succeeded. Four local SQLite databases were also snapshotted through SQLite's
online backup API; each snapshot passed `PRAGMA quick_check`. Credentials were excluded from the
backup. No database, reference asset, downloaded media, local report, owner-approved output,
credential, or `UI_assets/` content was deleted. Eighty-six old phase/test folders were moved intact
under the ignored workspace archive to get them out of the repository root. The private inventory
and local recovery material are not part of Git.

## Local environment template

`.env.example` now lists the same eight supported variable names found in `.env.local`; no
local-only names were found. The previous template also contained `PEXELS_API_KEY`, `META_APP_ID`,
and `META_APP_SECRET`. Those were blank optional placeholders, not configured local keys; Pexels
is not integrated, and ReelStudio does not read Meta app ID/secret values. They were removed from
the template to avoid implying current support. The local environment file is ignored by Git, and
no secret values were inspected or printed during this audit.

## Whole-project inventory and remaining cleanup

The follow-up inventory covered source packages, tests, configuration, scripts, web source and
installed dependencies, runtime data, caches, assets, private references/reports, and owner-added
root content. No duplicated or unreferenced tracked application module, test, configuration file,
script, or web source file was confirmed. The existing `src/reelstudio/` domain packages and the
web app's source/build/dependency files serve distinct product or maintenance roles.

The retained local data is substantial and intentionally stays in place: application assets are
about 1.0 GB, private references and reports about 1.4 GB, and local databases about 53 MB. These
include evaluation media, owner-approved review history, provenance, and runtime records. The
inventory did not establish that any individual item in those collections was unaccepted or
duplicated, so none was removed. `UI_assets/` was left untouched because it contains owner-added
content.

The old `temp/` test and diagnostic tree contains about 774 files (about 21 MB), including
phase-specific test databases, scripts, logs, and generated diagnostic media. The ignored
`workspace/archive/test-runs/` contains 86 archived run folders (about 1,413 files and 43 MB),
including private test databases, fixtures, reports, and media. Search found no application,
test, or configuration references to the archived workspace paths. The owner approved deleting
these collections because they do not support current or future product functionality. The
normal PowerShell cleanup was then denied by Windows on an archived phase folder (an earlier
attempt was also denied on an empty old `temp/` folder); it stopped before deleting anything.
No ACL or ownership changes were made. Owner deletion through File Explorer is the remaining
manual action. Keep the configured `temp/tests/` and `cache/pytest/` locations for future tests.

The retained caches under `cache/background-discovery/` and `cache/references/` can prevent repeat
provider requests and preserve existing local workflow state. They were not cleared. The unused
`cache/pytest-temp/` tree (22 old test artifacts) and an empty `cache/nested/` folder were removed;
the configured `cache/pytest/` path remains.

## Validation

- Pytest collection: 500 tests collected.
- Regression coverage: 485 tests passed with the reliability module excluded; 14 reliability tests
  passed in the grouped run; the final native FFmpeg motion-validation test passed separately.
  This covers all 500 tests. The grouped reliability command itself ended in an unexplained
  `KeyboardInterrupt` as it entered that final test, so the full test suite did not complete in a
  single invocation. No assertion failure was reported.
- The configured native FFmpeg/FFprobe integration test passed when run independently.
- Ruff lint and format checks passed (212 Python files).
- Frontend Biome lint, TypeScript typecheck, and Vite production build passed. Vite emitted two
  non-fatal Lucide module-directive warnings.
- CLI help succeeded. A read-only Microsoft Edge smoke check loaded the local app with HTTP 200,
  zero page errors, and `GET /api/state` returned HTTP 200.
- Git ignore checks confirmed that local environment files, databases, private reports, pytest
  scratch output, and pytest cache paths are ignored. No tracked ignored files were found.
- `git diff --check` passed.
- Root file count is 6; the private archive and its contents are Git-ignored.

## Current limits and startup

The existing architecture still has local runtime data at several top-level paths. Keeping those
paths avoids silent data/API/media/scheduler changes. The root currently contains 19 folders and
six files. There are no phase-named temporary directories directly at the root; historical test
artifacts remain below `temp/` and `workspace/` because Windows denied their removal. Both cleanup
commits are on `origin/main`; `UI_assets/` remains untracked owner content and was not included.

From PowerShell at `C:\ReelStudio`, the existing launch sequence remains:

```powershell
Set-Location C:\ReelStudio\web
npm run build
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe ui
```

Existing CLI entry points and runtime paths are unchanged. Do not launch a fresh live provider run
as part of repository cleanup.

Repository organization and the README refresh are committed and pushed to `origin/main`. The
historical temp/archive deletion remains blocked by Windows access controls; no permission change
was made.
