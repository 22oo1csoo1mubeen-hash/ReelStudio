# Reliability and performance — Phase 22

**Status (2026-12-27): completed, validated and owner-approved; the authorized checkpoint is being prepared.**
Phase 21 is pushed at `a296ecdf4119dba97ef16472d017690d4d9726f9`. Recurring generation remains
disabled. No Phase 23 implementation has started.

## Implemented in this review

- `reel reliability health` checks Python, FFmpeg/FFprobe resolution, a read-only SQLite
  `quick_check`, persisted running/interrupted session markers, Windows Task Scheduler status,
  provider credential *presence* only, and free disk space. It makes no provider request and never
  returns credential values. A missing/expired pipeline lock is reported separately from DB rows
  still marked running; it does not resume or clear a session.
- `reel reliability storage` measures bytes and file counts under data, cache, output, logs and
  private reports, plus drive capacity/free space. It does not propose private reports for cleanup.
- `reel reliability recovery` is a read-only session/lease preview. It reports process presence,
  last persisted stage, output-directory state, terminal failed-session count and a conservative
  disposition. Empty-event sessions are labeled with uncertain external outcome; the command does
  not modify history, retry requests or clear reservations.
- `reel reliability cleanup --minimum-age-hours 24` previews only recognized temporary suffixes
  under fixed `output/` and `cache/` roots. Deletion requires both `--apply --confirm`, takes the
  shared pipeline lock, re-inventories, rechecks file size/mtime, and retains locked or changed
  files with a failure record. No real workspace file was eligible at review time.
- `PipelineEngine.run` now fails before taking its generation lock if less than **256 MiB** is
  available. The fixed reserve is a conservative local guard, not a predicted output size. It does
  not delete anything. The low-space fixture verifies that a protected file remains untouched.
- `reel reliability backup --destination <new-directory>` uses SQLite's online backup API for
  `data/intelligence.sqlite3`, checks `PRAGMA quick_check`, copies the allowlisted local config
  files, writes SHA-256 entries, and writes the manifest last. Existing destinations are refused.
  `.env.local`, credentials, downloaded media and references are excluded.
- `reel reliability restore-test --backup <directory> --destination <new-directory>` verifies
  file hashes and SQLite integrity and restores only into a new isolated directory. It refuses an
  existing destination and cannot target the active project root.
- Pipeline stage transitions are recorded in private `logs/pipeline.jsonl` as JSON Lines. The
  rotating handler is bounded to 2 MiB per file and three rotated files. Only session ID, stage,
  status and selected numeric duration/request fields are logged; arbitrary payloads, candidate
  text, operation keys and credential values are omitted. `logs/` is Git-ignored.
- Static-photo validation asks FFprobe for picture types and compares exact-index P frames from
  the longest single GOP, retaining the 1.5 full-resolution mean-difference bound. A complementary
  first/middle/last GOP structural check compares blurred quarter-size frames at a 2.0 bound. The
  controlled identical high-detail fixture measured 1.0326; a slow one-pixel-per-GOP shift measured
  3.1279â€“6.3684. Full FFprobe and FFmpeg decode checks remain enabled.

## Static-photo root cause and evidence

The Phase 19 record reported mean absolute difference **1.2987** and **14.89%** of pixels changing
by more than three code values. The rejected encoded file was not retained, so its exact frame
types cannot now be re-probed. A synthetic control with identical, high-detail raw frames encoded
with a one-second GOP reproduced the mechanism: the former start/middle/end comparison crossed
H.264 reconstruction states and reached mean difference **4.341** with **87.76%** of pixels over
three code values despite identical source frames. The P-frame comparison within one GOP passed.

The current saved-only pipeline rendered and technically validated the static case that the older
run had rejected. Its two within-GOP predictive-frame mean deltas were **0.0033** and its changed
fractions were **0.0**. A separate encoded fixture with an actual horizontal scene shift still
fails static validation. A second cross-GOP structural check compares quarter-size blurred frames
at matched positions from the first, middle and last GOP. A controlled high-detail identical-frame
fixture measured **1.0326** reduced-frame mean difference across GOPs; a one-pixel-per-GOP slow
shift measured **3.1279–6.3684**. The added **2.0** reduced-frame motion bound rejects that slow
shift while the original **1.5** full-resolution within-GOP bound stays unchanged. The same saved
candidate passed static-photo, animated-photo and moving-footage integration validation. All three remain evaluation-only and
`production_eligible=false` because the background authorization gate remains unchanged.

## Performance and resource measurements

| Workload | Saved candidates | Rendered | Selected | Provider requests | Active pipeline time | Wall time |
|---|---:|---:|---:|---:|---:|---:|
| Phase 19 saved-only record `c26d9ca0-c371-4f92-9868-06f693153dbc` | 9 | 2 | 2 | 0 | 38.769 s | 38.769 s |
| Phase 22 saved-only run `3c2cf3e2-4f4f-4be9-8edc-caf78dc4f008` | 9 | 3 | 2 | 0 | 40.262 s | 41.026 s |

These runs are **not a valid before/after speed comparison**: Phase 22 completed one additional
render because the static false rejection was removed. The Phase 22 render durations recorded by
the pipeline were 16.313 s, 9.556 s and 7.403 s (33.272 s combined); shortlist took 0.125 s and
packaging 0.986 s. Per-candidate brief/background/music preparation was 0.035–0.066 s. Other stage
durations are not consistently persisted, so their costs are unknown.

At the local measurement, free space was **259,464,310,784 bytes**; data was **33,246,542 bytes**,
cache **15,041,690 bytes**, output **0 bytes**, logs **4,048 bytes**, and private reports
**837,851,682 bytes**. Reports include years of ignored galleries and evaluation media; these are
inventory measurements, not a cleanup target. A consistent copy of the current 26,144,768-byte
SQLite DB passed backup and isolated-restore `quick_check` without overwriting the active DB.

The initial benchmark did not capture resource telemetry. The final refinement added a native
Windows process-tree sample and a separate 200 ms temporary-pattern sampler; see the final evidence
section below. No rendering encoder settings, AI budget, provider behavior or background selection
were changed for speed. No cache optimization was added because the repeated workload did not
identify a justified cache improvement. Existing session resume and hash/full-decode render reuse
remain in place.

## Health and persistence observations

Native health inspection resolved Python 3.12.9, installed WinGet FFmpeg/FFprobe and passed
SQLite `quick_check`. The recurring Task Scheduler task was unregistered/disabled. Provider status
means only that a variable name/value exists in `.env.local` or the process environment; validity,
quota and token expiry are not checked. The database has **nine** sessions still marked running or
interrupted while no active operation lease is present. Health reports `review_required`; it does
not guess which session is safe to resume or clear. Review with the existing pipeline session
commands before manually resuming an old session.

The native Windows power API returned `Offline`; therefore no AC-connected timed task was
registered or tested. Phase 21's completed offline test and status-only timer remain the only
scheduler evidence. The daily AC-only task remains disabled.

## Validation completed and remaining gaps

The focused reliability tests cover consistent backup, corruption detection, credential omission,
log redaction, low-space blocking, safe recovery preview/resumption, explicit stale-temp cleanup,
locked-file reporting, local budget diagnostics and encoded static/slow-motion H.264 behavior. The
initial 453-test regression is historical; the final refined suite result is in the latest entry
below. Native FFmpeg/FFprobe were resolved from the existing WinGet install with process-scoped
PATH. Ruff and frontend checks are documented in the latest progress entry. The repository-wide
`ruff format --check .` may still be blocked by the pre-existing `.pytest-phase17-focused` access
denial; `src`/`tests` are checked separately. Git privacy checks found no tracked ignored files.

Remaining limitations:

- no valid matched pre/post optimization timing exists: historical runs rendered different counts,
  and no identical pre-change benchmark fixture was retained;
- comprehensive stage timing for retrieval, originality, background preparation, quality,
  ranking, correction and packaging, plus UI/API latency;
- some operational fault classes (notably incomplete package and duplicate UI trigger under real
  browser interaction) are covered by existing phase tests or isolated tests rather than a new
  end-to-end Phase 22 fault campaign;
- measured temporary-file peak represents known temp-pattern files in one session directory; it
  does not include every operating-system temporary directory;
- provider token expiry is not stored locally, and validity is never tested by health checks;
- no workload-scaled disk estimator was added; 256 MiB is only the hard floor and cannot guarantee
  that an arbitrary candidate count will finish;
- the AC-powered one-time offline Task Scheduler timer test.

No frontend changes were needed for the reliability slice; existing Phase 20 design and polling
remain unchanged. Existing Vite Lucide directive warnings remain as previously documented. A
resumed pipeline timing bug was fixed: `elapsed_seconds` now means the current invocation, and
`session_age_seconds` separately records time since initial session creation.

## Windows commands

Run from the project root. Backups should be placed in a private, backed-up user directory outside
the repository. Do not place them in Git or send them to a cloud provider.

```powershell
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe reliability health
.\.venv\Scripts\reel.exe reliability storage
.\.venv\Scripts\reel.exe reliability backup --destination "$env:USERPROFILE\ReelStudioBackups\backup-2026-12-26"
.\.venv\Scripts\reel.exe reliability restore-test --backup "$env:USERPROFILE\ReelStudioBackups\backup-2026-12-26" --destination "$env:USERPROFILE\ReelStudioRestoreCheck\backup-2026-12-26"
```

The restore-test destination must not already exist. It validates state but does not replace the
active database. Media assets, private references, reports and `.env.local` must be preserved
separately. Do not permanently clean generated or reference media based on the size report.

Safe maintenance commands:

```powershell
.\.venv\Scripts\reel.exe reliability recovery
.\.venv\Scripts\reel.exe reliability cleanup --minimum-age-hours 24
# Only after reviewing the preview:
.\.venv\Scripts\reel.exe reliability cleanup --minimum-age-hours 24 --apply --confirm
```

`recovery` is a read-only preview. Resume one reviewed local session with
`reel pipeline resume <session-id> --saved-only --no-open` only when saved-candidate evaluation is
intended. Do not use `--live` to settle an uncertain provider outcome. Cleanup acquires the shared
pipeline operation lock, re-inventories after acquiring it, checks candidate size/mtime again, and
unlinks only recognized temp names at least 24 hours old inside fixed `output/` and `cache/` roots.
It never scans `references/reports`, package files, libraries, DBs or backups. Locked or changed
files are reported as failures and retained.

## Phase 22 final-refinement evidence (2026-12-27)

### Controlled repeated benchmarks

The same saved Phase 17 candidate and its existing local backgrounds were run sequentially on the
same Windows laptop with no provider calls. Each mode-validation repetition rendered static-photo,
animated-photo and moving-footage output; all nine mode results passed technical/quality checks.
The full offline pipeline used `--saved-only` and in every repetition assessed nine saved
candidates, rendered three, selected two and recorded zero provider requests. Outputs are
evaluation-only. The battery status was `Discharging` during the native checks; a cold-boot/cache-
cleared run was not performed. The third mode pass was faster, consistent with warm file-system
cache, but no cold-versus-warm causal claim is made.

| Workload | Repeat wall seconds | Sampled tree CPU seconds | Sampled peak tree working set |
|---|---:|---:|---:|
| Three explicit modes, run 1 | 44.524 | 48.500 | 1,262,067,712 B |
| Three explicit modes, run 2 | 44.571 | 52.234 | 1,267,380,224 B |
| Three explicit modes, run 3 | 38.707 | 50.297 | 1,279,516,672 B |
| Full saved-only pipeline, run 1 | 42.391 | 55.953 | 1,331,863,552 B |
| Full saved-only pipeline, run 2 | 42.289 | 60.203 | 1,380,519,936 B |
| Full saved-only pipeline, run 3 | 42.554 | 56.844 | 1,331,216,384 B |

Mode render medians/ranges: static-photo **11.142 s** (9.899–11.736), animated-photo **15.136 s**
(14.418–15.340), and moving-footage **9.544 s** (7.266–9.582). Output sizes were respectively
390,207 B, 1,226,724 B and 3,198,726 B in all repeats. The full pipeline wall median was **42.391 s**
(42.289–42.554); process-tree CPU median **56.844 s** (55.953–60.203), and sampled peak working
set median **1,331,863,552 B** (1,331,216,384–1,380,519,936). Tree CPU can exceed wall time because
processes/threads run in parallel. Sampling used Windows process enumeration at 500 ms intervals;
short-lived processes between samples may be missed, so values are sampled observations.

Persisted full-pipeline stage records show the three render times per run at approximately
16.14–16.19 s, 10.44–10.66 s and 7.31–7.37 s. Post-render quality assessment was approximately
1.35–1.44 s per candidate. Brief/background/music preparation was 0.036–0.081 s per saved
candidate, shortlist 0.125–0.129 s and packaging 0.986–1.000 s. Render and quality work dominate
the measured local stages. No optimization was justified by these results; encoder settings,
mandatory full decode, provider budgets, content, media selection and quality gates were not
weakened. No performance improvement is claimed because there was no code-level before/after
optimization pair.

A separate 200 ms sample of one new three-mode session directory recorded a peak **3,198,726 B**
matching known temporary file names; the complete session artifact directory peaked at
**9,178,710 B**. This sampler included temporary files within that session directory, not every
operating-system temporary folder. The fixed-root stale-temp inventory found zero eligible files
under `output/` and `cache/` at review time. Isolated tests confirmed preview/no-delete, explicit
confirmation, active-lease blocking, size/mtime recheck and locked-file failure reporting.

### Session recovery disposition

At the initial inspection there were ten `running` rows and no active shared pipeline lease. Eight
IDs beginning `correction-fixture-` had three recorded operation-history entries each and ended at
the controlled `render_assess` failed or complete fixture; their output directory was not persisted.
They are test-fixture orphans and were not resumed or erased. One `ad299309-60fc-441d-a482-fc36e8b816fa`
record had no event or output state. It remains an orphan for owner review; it was not resumed.
There were no Gemini reservations in the relevant Pacific quota day, but no session ID is stored in
the provider ledger, so the recovery tool labels per-session provider correlation as unavailable.

The remaining real record, `9649b1ae-7722-46bf-ab1d-ed5a1cb9ad8b`, had stopped at a local
`brief_background_music` block before generation and had no associated provider reservation. It
was resumed once with the explicit saved-only CLI path. It completed under the same session ID,
processed nine already-saved candidates, rendered three, selected two, and recorded zero provider
requests. No other historical pending row was resumed. A controlled isolated regression also
simulates an interrupted session and confirms saved-only resume reuses the same ID and creates no
duplicate session.

The recovery preview now reports shared lease state and process presence, pending session status,
last persisted operation, output-directory presence, terminal failed-row count, and a safe
disposition label. It never mutates session or budget data. A resumed-run timing bug found during
this recovery was corrected: `elapsed_seconds` is now the current invocation duration, with
`session_age_seconds` separately reporting time since the original session creation.

### Diagnostics, provider failures, API response and backup

Native health checks resolved Python 3.12.9 and the existing WinGet FFmpeg/FFprobe, passed SQLite
`quick_check`, and reported nine pending rows after the one safe resume. No current pipeline lease
or running generation process was present. The scheduler was disabled and unregistered. On the
current Pacific quota day `2026-12-26`, the local Gemini ledger reported **0/16 reservations**,
**0/20,000 estimated tokens**, no cooldown, 16 requests and 20,000 estimated tokens remaining.
Provider validity was not tested and token expiry is not stored. Health reports configured-secret
presence only and makes no provider call.

That 2026-12-26 health snapshot documents the prior local caps. On 2026-12-28, the owner directed
ReelStudio to disable its local daily Gemini request/token ceilings. The live ledger still records
usage and conservative failed-call reservations; Google's Free Tier quota and temporary service
availability remain in force. Repeated HTTP 503 now triggers automatic saved-session retry, bounded
to three recoveries per web worker.

Existing controlled tests cover Gemini bounded retry, HTTP 429, repeated HTTP 503 cooldown,
request/token budget stops, malformed structured responses, network permission denial, timeouts and
invalid/expired Meta credentials. The final expanded suite also checks stale shared leases,
interrupted render cleanup, active-temp cleanup blocking, locked-file retention, local recovery and
ambiguous external outcomes. No live provider fault was injected. Provider failure reservations
remain subject to the existing ledger policy; no reservations were cleared.

Loopback API timing used an isolated synthetic database and 30 requests per path. Status `/api/state`
was p50 **5.335 ms** / p95 **25.573 ms**; session history p50 **4.156** / p95 **29.226**; selected
Reel state p50 **4.632** / p95 **6.924**; a 64-byte media range p50 **3.085** / p95 **5.162**; and a
settings preference write p50 **2.826** / p95 **7.515**. These are synthetic loopback samples, not
owner-device production telemetry. The production UI was not redesigned. Biome, TypeScript and
Vite pass; two vendor Lucide `use client` directive warnings remain and no compatible dependency
change was justified.

Backup evidence includes a consistent SQLite online backup during concurrent isolated writes,
integrity validation, checksum-tamper detection, manifest path-escape rejection, isolated restore,
refusal to overwrite existing destinations, and credential exclusion. The live database backup
and isolated restore had previously passed `quick_check`; no restore targeted the live database.
Recoverable content is the SQLite state plus only the allowlisted non-secret YAML/JSON config
files listed in `_CONFIG_FILES`; reference media, downloaded libraries, generated Reels, reports
and `.env.local` need separate private backups.

### Final validation and remaining manual action

Final native Windows regression coverage passed **465/465 collected tests** across bounded groups
with FFmpeg/FFprobe available: 181 + 86 + 15 reliability tests (14 in-module and the cross-GOP
fixture separately) + 129 + 54. Several combined invocations ended in `KeyboardInterrupt` at that
last fixture, while it passed in two standalone runs; this execution limitation is recorded rather
than hidden. Ruff lint passed and all **162** `src`/`tests` Python files passed formatting checks.
Frontend Biome lint, TypeScript typecheck and Vite build had passed earlier in this refinement.
`git diff --check` and Git privacy checks are being rerun after these documentation changes.
Additional expenditure remains **$0**.

AC timer validation remains unavailable: Windows reported battery `Discharging` at 72% and no AC
power. When connected to AC and signed in, run from `C:\ReelStudio`:

```powershell
.\.venv\Scripts\reel.exe schedule test-task --delay-minutes 2
.\.venv\Scripts\reel.exe schedule status
```

Confirm the printed one-time task executed with `LastTaskResult=0` and the saved-only occurrence
records zero provider requests; then remove exactly the printed temporary task with its printed
`schedule remove-test-task "<task-name>" --confirm` command. This does not enable recurring
generation or change power settings. Do not run the test while on battery. Phase 22 is owner-approved
with this limitation documented; Phase 23 is authorized after the checkpoint.

## Owner-mandated Phase 23 backlog (not started)

### Fresh content

- Normal Generate Reels must invoke genuinely fresh generation; evaluation candidates cannot be
  presented as new. Strengthen exact/near duplicate prevention and natural, meaningful English,
  Roman Hindi and Hinglish writing while preserving Latin-script production text.

### Background originality

- Investigate generated backgrounds within zero-cost and laptop constraints; creatively transform
  appropriately licensed assets through grading, lighting, composition, reframing and subtle motion.
  Improve text/background compatibility and avoid repetitive stock-footage appearance. Preserve
  provenance and rights; transformation alone does not grant ownership.

### Creative and production validation

- Improve typography/aesthetics and music/content/background compatibility; reassess research
  relevance; complete the six-case correction benchmark; validate fresh UI and scheduled
  generation; resolve authorization/production eligibility; conduct multi-day end-to-end validation
  and collect owner feedback on actual Reels.

Creative transformations do not establish originality, ownership or usage rights. Do not start
Phase 23 until explicitly authorized.
