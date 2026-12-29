# Phase 19: end-to-end pipeline

## Status

Completed for development and owner-approved on 2026-12-26; checkpointed at `bff4652` on
`origin/main`. Phase 20 is implemented and pending owner visual/functional review. See
`../operations/local-web.md`.

## Architecture and dependencies

The orchestrator composes established ReelStudio interfaces; it does not add another content, renderer, music or ranking engine. A versioned session stores configuration, mode, stage summaries and idempotent operation events in the ignored `data/intelligence.sqlite3` database.

The stage order is:

1. Persist preflight and execution mode.
2. Read local Knowledge Base status and relevant, corroborated, unexpired non-Meta cached research memory. Missing or weak research falls back to evergreen local guidance.
3. Load existing usable candidate inputs or generate a bounded batch through the configured provider.
4. Reject invalid language/script, unusable candidates, duplicates and pre-render quality failures before rendering.
5. Create a Creative Direction brief, select a suitable local background and retain provider/source/license provenance, then request a named-song recommendation and alternatives from the local catalog.
6. Run pre-render quality and local originality checks; shortlist with Phase 18 ranking.
7. Render only shortlisted candidates, bind renderer evidence, inspect post-render quality and full-decode evidence, and apply at most one targeted typography correction per applicable candidate.
8. Rank/select up to two candidates with diversity and hard eligibility gates.
9. Save session/candidate/revision packages, silent MP4s, preview frames and manifests; write the private gallery and stage report.

Research does not require live search on each run. Meta analytics are not used. The pipeline does not upload reference media. English, Roman Hindi and Hinglish are generated in Latin script.

## Execution modes

```powershell
# Inspect the resource plan; no generation or render
reel pipeline plan --mode evaluation --live
reel pipeline plan --mode production

# Run fresh, bounded live generation (three requests max by default)
reel pipeline run --mode evaluation --live

# Run from already saved usable candidates, with no provider request
reel pipeline run --mode evaluation --saved-only

# Continue an interrupted persisted session
reel pipeline resume <session-id> --live

# Recreate/open a private review gallery
reel pipeline gallery [session-id]
```

The default generation target is nine candidates (three each in English, Hindi/Roman Hindi, and Hinglish). `config/pipeline.yaml` bounds candidates, shortlist, render count, final count, correction attempts and rerenders. ReelStudio-local Gemini daily request/token ceilings are currently disabled; the local ledger still records requests, reported usage, and uncertain reservations, while Google's Free Tier quotas remain authoritative. A stable per-session/language task key, content run records and saved events prevent a completed batch from being requested again. Successful encoded render paths and hashes are retained and full-decode checked before reuse. The web worker automatically resumes saved work after repeated HTTP 503 responses up to three times; persistent outages and provider quota responses remain external blockers.

`--saved-only` never fabricates mock candidates; if no saved usable candidates exist, it creates a persisted insufficient-candidate result and private report. Production mode requires an accepted, production-authorized local background and fails closed otherwise. Evaluation packages remain labelled evaluation-only. They are silent; song recommendations contain searchable metadata but do not prove Instagram availability or usage rights.

## Output contract

Each selected session/candidate/revision package contains a 1080?1920 silent MP4, a representative JPEG frame, and `manifest.json` with final text, language/category, background provenance, typography, music options, ranking, quality/originality evidence, production eligibility and warnings. Package writes use temporary files followed by replace. Session evidence is under `references/reports/pipeline/phase19-review/<session-id>/`; the review index is `references/reports/pipeline/phase19-review/index.html`. All generated media, databases and reports are Git-ignored.

## Evaluation results

Fresh live session `06fb756d-9ddd-4c12-bad4-6113e71bc205` completed through the full pipeline. The first request was denied by the restricted sandbox before HTTP; that reservation was reconciled by existing pre-inference handling. Resume through the authorized native execution path reused the same saved session and successfully completed three sequential Gemini requests. No credential was printed or logged.

- Generated: 9; locally rejected: 4; shortlisted: 3; rendered: 3; selected for evaluation: 2.
- Provider: configured eligible Gemini `gemini-3.5-flash-lite`; 3 successful reservations; 3,313 reported input tokens and 1,225 output tokens.
- The three renders used two moving-footage backgrounds and one static photo; no animated-photo render was selected in this pilot. Both selected packages are evaluation selections, not production-ready outputs. The tested local background pool has no owner-accepted production authorization.
- The separate offline session `979be3ed-8604-476e-84a8-efe4f514125e` used nine saved candidates, zero provider requests, rejected two, rendered two, and selected two.
- A small number of local candidates could not produce a brief; three failure/brief diagnostic events are persisted. No targeted corrective rerender was triggered by this sample, so correction success is not claimed here.
- The run uses cached research only when current local memory and evidence corroborate it. Phase 13/14 research-quality limitations still apply.

Additional expenditure was $0. No paid service, new dependency, media download or model download was used.

## Recovery and production boundaries

The live pilot demonstrated persisted session recovery after a pre-HTTP network permission denial and did not repeat already-completed language batches. The final render stage reused persisted shortlist and render events. Automated unit tests cover config bounds, operation-event upsert, saved-only no-fabrication, and production preflight. The pilot did not contain a targeted correction, so an end-to-end correction/reassessment case is still needed. The Phase 18 six-case correction benchmark remains incomplete.

Production eligibility is distinct from quality score. No evaluation-only asset is promoted, no missing permission is inferred, and an incomplete/uncertain originality or quality assessment remains visible. Song metadata is not rights clearance. No Instagram auto-publishing, schedule, automatic music attachment or full Phase 20 output management exists.

## Validation

Final native Windows regression passed 421 tests in 70.53 seconds with existing FFmpeg/FFprobe. Ruff lint and 150-file formatting checks passed; `git diff --check` and Git privacy checks passed. The tools were discovered through process-scoped configuration and were not reinstalled. The full Phase 23 system validation remains required.

## Final refinement and integration evidence (2026-12-26)

The prior final-verification section above is superseded by this refinement. Current operation
state uses idempotent upserts; a separate append-only event history retains state transitions such
as failed then completed. Candidate lifecycle reporting distinguishes generated, rejected,
validated, shortlisted, rendered, corrected, evaluation-selected and production-eligible states,
with ranking rationale for candidates outside the shortlist. Selected-package reporting separates
technical failures, creative warnings/failures, originality decisions, missing evidence and
production authorization gates. A passing aggregate technical/creative result does not erase a
production blocker; the packages remain evaluation-only.

The fresh offline saved-only run `c26d9ca0-c371-4f92-9868-06f693153dbc` completed in 38.769s with
nine saved candidates, three shortlisted, two rendered and two selected; provider requests were
zero. The third shortlisted render was rejected by static-photo frame-consistency validation (mean
absolute frame difference 1.2987; 14.89% of pixels changed above threshold 3), so it was not
packaged. Measured active stage work was 28.324s (two renders 16.358s and 7.364s, two post-render
assessments 1.440s and 1.432s, about 0.56s brief preparation, 0.129s shortlist, 1.046s package).
The earlier live session's 988.441s elapsed time includes interrupted/recovery wall time. Its
original per-stage render/assessment durations were not captured; its currently reconstructable
active time is 18.368s and is incomplete, not comparable with the fresh measured run.

### Phase 22 static-validation recheck

The owner’s Phase 22 reliability refinement reproduced the static false-positive mechanism with
an identical-frame H.264 fixture: an I/P reconstruction comparison can differ even though source
pixels do not. Static validation now samples exact-index P frames within one GOP, keeps the 1.5
mean-difference failure bound and treats changed-pixel fraction as diagnostic. The former rejected
MP4 is unavailable for re-probing. A current saved-only run passed three renders, including the
static case, and retained full FFprobe/full-decode validation; two within-GOP static mean deltas
were 0.0033. A separate actual-motion fixture still fails static mode. See
`../operations/reliability.md` for the synthetic controls, timings and remaining limits.

### Background modes and provenance

Mode validation session `4e6f8c4d-b7cb-410e-b5e1-c4444834a968` explicitly requested each of
`static_photo`, `animated_photo` and `moving_footage`. Each output is 1080x1920 H.264, 8.2s and
passed FFprobe, full FFmpeg decode and the renderer's post-render quality checks. The three-mode
gallery includes playable local files, preview frames, asset identities/hashes, provider/source,
license/creator fields when present, review and authorization status, originality and
ranking/production gate. A persisted event records the manifest SHA-256 after JSON/identity
validation and confirms its render hash matches the actual encoded file.
This confirms integration by explicit mode requests; it does not establish autonomous mode
selection coverage.

Available background data is propagated as structured fields from the local library through
`BackgroundDirection`, briefs, composition and render metadata, quality evidence, ranking and
package manifests. A missing value stays missing. Source URL/license labels do not imply
permission. These selected local assets remain `not_authorized_pending_owner_acceptance`; no
production-eligible alternative exists, so production preflight and replacement remain blocked.

### Targeted correction cases

- **A — layout:** controlled session `correction-fixture-709de276` intentionally asked the layout
  planner for an impossible large-text placement. Planning rejected the initial attempt before
  encoding. The integrated pipeline lowered the target, maximum and fit floor, rendered the
  corrected version and passed post-render bounds/safe-area and technical checks. The correction
  is marked verified after two render attempts. Since the first attempt produced no MP4, the review
  shows the failed layout plan alongside the corrected playable MP4, not a fabricated before-video.
- **B — music:** controlled session `edaaf98c-5de6-4a1a-9aab-f7527eb23966` supplied synthetic
  heartbreak/low-energy metadata to a humor case. The local catalog returned “Adventure of a
  Lifetime” by Coldplay with editorial mood metadata “playful, bright, lively”; `music.named_recommendation`
  and `music.compatibility` both passed. The previous silent MP4 path was reused and no rerender or
  provider request occurred. Audio, Instagram availability and rights were not checked.
- **C — blocked background:** the correction planner requested a background replacement, but the
  library had zero owner-accepted, production-authorized local alternatives. The session records
  `blocked`, with no render/export and no bypass.

These controlled cases are limited evidence for three specific pathways; they do not replace the
broader six-case correction benchmark. Case A corrects a pre-encoding layout-plan rejection, not a
previously encoded clipping artifact. Music matching is metadata-based. No correction establishes
general creative quality or production readiness.

### Recovery, backend services and limits

The live session retained completed per-language generation batches after pre-HTTP sandbox denial;
resume used the same session and made three successful Gemini calls, without a duplicate generation
batch. Existing render reuse requires the saved path, size, SHA-256 and full-decode check. Append-only
history preserves retries even though current operation state has one row per idempotency key.
Local services expose plan/run/resume, structured session status/candidate lifecycle, selected
package manifests and explicit background-mode validation. CLI adds `validate-corrections` for the
local music and production-blocker fixtures. Phase 20 still needs UI/HTTP interfaces for live
progress, approval/rejection, download authorization and user-requested regeneration; scheduling is
Phase 21. Performance rewriting is Phase 22, broader calibration and production readiness are Phase
23, and feedback learning is Phase 24.

Reported additional expenditure remains $0. No additional AI/provider request, media download,
music audio retrieval or dependency was used in this refinement. The pipeline still lacks reliable
semantic background understanding, aesthetic judgement, audio analysis, rights verification and
comprehensive originality/quality calibration. The private gallery is
`references/reports/pipeline/phase19-review/index.html`. Final native Windows regression passed
426 tests in 70.15s; `ruff check src tests` passed; all 150 source/test files passed the formatting
check; and `git diff --check` passed. Private artifacts and credentials are ignored, and no tracked
ignored artifacts were found. This historical verification is superseded by the Phase 19 approval
and checkpoint recorded in `docs/PROGRESS.md`; Phase 20's current status is in
`docs/operations/local-web.md`.
