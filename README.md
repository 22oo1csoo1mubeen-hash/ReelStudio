<p align="center">
  <img src="docs/assets/reelstudio-hero.svg" alt="ReelStudio — Learn from references. Discover what's trending. Create something original." width="100%">
</p>

<p align="center">
  <strong>A local-first creative workbench for original, multilingual Instagram Reels.</strong><br>
  Write, direct, render, inspect, and refine each candidate before you decide what to use.
</p>

<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-6d526f?style=flat-square&logo=python&logoColor=white">
  <img alt="React and TypeScript" src="https://img.shields.io/badge/UI-React%20%2B%20TypeScript-d91968?style=flat-square&logo=react&logoColor=white">
  <img alt="Local first" src="https://img.shields.io/badge/Architecture-local--first-8f40b6?style=flat-square">
  <img alt="Development phases 0 through 24 complete" src="https://img.shields.io/badge/Development-Phases%200%E2%80%9324%20complete-50a568?style=flat-square">
</p>

<p align="center">
  <a href="#what-reelstudio-does">What it does</a> ·
  <a href="#how-a-reel-is-made">How it works</a> ·
  <a href="#get-started-on-windows">Get started</a> ·
  <a href="#privacy-rights-and-safety">Privacy and rights</a> ·
  <a href="docs/README.md">Documentation</a>
</p>

---

## Project status

The 25 planned development phases (0–24) are complete **for development**. ReelStudio is a local workbench for creating and reviewing candidates. That status does not mean every candidate is creatively accepted, every asset is cleared for production, or the system has proven reliable through long-term daily use.

Recurring Task Scheduler generation is **disabled**. Publication is manual; ReelStudio has no Instagram publishing integration. Backgrounds require individual source and rights review, named songs need availability and use-right checks in Instagram, and genuine owner feedback has not yet established personalization effectiveness.

## What ReelStudio does

| Area | What the system provides | Important boundary |
|---|---|---|
| **Writing** | Original English, Roman Hindi, and Hinglish candidates, with concept-first prompts and language-specific guidance. | Quality and cultural naturalness still need human review. |
| **Creative knowledge** | A private, local Creative Knowledge Base with generalized reference patterns and evidence-aware retrieval. | Private reference media and exact reference text stay local. |
| **Research** | Bounded public-source research, local evidence memory, and conservative trend analysis. | Evidence is sparse; undated or weakly relevant sources do not establish a current trend. |
| **Backgrounds** | Search, provenance tracking, technical checks, and a local library for photo and video backgrounds. | Provider metadata is not reliable scene understanding. Each asset needs owner and rights review. |
| **Visual direction** | Adaptive composition guidance, multilingual typography, contrast checks, and safe-area validation. | Composition and quality signals are heuristic, not guarantees. |
| **Rendering** | Static-photo, subtly animated-photo, and moving-footage vertical video rendering. | Existing installed Edge/Playwright and FFmpeg/FFprobe are used; no audio is embedded. |
| **Quality and selection** | Language, originality, diversity, technical and creative assessment, ranking, and supported regeneration paths. | Scores are evidence for review, not proof of originality or publishability. |
| **Review and learning** | Local browser review, provenance, approval/rejection records, optional feedback, and history. | Approval is a creative decision; it does not grant rights or clear publication. |

The long-term target is to prepare two useful candidates per day for owner review. It is a goal, not a guaranteed output rate.

## How a Reel is made

```mermaid
flowchart LR
    A[Owner starts a fresh run] --> B[Brief and preferences]
    B --> C[Local knowledge and permitted research]
    C --> D[Configured AI writing]
    D --> E[Language, originality, quality and diversity checks]
    E --> F[Rank candidates and form creative direction]
    F --> G[Find a suitable local background]
    G --> H[Compose typography and render]
    H --> I[Decode, inspect and record provenance]
    I --> J[Owner reviews in the local UI]
    J --> K[Optional local feedback and history]
```

1. **Start a run.** Use the local web UI or CLI. Normal runs ask for fresh content. Reusing saved evaluation candidates is an explicit offline-evaluation mode.
2. **Build the brief.** Language, category, writing format, tone, visual intent, and permitted research context shape the request. Reference-derived guidance is generalized and retrieved locally.
3. **Generate and check candidates.** The configured AI provider returns structured candidates. Local checks assess language/script, similarity to saved material, diversity, and quality signals. Provider usage is bounded and recorded locally.
4. **Direct the visual.** Creative direction combines the brief, candidate, knowledge, background metadata, and layout constraints. It can guide typography, placement, contrast, and a supported background mode.
5. **Render and validate.** The renderer makes vertical MP4 output and checks the encoded file with FFprobe and full FFmpeg decoding. A successful technical render does not establish creative suitability or rights.
6. **Review and decide.** The UI shows previews, warnings, provenance, song metadata, and eligibility. Your review and feedback remain local. Production export stays blocked while required checks or authorization are missing.

Pipeline state and candidate lineage are stored locally in SQLite. The web interface reads that state through the Python application; it does not run a separate generation pipeline.

## Architecture

```mermaid
flowchart TB
    UI[React + TypeScript local UI] --> API[Python loopback API and CLI]
    API --> PIPE[Resumable pipeline]
    PIPE --> INTEL[AI and creative intelligence]
    PIPE --> KNOW[Creative Knowledge Base]
    PIPE --> RESEARCH[Permitted research and trend memory]
    PIPE --> MEDIA[Background discovery and provenance]
    PIPE --> RENDER[Typography, composition and renderers]
    PIPE --> CHECKS[Quality, originality, ranking and eligibility]
    PIPE --> STORE[(Local SQLite and private files)]
    RENDER --> TOOLS[Installed Edge/Playwright + FFmpeg/FFprobe]
    CHECKS --> UI
    STORE --> UI
```

| Path | Responsibility |
|---|---|
| `src/reelstudio/` | Installable Python package, CLI, pipeline, and domain engines. |
| `web/` | React, TypeScript, Vite, and Biome frontend. |
| `config/` | Versioned non-secret configuration defaults. |
| `assets/` | Local application assets and licensed font files with notices. |
| `tests/` | Synthetic and integration regression tests. |
| `scripts/` | Windows startup and operational helpers. |
| `docs/` | Architecture, decisions, engine references, owner operations, and validation history. |
| `data/`, `references/`, `cache/`, `logs/`, `output/`, `temp/` | Local state and private runtime material; excluded from Git. |

Python packages are grouped by responsibility: configuration/storage, reference knowledge, AI and creativity, media/rendering/typography/composition, music/originality/quality/ranking, research/trends, feedback, pipeline, scheduling/reliability, and CLI/web integration.

## Get started on Windows

### Requirements

- Windows 11; the validated development target is Windows on ARM64.
- Python 3.12 and Node.js/npm.
- Existing FFmpeg and FFprobe for media rendering and integration tests.
- Microsoft Edge for browser-based typography measurement and rendering.

Use the existing local tools. Do not install a second FFmpeg/browser stack just to follow these steps.

### Install

From PowerShell:

```powershell
Set-Location C:\ReelStudio
py -3.12-arm64 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Set-Location .\web
npm ci
npm run build
Set-Location C:\ReelStudio
```

If the project’s `.venv` and frontend dependencies already exist, keep using them; these commands are for a new checkout.

### Configure optional providers

Add only the keys you need to a new local file or the existing ignored `C:\ReelStudio\.env.local`. Never overwrite a file that already contains local settings.

| Variable | Used for |
|---|---|
| `GEMINI_API_KEY` | Configured AI provider. |
| `GROQ_API_KEY` | Optional semantic-analysis provider. |
| `PIXABAY_API_KEY` | Pixabay background discovery. |
| `YOUTUBE_DATA_API_KEY` | Public research adapter. |
| `META_ACCESS_TOKEN` | Bounded Meta Business Discovery reads. |
| `META_INSTAGRAM_USER_ID` | Configured Instagram account for those reads. |
| `META_GRAPH_API_VERSION` | Graph API version setting. |
| `TAVILY_API_KEY` | Bounded general web research. |

Keys are optional until you use the associated capability. A configured key does not prove account quota, provider availability, current terms, or production authorization. Keep billing disabled. Never put credentials in Git, source code, screenshots, or reports.

### Launch the local app

```powershell
Set-Location C:\ReelStudio
.\scripts\Start-ReelStudio.ps1
```

The app opens at **http://127.0.0.1:8765/** and binds to loopback on this device. Keep the PowerShell window open; press **Ctrl+C** to stop the server. If that port is already in use, run `.\.venv\Scripts\reel.exe ui --port 8766` from the repository root.

CLI help:

```powershell
.\.venv\Scripts\reel.exe --help
.\.venv\Scripts\reel.exe background --help
```

## Use the review workflow

1. Choose **Automatic** or **Custom**, then start a normal fresh run. Leave saved-candidate offline evaluation off unless you specifically want an offline test.
2. Follow persisted stage progress. The generation screen tracks estimated and provider-reported usage without a ReelStudio daily token or request cap. Google Free Tier limits still apply. If Gemini returns HTTP 503, ReelStudio waits and automatically retries the saved session up to three times; an extended outage or a provider HTTP 429 can still require waiting before resuming.
3. Play each silent 9:16 preview. Review text, visual fit, source, license, rights status, music identity, warnings, and production eligibility.
4. Approve or reject the creative candidate. That decision does not authorize its background or song and does not mark it published.
5. Open **Details and provenance** and **Review this asset** to check a background’s source, license, third-party rights, and intended use.
6. Optional detailed feedback stays local and supplies bounded soft preferences; it cannot override hard eligibility gates.
7. Treat blocked regeneration controls as blocked. Music-only regeneration uses local metadata and does not download audio.

For settings, troubleshooting, backups, recovery, and scheduling controls, see the [owner guide](docs/operations/owner-guide.md). The [local web guide](docs/operations/local-web.md) describes the interface and its boundaries.

## Research, media, music, and rights

- Background search is user-invoked and provider limits/caching apply. Pixabay video discovery was demonstrated; full-resolution Pixabay photo access remains pending. Openverse photo discovery was demonstrated with a small qualifying sample and anonymous rate limits. Pexels use depends on API-key availability.
- Search titles and tags are weak evidence. The system does not perform reliable automatic subject detection. A technical decode confirms file integrity, not visual suitability throughout playback.
- Provider license labels are not full rights clearance. Review attribution, modification rights, people/property/trademarks, source terms, and intended use per asset before production.
- Song recommendations identify tracks as metadata. ReelStudio does not fetch or embed audio; check availability and rights in Instagram for your account, region, and use.
- Current trend claims require relevant, dated evidence. The existing research evidence is sparse and does not establish broad trend awareness.

## Scheduling and production

Recurring Task Scheduler generation remains disabled. A saved-candidate offline run is not a normal scheduled run. Do not enable unattended recurring generation or publication without explicit owner authorization and the operational gates in the [open-issues guide](docs/operations/open-issues.md).

Export eligibility is separate from a candidate’s quality score. Background authorization, technical checks, source evidence, and other hard gates cannot be bypassed by a high ranking score or a creative approval. ReelStudio does not publish to Instagram.

## Development and validation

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
```

Pytest writes temporary files under `temp/tests/` and cache data under `cache/pytest/`. Media tests need the existing FFmpeg/FFprobe available to the process. The documented native baseline collected 500 tests and covered them in bounded runs; one grouped reliability invocation ended in an unexplained `KeyboardInterrupt`, so the project does not claim a clean single-command full-suite pass. See [current progress](docs/PROGRESS.md) for details.

No extra AI/provider request, media download, dependency install, or paid service was used for repository cleanup. Additional expenditure: **$0**.

## Privacy, rights, and safety

Keep `.env.local`, API credentials, SQLite databases, references and extracted material, downloaded backgrounds, generated videos, private galleries/reports, logs, caches, backups, and owner feedback local and ignored. Before staging:

```powershell
git status --short
git check-ignore -v .env.local data/research.sqlite3 references/reports
git ls-files -ci --exclude-standard
```

The last command should print no tracked ignored files. Never use `git add -f` for private or generated files. Do not inspect, stage, or overwrite owner content under `UI_assets/` unless explicitly asked.

## Known limitations

- Real-world creative quality, multilingual naturalness, and broad internet originality still need ongoing owner review; automated assessments are heuristics.
- Trend and creator research quality, recency, creator diversity, and language coverage remain limited.
- Background metadata is not dependable semantic scene understanding; candidate production use still needs individual rights review.
- Named-song availability and rights are not verified; audio is not embedded.
- Not every regeneration pathway is implemented or independently validated.
- No genuine Phase 24 feedback history or 14-day daily-use trial establishes personalization effectiveness or operational reliability.
- No automatic Instagram publishing integration exists; scheduling remains off.

## Documentation map

| Start here | Contents |
|---|---|
| [Documentation index](docs/README.md) | All maintained guides. |
| [Project scope](docs/PROJECT.md) · [roadmap](docs/ROADMAP.md) · [progress](docs/PROGRESS.md) | Capabilities, status, evidence, and limitations. |
| [Architecture](docs/ARCHITECTURE.md) · [decisions](docs/DECISIONS.md) | System boundaries and design choices. |
| [Environment](docs/ENVIRONMENT.md) · [owner guide](docs/operations/owner-guide.md) | Setup, settings, daily use, and recovery. |
| [Engine references](docs/README.md#engine-references) | Writing, knowledge, research, discovery, rendering, quality, and pipeline. |
| [Open issues](docs/operations/open-issues.md) · [manual trial](docs/operations/14-day-trial.md) | Production-use gates and owner evidence still needed. |

## License and asset notices

There is currently no repository-level software license file. Do not infer a license for ReelStudio code from licenses attached to individual fonts, media, or provider assets. Review each asset’s retained notice and provenance separately.
