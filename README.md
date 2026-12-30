<p align="center">
  <img src="docs/assets/reelstudio-hero.svg" alt="ReelStudio — Original multilingual Reels, fresh backgrounds, Indian-first music picks, and local trend captions." width="100%">
</p>

<p align="center">
  <strong>A local-first creative studio for emotionally resonant, original Instagram Reels.</strong><br>
  Generate, discover fresh backgrounds, match Indian-first trending music, write captions locally, credit creators cleanly, and review every Reel before you post.
</p>

<p align="center">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-2b0624?style=flat-square&logo=python&logoColor=white">
  <img alt="React and TypeScript" src="https://img.shields.io/badge/UI-React%20%2B%20TypeScript-e02977?style=flat-square&logo=react&logoColor=white">
  <img alt="Content engine V10" src="https://img.shields.io/badge/Writing-V10%20Human%20Voice-c9236d?style=flat-square">
  <img alt="Local captions" src="https://img.shields.io/badge/Captions-Zero--Provider%20Local-8f40b6?style=flat-square">
  <img alt="Local first" src="https://img.shields.io/badge/Architecture-Local--First-2ea86e?style=flat-square">
</p>

<p align="center">
  <a href="#the-single-page-experience">Interface</a> ·
  <a href="#what-reelstudio-does">Features</a> ·
  <a href="#how-a-reel-is-made">How it works</a> ·
  <a href="#get-started-on-windows">Get started</a> ·
  <a href="#privacy-rights-and-credits">Privacy &amp; credits</a> ·
  <a href="docs/README.md">Docs</a>
</p>

---

## The single-page experience

ReelStudio runs as one continuous blush-silk local web app — no scattered tabs, no cluttered dashboards:

<p align="center">
  <img src="docs/assets/reelstudio-ui-flow.svg" alt="ReelStudio three-section single-page interface: Generate, Creating your reels, and Previous reels library with Captions and Credits overlay." width="100%">
</p>

| Section | What happens there |
|---|---|
| **1 · Generate** | Switch smoothly between **Automatic** and **Custom** mode (language, category, format, tone, background mode), choose `1` or `2` reels, check live engine readiness, and click **Generate reels**. |
| **2 · Today's reels** | Smooth auto-scroll into the **glass progress clock** centered on the flowing pink silk ribbon with a live 10-stage timeline, followed by side-by-side **muted autoplay 9:16 cards** with Approve / Reject, component Regenerate, Music picks, Feedback modal, Download, and the **`Captions and Credits`** overlay trigger. |
| **3 · Previous reels** | Continuously moving video-first library of approved, downloaded Reels with date filtering, **Reel details** popup, nested **`Captions and Credits`** overlay modal, one-click copy actions, and MP4 download. |

> **Built-in guardrails:** Action warnings and blocks appear immediately as a centered rose-glass overlay popup (never buried in the footer), success confirmations float as a bottom-center toast pill, and approved-Reel download state syncs across browsers (Chrome, Edge, etc.) through local SQLite.

---

## What ReelStudio does

| Capability | Current behavior |
|---|---|
| **Creative writing (`V10`)** | Generates original **English**, **Roman Hindi**, and **Hinglish** Reels using `phase26-engaging-v10` ([`config/creative.yaml`](config/creative.yaml)) — intimate, direct, 8–18 word human voice with anti-LLM-cringe scoring ([`quality.py`](src/reelstudio/creativity/quality.py)). Instant 1-line rollback to `v9`, `v8`, or `v7`. |
| **Continuous fresh backgrounds** | Multi-provider discovery (Pixabay, Pexels, Wikimedia Commons, Openverse, NASA, Internet Archive, Coverr, Unsplash) with cooldown memory, duplicate prevention, and creative visual transformations. |
| **Indian-first music discovery** | Feeds live **Apple Music India Top Songs** charts into semantic curation + live Apple iTunes verification. Prioritizes **Hindi (Bollywood & Indian Indie)** → **Telugu & Tamil** → **trending modern English Reels hits only** (even for English Reel text). Blocks cartoon/novelty/rap mismatches on quiet moods and guarantees **3 distinct songs** on regenerate. |
| **Local trend captions** | **100% zero-provider** local engine ([`local_captions.py`](src/reelstudio/creativity/local_captions.py)) reads concrete semantic cues in each Reel's text and produces **3 distinct Instagram-ready captions** (minimal emoji-free hook, expressive line with 1 mood-matched emoji, conversational share/reply spark) with anti-repetition rotation. |
| **Attribution & credits** | Deterministic policy engine ([`attribution.py`](src/reelstudio/media/attribution.py)) classifies every rendered background (`NOT_REQUIRED`, `REQUIRED`, `REQUIRES_LINK`, `REVIEW_REQUIRED`, `USAGE_NOT_PERMITTED`) and formats a **polite, formal 2-line acknowledgment** plus structured credentials and distinct links (`Photo page`, `Unsplash`, `License link`, etc.) ready to paste into post descriptions. |
| **Overlay modals** | **`Captions and Credits`** opens as a sleek glassmorphic overlay on both **Today's reels** and **Reel details** (`Escape`, backdrop click, or `×` closes only the top layer). |
| **Component regeneration** | Independently regenerate **Music** (fresh 3 tracks, zero video re-render), **Background** (new asset + transform), **Transformation**, **Typography & placement**, or **Content** (fresh line + fresh captions). |
| **Strict review & rolling 5 GB cap** | Only the **latest revision** of each candidate is gated for Approve/Reject before the next batch (superseded regenerated revisions never block generation). Rejected MP4s are deleted immediately; approved Reels rotate oldest-first above `5000 MB` while preserving SQLite history and cooldowns. |
| **Cross-browser state sync** | Approved-Reel download tracking is persisted in SQLite (`web_downloads` + `POST /api/downloads`) so Chrome, Edge, and any browser window show the exact same *Today's reels* and *Previous reels*. |

---

## How a Reel is made

```mermaid
flowchart LR
    A["Generate reels<br/>(Auto / Custom)"] --> B["Brief & local<br/>knowledge context"]
    B --> C["V10 writing<br/>(EN · HI · HGL)"]
    C --> D["Clarity, anti-cringe<br/>& originality checks"]
    D --> E["Fresh multi-provider<br/>background + transform"]
    E --> F["Indian-first music<br/>+ Apple iTunes verify"]
    F --> G["Typography & 9:16<br/>FFmpeg render + QA"]
    G --> H["Local trend captions<br/>+ formal 2-line credits"]
    H --> I["Review in Today's reels<br/>(Approve / Reject / Regen)"]
    I --> J["Download & move to<br/>Previous reels library"]
```

1. **Write & filter.** Fresh candidates are created with `V10` (reference-grounded human voice, zero verbatim copying), checked for script integrity, normalized uniqueness, category fit, and anti-cringe quality.
2. **Acquire & transform.** The background engine searches external providers for fresh media, rejects duplicates/cooldown assets, applies a creative transformation recipe, and records full provenance.
3. **Render & verify.** Vertical `9:16` MP4s (`8–15s` dynamic duration) are rendered locally via installed Edge/Playwright + FFmpeg/FFprobe with full decode verification. Audio is **never** embedded.
4. **Match music, captions & credits.** Three real songs are curated and verified live (Hindi/Telugu/Tamil first), three captions are built locally with zero API calls, and polite formal credit blocks are resolved deterministically from license metadata.
5. **Review, save & post.** You explicitly approve or reject each latest revision, optionally submit detailed ratings (kept private), copy your caption + song + credit block, and post manually to Instagram Reels, YouTube Shorts, or Facebook Reels.

---

## Architecture

| Path | Responsibility |
|---|---|
| `src/reelstudio/creativity/` | `V10`/`V9`/`V8`/`V7` prompts, profile switcher, quality & anti-cringe checks, zero-provider `local_captions.py`, and caption store. |
| `src/reelstudio/media/` | Multi-provider background discovery, transformations, `attribution.py` credits policy, and `storage_policy.py` (5 GB rolling cap & latest-revision review gate). |
| `src/reelstudio/music/` | Live India chart ingestion, AI curation + Apple iTunes verification, genre mismatch guards, and cooldown memory. |
| `src/reelstudio/pipeline/` | Resumable generation pipeline and component-specific regeneration (`music`, `background`, `transformation`, `typography`, `content`). |
| `src/reelstudio/webapp.py` | Loopback HTTP API, media streaming (`206` ranges), SQLite state, `web_downloads` cross-browser sync, and export gates. |
| `web/src/ui/` | React + TypeScript + Vite single-page studio (`HeroSection`, `ReelsSection`, `ReelCardV2`, `CaptionsCreditsModal`, `PreviousReelsSection`, `ReelDetailsModal`, `FeedbackModal`). |
| `config/` | Versioned non-secret defaults (`creative.yaml`, `backgrounds.yaml`, `intelligence.yaml`, `pipeline.yaml`, etc.). |
| `tests/` | Unit & integration tests (captions, credits, V10/V9/V8 creativity, music discovery, storage & approval gate, webapp, ranking, originality). |
| `docs/` | Architecture, decisions, engine guides, operations, and historical validation reports. |
| `data/`, `references/`, `cache/`, `logs/`, `output/`, `temp/` | Local private runtime state and artifacts — excluded from Git. |

---

## Get started on Windows

### Requirements

- **Windows 11** (validated on Windows ARM64)
- **Python 3.12** and **Node.js / npm**
- **FFmpeg & FFprobe** (existing local install)
- **Microsoft Edge** (for typography measurement & rendering)

### Install (new checkout only)

```powershell
Set-Location C:\ReelStudio
py -3.12-arm64 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Set-Location .\web
npm ci
npm run build
Set-Location C:\ReelStudio
```

### Configure API keys (`.env.local`, ignored by Git)

Keep credentials strictly inside `C:\ReelStudio\.env.local`. Never commit, paste in chat, or overwrite an existing file:

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Content writing & music curation (Free Tier limits apply; no local daily cap). |
| `PIXABAY_API_KEY` | Pixabay photo/video discovery. |
| `PEXELS_API_KEY` | Optional Pexels background discovery. |
| `UNSPLASH_ACCESS_KEY` | Optional Unsplash photo discovery (attribution + link automatically generated). |
| `COVERR_API_KEY` | Optional Coverr video discovery. |
| `YOUTUBE_DATA_API_KEY` | Optional YouTube Trending Music India check & public research. |
| `GROQ_API_KEY` / `TAVILY_API_KEY` | Optional semantic analysis / web research. |

> **Captions require zero API keys.** Background discovery also supports keyless providers (Wikimedia Commons, Openverse, NASA, Internet Archive).

### Launch ReelStudio

```powershell
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe ui --port 8766
```

Open **`http://127.0.0.1:8766/`** in Chrome or Edge. Keep the PowerShell window open; press **Ctrl+C** to stop. (You can also run `.\scripts\Start-ReelStudio.ps1`, which defaults to port `8765`.)

---

## Privacy, rights, and credits

- **Local-first privacy:** `.env.local`, API keys, SQLite DBs, reference media/text, owner feedback, generated Reels, caches, logs, and `UI_assets/` stay strictly local and out of Git.
- **No automatic publishing:** ReelStudio never posts to Instagram, never embeds audio, and keeps recurring Task Scheduler generation disabled.
- **Background attribution:** No manual registration or form is needed for `"Paste credit with link in your post description"` — simply click the **Copy** button in **`Captions and Credits`** and paste the formal 2-line credit + links under your caption when uploading Unsplash / Wikimedia / CC-BY / Coverr Free API media. Pixabay / Pexels / NASA / CC0 assets don't legally require credit (an optional polite block is still provided).
- **Music metadata only:** Verify track availability and usage rights inside Instagram for your account and region before posting.

---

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
Set-Location C:\ReelStudio
git diff --check
```

Privacy check before committing:

```powershell
git ls-files -ci --exclude-standard
```

---

## Documentation map

| Guide | Contents |
|---|---|
| [Documentation index](docs/README.md) | All maintained references. |
| [Architecture](docs/ARCHITECTURE.md) · [Decisions](docs/DECISIONS.md) | Boundaries and design rationale. |
| [Project scope](docs/PROJECT.md) · [Progress](docs/PROGRESS.md) | Development status & evidence history. |
| [Owner guide](docs/operations/owner-guide.md) · [Local web guide](docs/operations/local-web.md) | Daily operation, recovery, and UI notes. |
| [Open issues](docs/operations/open-issues.md) | Production-readiness & long-term trial gates. |

## Known limitations

- Automated writing, music-match, and originality checks remain heuristics — owner review before posting is always part of the workflow.
- Research recency, broad internet originality, background rights authorization, Instagram audio availability/rights, and a sustained 14-day daily-use trial remain open operational items.
- Recurring scheduled generation is disabled; no automatic publishing integration exists.
- No repository-level software license file is currently present.
