# Phase 20: local web application and output management

## Status

Implemented, visually reviewed, owner-approved and checkpointed at `ea4cae4` on `origin/main` on
2026-12-26. Phase 19 is completed, approved and checkpointed at `bff4652`. Phase 21 scheduling is
completed and owner-approved for development; recurring scheduling is disabled until the owner
explicitly activates a recurring task. See [Automatic scheduling](scheduling.md)
for current status, controls and exact PowerShell commands.

## Local startup

The frontend is built with Node.js and served by the existing Python CLI/API process. From
PowerShell in the repository root:

```powershell
Set-Location C:\ReelStudio\web
npm ci
npm run build
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe ui
```

The command binds to `127.0.0.1:8765` and opens the browser. Stop it with `Ctrl+C`. Use
`reel ui --no-open --port 8766` to keep the browser closed or choose another supported local
port. If the existing FFmpeg install is not visible to the current PowerShell process, set
`REELSTUDIO_FFMPEG_BIN` to its existing `bin` directory for that process; no software reinstall
or machine-wide PATH change is required.

## Frontend and API

`web/src/ui` contains the React/TypeScript app and project CSS. Vite builds `web/dist`; no
external fonts, client-side provider calls, hosted assets or added Python package are used. The
app is one naturally scrolling page with responsive Reel cards, generation controls, saved
history and modal review panels. Video uses native controls, a 9:16 container and
`object-fit: contain`.

The “Details and provenance” control opens a viewport-level dialog rendered outside the Reel
grid. Expanding provenance does not add content to either card, so neither player nor its sibling
changes position or size. “View alternatives” uses the same overlay pattern, so opening the song
list also leaves both players in place. Close either panel with its close button. Small interface
labels and supporting text use slightly larger type for readability.

The visual refinement uses the installed Windows Book Antiqua family for editorial headings and
Segoe UI for interface text. Pink and lavender ambient light is concentrated around the title,
generation controls and Reel area. Buttons, fields, cards, menus and dialogs use coordinated
hover/press/entry transitions. A centered ReelStudio veil appears on initial load/reload until
local state is ready, then fades away. Slow ambient glow, a floating accent mark and real readiness
indicator movement make the page feel active without faking pipeline activity. The existing
`prefers-reduced-motion` rule shortens the animations and transitions for users who request less
motion.

`src/reelstudio/webapp.py` hosts static files and a small `ThreadingHTTPServer` API on loopback.
It calls `PipelineEngine`/`PipelineStore` rather than reimplementing creative or render logic.
Additive tables in the ignored `data/intelligence.sqlite3` persist UI defaults, review decisions,
idempotent run request IDs and revision lineage. The pipeline's own session events and package
manifests remain the source of truth for generation progress and saved outputs.

Key routes are:

| Route | Purpose |
| --- | --- |
| `GET /api/state` | Read real readiness, preferences, sessions and saved packages |
| `GET /api/sessions/{id}` | Read one persisted session and lifecycle |
| `POST /api/runs` | Start a validated, idempotent pipeline session |
| `POST /api/sessions/{id}/resume` | Resume saved work; live inference must be an explicit JSON boolean |
| `POST /api/preferences` | Persist supported local defaults |
| `POST /api/reviews` | Persist creative approval/rejection and append pipeline history |
| `POST /api/regenerate/music/{candidate}/{revision}` | Create a local music-only revision and reuse its silent MP4 |
| `GET /api/media/{candidate}/{revision}` | Stream a saved MP4 with byte-range support |
| `GET /api/export/evaluation/{candidate}/{revision}` | Download an explicitly evaluation-only package |
| `GET /api/export/production/{candidate}/{revision}` | Export only when saved backend production gates pass |

The API caps JSON bodies, validates IDs and supported preferences, checks browser origin for
mutations, prevents arbitrary filesystem access, and does not return credentials. It does not
configure permissive CORS. Evaluation exports carry an `evaluation-only` response header and
filename. Production downloads recheck saved mode, selection and eligibility in the backend.

## Supported controls and boundaries

- Automatic and custom run modes; one or two Reels only. New runs use fresh provider generation by
  default through the existing pipeline and provider budget controls. Saved-candidate reuse is
  available only when the user selects **Offline evaluation with saved candidates**. The selected
  mode is persisted in session provenance and shown in current-run and history views. A failed
  fresh run remains resumable and never substitutes saved evaluation candidates.
- Custom language, category, writing format, tone and background mode only where the pipeline has
  supported preferences. Settings persist those supported defaults locally; they do not expose
  API keys or claim to save unsupported music, typography or resource-limit settings.
- Persistent stage-based status, saved counts, elapsed time, warnings, failure state and resume.
  Progress has no fabricated percentage. Browser refresh reads the same session; it does not start
  a new run. The pipeline currently has no safe immediate cancellation operation.
- Review buttons record creative approval or rejection and retain prior versions. Approval does
  not clear background rights, establish music rights or make an evaluation package production
  eligible.
- Music recommendation regeneration uses the local catalog and creates traceable revision
  lineage without rerendering the silent MP4. Content, background, typography/layout and complete
  regeneration are shown with their current blockers; no fake success response is returned.
- Background provenance review requires explicit rights confirmation and existing evidence; it
  cannot grant permission based on visual approval alone. Existing evaluation assets remain
  evaluation-only unless every backend eligibility condition independently passes.
- Previous outputs come from saved manifests, support status/date filters and load-more, and are
  never silently deleted. Downloading does not mark an item published. Publication integration is
  not implemented.
- Scheduling was not implemented in Phase 20; the owner separately authorized Phase 21 after this
  checkpoint. No recurring task is active as part of the Phase 20 application.

## Validation and browser evidence

The implementation uses the existing Windows Python/FFmpeg environment and a disposable test
database for synthetic approval/rejection browser actions. Actual saved-only generation, playback
and music revision were also checked against the local persisted pipeline. Final exact Python,
Ruff, Biome, npm and browser results are recorded in `docs/PROGRESS.md`. Biome's lint scope is
the TypeScript/React source. ESLint's current TypeScript parser rejected the project's existing
TypeScript 7 version, so Biome was added as one free dev-only tool without changing the compiler.
Lint covers the TypeScript/React sources; CSS lint/formatting is not enabled. Media-caption lint is
disabled because generated MP4s are intentionally silent and the same on-screen text is exposed as
accessible HTML. No formatting was added to the lint command. The Vite build completes with two
non-fatal Lucide module-level `use client` directive warnings.
Private screenshots and evaluation artifacts are under the ignored
`references/reports/webapp/phase20-review/` directory.

## Known limitations

This is a local review and output-management surface, not a production publishing app. Only
music-only regeneration currently has an implemented targeted path; the remaining menu choices
explain the blocking inference, authorized asset or render capability. Cancellation, scheduling,
publication confirmation, account authentication and production-authorized assets are absent.
Provider usage is session data when the pipeline reports it; additional financial expenditure is
not measured per session. Render and creative assessments retain the documented Phase 17/18/19
limitations. Manual verification of named-track availability and rights remains necessary.

The Phase 23 audit traced the previous repeated-content behavior to saved-only defaults in the
React UI and API, which passed `saved_only=True` to the pipeline without an explicit offline choice.
Those defaults are corrected. A newly created run now defaults to fresh provider generation, while
saved-candidate evaluation requires the explicit offline option. A first real browser pilot created
a new session and received three fresh English candidates from Gemini; the next Hindi request
returned HTTP 503 and the session stopped resumably. The full multilingual browser pilot is still
pending provider availability. Do not describe this partial pilot as completed creative validation.

## Requirements carried into comprehensive validation

Phase 20 does not claim these end-to-end creative and production goals are complete:

- Verify fresh original content generation through normal UI operation; strengthen originality and
  repetition prevention.
- Improve natural, meaningful multilingual writing and matching across background, typography and
  named music recommendations.
- Evaluate zero-cost original-background creation where technically feasible and creative
  transformation of appropriately licensed assets.
- Establish production background authorization and independently verify music availability and
  usage rights before production use.
- Improve research evidence quality, complete the outstanding six-case correction benchmark and
  address static-photo frame-consistency reliability.

These remain gated requirements for Phase 23 comprehensive end-to-end validation. Existing quality,
rights and production-eligibility checks remain in force.

## Deferred work

- Phase 21: automatic daily scheduling.
- Phase 22: reliability and performance optimization, including recovery and resource behavior.
- Phase 23: broader technical, production-readiness and creative-quality validation/calibration.
- Phase 24: feedback-driven improvement.


## Phase 23 current integration update (2026-12-27)

Four normal website-started fresh sessions completed without saved-candidate substitution. The latest generated nine candidates across English, Hindi and Hinglish, selected a Hindi and a Hinglish Reel, and returned three named catalog track identities for each. API packages now include the music source/limitations, originality decision, local comparison counts, visual treatment and source/derived-render hashes. Music-only regeneration creates a child revision without acquiring audio; production export remains backend-blocked for evaluation-only backgrounds. Source, current visual review and remaining limitations are documented in `../history/phase23-validation.md`.
