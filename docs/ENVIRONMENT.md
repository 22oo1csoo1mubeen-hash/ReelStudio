# Environment and configuration

## Supported development environment

The validated target is Windows 11 on ARM64, Python 3.12, Node.js/npm, and the installed FFmpeg/FFprobe. The project has passed native Windows media tests using its installed FFmpeg build. That executable is x64 under Windows emulation; no native-ARM64 FFmpeg performance claim is made. Do not install another FFmpeg build or bundled browser unless a specific failure requires it.

## Setup and start

```powershell
Set-Location C:\ReelStudio
py -3.12-arm64 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Set-Location web
npm ci
npm run build
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe ui
```

The UI binds to `127.0.0.1:8765`. Keep recurring Task Scheduler generation disabled unless the owner explicitly enables it. See [local web operations](operations/local-web.md) and [scheduling](operations/scheduling.md).

For processes that cannot discover the already installed media tools, set `REELSTUDIO_FFMPEG_BIN` to their existing `bin` directory for that PowerShell process. Do not modify machine-wide `PATH` or reinstall working tools.

## Credentials

Use the blank [`.env.example`](../.env.example) as a variable-name reference. Put actual values only in ignored `.env.local` or the current process environment. Never print values, put them in YAML/source, or commit them. The template and local file currently contain the same eight variable names:

- `GEMINI_API_KEY` — configured AI provider.
- `GROQ_API_KEY` — optional semantic-analysis provider.
- `PIXABAY_API_KEY` — public media discovery.
- `YOUTUBE_DATA_API_KEY` — public research adapter.
- `META_ACCESS_TOKEN`, `META_INSTAGRAM_USER_ID`, `META_GRAPH_API_VERSION` — bounded Meta Business Discovery reads.
- `TAVILY_API_KEY` — bounded general-search research.

A listed variable does not mean its provider is currently available, its account quota has been verified, or the feature is production-authorized. Pexels is not integrated. ReelStudio does not read `META_APP_ID` or `META_APP_SECRET`; they are not in the template. Meta token renewal remains manual.

## Local state and Git

Private databases live under ignored `data/`; media, local references and reports stay in their established ignored locations. `cache/`, `temp/`, `logs/`, `output/`, `references/`, and `workspace/` are not product source. Preserve databases, accepted output, owner references, provenance and credentials. Do not relocate these folders without a tested migration.

Before a checkpoint, verify `.env.local`, SQLite files, private reports, media and workspace archives are ignored, and confirm `git ls-files -ci --exclude-standard` is empty.

## Resource and provider limits

Use existing local budgets, sequential requests, provider terms, caching and bounded retry rules. Do not infer account-level quota from a local cap. Do not enable paid billing. See [AI intelligence](engines/ai-intelligence.md), [research](engines/internet-research.md), [background discovery](engines/background-discovery.md), and [reliability](operations/reliability.md) for feature-specific boundaries.
