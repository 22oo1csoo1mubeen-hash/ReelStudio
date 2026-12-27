# ReelStudio

**Learn from references. Discover what's trending. Create something original.**

ReelStudio is a local-first Windows workbench for writing, composing, rendering, and reviewing original Instagram Reels. It combines a persistent creative knowledge base with configurable content generation, background discovery, multilingual typography, media rendering, quality checks, music recommendations, and local owner feedback.

## Development status

All 25 planned development phases (0–24) are complete for development. Phase completion records implementation and the documented validation for each phase; it does not mean every output is creatively accepted, production-authorized, or proven over long-term use.

The normal app path generates fresh content. Offline evaluation with saved candidates is an explicit option. Recurring Task Scheduler generation remains disabled. ReelStudio does not publish to Instagram. No genuine Phase 24 owner feedback has been collected, so personalization effectiveness is unverified.

## Capabilities

- Original English, Roman Hindi, and Hinglish content generation with local reference-derived structural guidance.
- A private Creative Knowledge Base, local originality/history checks, candidate ranking, quality assessment, and resumable pipeline sessions.
- Background discovery with source and license metadata, multilingual typography, static/animated photo rendering, and moving-video rendering.
- Named song recommendations as metadata; ReelStudio does not retrieve or embed music audio.
- A local single-page website for generation, preview, review, provenance, feedback, preferences, and gated export.
- Local Windows scheduling, reliability checks, backup/restore verification, and recovery previews.

## Architecture and technology

Python 3.12 package and Typer CLI; local SQLite persistence; a standard-library loopback HTTP API; React, TypeScript, Vite, and Biome; Pillow, NumPy, Playwright, and installed FFmpeg/FFprobe. Domain responsibilities are already separated under `src/reelstudio/` (generation, knowledge, research, media, rendering, quality, music, feedback, pipeline, scheduling, storage, and related engines).

```text
src/reelstudio/     Python application and domain packages
web/                React/TypeScript app and build configuration
config/             Versioned non-secret defaults
assets/             Licensed application assets, including fonts
references/         Private references, analyses, and review reports (local only)
data/               Local databases and state (ignored)
cache/ logs/ output/ temp/  Local runtime areas (ignored)
tests/              Synthetic and integration regression tests
scripts/            Windows startup and operational helpers
docs/               Architecture, operations, engine details, history, and limitations
```

The existing runtime locations remain in place for path and database compatibility. Do not relocate them as a cosmetic cleanup.

## Windows quick start

Prerequisites: the existing ReelStudio Python environment, Node.js/npm for a first frontend build, and the installed FFmpeg/FFprobe when media rendering is needed.

If this checkout has no built frontend, build it once:

```powershell
Set-Location C:\ReelStudio\web
npm ci
npm run build
Set-Location C:\ReelStudio
```

Start the local app:

```powershell
Set-Location C:\ReelStudio
.\scripts\Start-ReelStudio.ps1
```

The app opens at **http://127.0.0.1:8765/**. Keep the PowerShell window open; press `Ctrl+C` to stop it. The server binds to loopback and is not a public website.

Store optional provider keys only in the ignored `C:\ReelStudio\.env.local`. Never paste credentials into source, documentation, reports, or command output. Keep paid billing disabled.

## Basic use

Use **Automatic** or choose explicit preferences under **Custom**, leave saved-candidate offline evaluation unchecked for fresh generation, and start a run. Review each Reel's text, preview, source, license, rights, music identity, warnings, and production eligibility. Feedback is optional and stays local. Production export remains blocked until all existing server-side eligibility gates pass; check any recommended song in Instagram and add it manually.

See the [owner usage guide](docs/operations/owner-guide.md) for settings, feedback, troubleshooting, backup, recovery, and scheduling controls.

## Validation

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\ruff.exe check src tests
.\.venv\Scripts\ruff.exe format --check src tests
Set-Location C:\ReelStudio\web
npm run lint
npm run typecheck
npm run build
```

Pytest temporary output is configured under `temp/tests/`; its cache is under `cache/pytest/`. The documented baseline is 500 native tests covered across bounded groups with installed FFmpeg/FFprobe.

## Privacy, licensing, and limits

Reference media, extracted material, local databases, provider credentials, downloads, owner ratings, generated packages, private reports, backups, caches, and logs must remain outside Git. Reference-derived guidance is generalized; exact reference text, identities, and media are not sent to providers by personalization. Each background still needs individual provenance and rights review. A license label alone does not establish all third-party rights.

Known limitations include sparse current research/trend evidence, heuristic originality and scene matching, unverified Instagram song availability/rights, incomplete component-specific regeneration, no genuine-feedback effectiveness evidence, no real 14-day operating trial, and no production-authorized background pool. Recurring scheduling is off and publication is manual.

## Project documentation

Start at [the documentation index](docs/README.md). Key files: [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), [current progress](docs/PROGRESS.md), [environment and configuration](docs/ENVIRONMENT.md), [owner usage](docs/operations/owner-guide.md), [open issues and the manual trial](docs/operations/open-issues.md).
