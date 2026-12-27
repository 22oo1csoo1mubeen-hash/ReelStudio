# Phase 23 validation record

**Status (2026-12-27):** Conditionally approved for development completion and authorized for its
GitHub checkpoint; no production readiness or blanket creative/asset approval is implied. Phase 22 is completed and checkpointed at
`fac7c1d23295d9cf102b962e22d5cd035a0fb236` on `origin/main`.

**Latest refinement supersedes earlier interim counts and open-test notes below:** four independent
normal website-started fresh sessions generated 36 candidates; eight evaluation packages were
selected. The latest pair is one Hindi and one Hinglish Reel. Music-only regeneration now preserves
tone/format and returns named local catalog options; local originality evidence and source-to-render
transformation hashes are exposed on both packages. Native FFprobe plus full decode passed for the
latest two MP4s (H.264, 1080×1920; 9.0 s and 7.2 s). The AC-only offline Task Scheduler test fired
naturally and succeeded, and its temporary task was removed. Final bounded native regression passed
490 tests. Ruff lint/format, Biome lint, TypeScript, Vite production build, `git diff --check`, and
Git privacy checks passed. The private gallery remains the current owner-review surface. Phase 23
is available for owner review; the owner conditionally approved Phase 23 development completion.
All packages remain evaluation-only and Phase 24 is authorized after the Phase 23 checkpoint.

## Opening audit

The [current open-issue register](../operations/open-issues.md) records unresolved product and
operational gates; this file retains historical Phase 23 validation evidence, including
production gates, quality, reliability, usability, provider limits and deferred enhancements. It
was based on code and local runtime evidence. It separates fixed/verified items from open and
external blockers; the register is not a production-readiness sign-off.

## Fresh-generation defect and correction

The former UI checkbox initialized live mode as false, the API defaulted missing mode to false, and
the worker passed `saved_only=True`. A new UUID session therefore could reuse old evaluation
candidates while appearing to be a new run. Normal Generate now means fresh provider generation.
Saved candidates require the explicitly labelled offline-evaluation control. Conflicting mode
fields and invalid booleans are rejected. Session and package responses carry the selected mode;
current-run cards follow the newest session, and past packages remain in history. Failed fresh
sessions do not fall back to saved candidates. Resume uses the existing session and its persisted
mode.

Two independent Generate actions through the local Edge UI completed as fresh runs:

| Session | Candidates | Languages | Usable | Locally rejected | Rendered | Selected | Provider calls |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: |
| Fresh run 1 | 9 | English 3, Hindi 3, Hinglish 3 | 6 | 3 | 3 | 2 | 3 |
| Fresh run 2 | 9 | English 3, Hindi 3, Hinglish 3 | 7 | 2 | 3 | 2 | 3 |

Run 1 first obtained the English batch. Gemini then returned HTTP 503 for Hindi within the configured
bounded retry. One resumed attempt was denied before HTTP by the Codex sandbox and was reconciled
as pre-inference. After the provider cooldown, native Windows resumption of that same session
completed Hindi and Hinglish, reused the English batch, and rendered the saved fresh candidates.
Run 2 was launched from the ordinary UI with the offline checkbox unchecked. The browser-started
run completed without a saved-candidate substitution. This demonstrates the corrected default; it
does not establish consistent creative quality.

The selected packages are actual encoded silent evaluation Reels. Eight encoded files were checked
with FFprobe and full decode (six primary renders plus two correction rerenders). All were
1080?1920 and decoded successfully. Edge loaded all four selected package videos, reporting
1080?1920 and durations 6.2?8.2 seconds. No new backgrounds were generated or downloaded. The
selected backgrounds remain explicitly evaluation-only and pending owner acceptance/rights review.

## Creative quality and originality

The private gallery shows all four selected Reels and all 18 actual candidate texts, including five
locally rejected candidates. Across these two samples, 13 candidates passed local language/content
validation. That does not imply that every usable candidate is natural, emotionally strong or
publishable. The owner has not reviewed these outputs. The local originality engine now backfills
missing fingerprints from the private content store and compares generated, evaluated, rejected,
selected, exported and published lifecycle records plus the in-run batch. Its lexical, phrase and
creative-combination heuristics cannot establish worldwide uniqueness or reliably recognize every
cross-language concept paraphrase.

Private gallery file: `references/reports/phase23-review/index.html`. It is served for review at
`http://127.0.0.1:8767/index.html`; keep the local app running to play the videos.
Edge loaded all four players from that page. Four blank rating panels cover content, background, typography, emotional fit, music and publishability; save/export is browser-local and no owner values are prefilled.

## Provider budget and cost

Provider/model: Gemini `gemini-3.5-flash-lite`, configured as free-tier-only. Local caps are 16
counted request reservations and 20,000 estimated input plus reserved output tokens per
midnight-Pacific quota day. At the final pilot snapshot, the ledger showed six successful calls,
one counted failed reservation (HTTP 503), one confirmed pre-inference denial reconciled, and zero
pending reservations. Reported token use was 6,654 input and 2,591 output. Conservative local
accounting counted 7,885 input plus 3,181 output reservation/reported tokens (11,066 total), leaving
nine request slots and 8,934 estimated tokens. These are local limits and ledger values, not
account-specific Google quota numbers. No paid service was enabled; reported additional expenditure
is $0.

## Technical validation

The all-at-once run was interrupted after 281 tests and is not counted as a pass. All 469 currently
collected native tests then passed in the established bounded groups with installed FFmpeg/FFprobe:
181 + 86 + 14 reliability cases + 1 separately run encoded-motion fixture + 129 + 58. This includes
web API, originality, pipeline, media and integration coverage. Ruff lint and formatting, Biome
frontend lint, TypeScript checks and Vite build passed. The build has the two existing non-fatal
Lucide `use client` directive warnings. `git diff --check` passed. `git ls-files -ci --exclude-standard` returned no tracked ignored
files; `.env.local`, the intelligence SQLite database, private gallery and local served copy were
confirmed ignored. The unrelated `UI_assets/` directory remains untouched and untracked.

## Outstanding issues

- Subjective content quality and aesthetic acceptance need the owner's review of the actual gallery.
- No original-background method was found demonstrated as zero-cost and suitable for this local
  workflow; no new background-generation integration was added.
- The bounded six-case transformation comparison is complete for evaluation assets. It does not
  establish production authorization or owner aesthetic acceptance, and effect value is not
  calibrated across a broader library.
- The six-case correction/regeneration benchmark is not complete; no result is claimed for the
  blocked production-background replacement case.
- All current packages are evaluation-only. Existing source attribution and a free stock listing do
  not establish third-party rights or production permission. No export eligibility is claimed.
- Song recommendations are metadata only; audio is not embedded, and current Instagram availability
  and use rights remain unknown.
- Full owner workflow checks (music regeneration, approval/rejection, provenance, download gates,
  preferences and refresh during generation) are not complete.
- The AC-connected one-time scheduled test is outstanding; recurring scheduling remains disabled.
- No multi-day operation has elapsed or been simulated.
- Research evidence quality and current trend claims remain limited by prior-phase data, source and
  permission constraints.

At this historical interim point, Phase 24 work had not begun and Phase 23 was still pending owner
review; the later current handover below supersedes this note.

## Final refinement evidence (2026-12-27)

The owner approved the current text size and placement. It was preserved. A fourth independent
normal website-started fresh session (`42ba60e8-ec9b-425c-a54f-b9a33a04487e`) completed with the
offline saved-candidate option false. The app observed running progress after nine candidates had
arrived, then completed with 9 newly generated candidates (3 English, 3 Hindi and 3 Hinglish), no
local rejection, 3 renders, 2 selections and 3 Gemini requests. The selected candidates are one
Hindi POV and one Hinglish heartbreak. The actual nine candidate texts/statuses and latest playable
Reels are in the private gallery. The generation used the existing Gemini Free Tier model; no
provider request or download occurred during subsequent offline fixes and validation.

### Music and originality root causes

The latest selected packages each had a genuine local originality result: `pass`, 12 comparisons,
zero similarity signals, with the documented local lifecycle scope. The API now returns that linked
result and recomputes its aggregate status from the package's actual `originality.history` checks.
This does not prove worldwide uniqueness or reliable cross-language concept equivalence.

The first controlled music-only regeneration exposed another real defect. Selected package
manifests omitted emotional tone and writing format. `regenerate_music()` then used category `POV`
as the emotional tone, so the catalog matcher returned three fallback mood directions with null
song identities even though the original package had named songs. The child fallback revision was
preserved in history. The fix persists tone/format on new manifests and retrieves the original
candidate's private stored `emotional_tone`, category and format for older package revisions. A
focused regression test checks the recovered context. Repeating the local music-only correction
produced a child revision with `Pehli Dafa — Atif Aslam & Shiraz Uppal`, `Love Someone — Lukas
Graham`, and `Paper Rings — Taylor Swift`; the other selected Hinglish package lists `cold/mess —
Prateek Kuhad`, `Tu Jaane Na — Atif Aslam & Pritam`, and `Someone Like You — Adele`. Song identities
are catalog metadata only: no audio was retrieved, current Instagram availability/popularity and
rights are unknown. The corrected music revision reused the exact prior silent MP4; the original
revision and the diagnostic fallback revision remain preserved.

The latest two selected packages each have 26 pass, 2 fail and 14 not-assessed check entries among
42 records. Both failed checks are production-background eligibility gates. Each aggregate
technical/creative status passes; optional evidence is missing, and the automated creative score is
not human approval. The packages remain evaluation-only.

### Transformation and actual media

The selected backgrounds are `bus-window-view` (Pexels) and `night-walker` (Pexels). Each manifest
records source asset ID/hash, restrained tone/category treatment, derived-render SHA-256 and the
same SHA-256 as the actual rendered MP4. The current API exposes `visual_treatment` and
`transformation_lineage`; the provenance dialog displays the hashes, permission state and treatment
basis. This is actual pipeline use, but treatment selection remains category/tone heuristic and
does not inspect image subjects. It does not create rights.

Through the current API on the rebuilt local app, MP4 playback and evaluation export returned HTTP
206 byte ranges (`video/mp4`); production export returned HTTP 403 with the backend eligibility
block. A separate full FFprobe/full-decode check of the latest two encoded files is still part of
the final validation below; the prior 477-test bounded regression included FFmpeg integration.

### Background rights review and official license limits

The consolidated private review gallery now limits the owner-facing review set to the 22 downloaded
records in the local background library: 20 videos and 2 photos, each with its stored creator,
source page, provider/license link, dimensions, technical notes and review state. Search-only
records were preserved in a separate private snapshot. No asset was accepted or rights-cleared by
this task. Use source-specific review. Pexels states that its media can be edited and shared on
social platforms, while restricting standalone redistribution and implied endorsement; depicted
third-party rights can still require consent ([Pexels License](https://www.pexels.com/license/)).
Pixabay's current terms permit adaptations only in a new combined creative work and restrict
standalone distribution; its terms place responsibility for depicted third-party rights with the
user ([Pixabay Content License](https://pixabay.com/service/license-summary/),
[Pixabay Terms](https://pixabay.com/service/terms/)). These provider summaries do not by themselves
clear every person, property, logo, jurisdiction or intended commercial use. No blanket authorization
was recorded.

### AC-connected one-time scheduler test

Native Windows detected AC power. The existing documented command registered one temporary
AC-only, offline evaluation task with a two-minute delay. The task fired naturally and independently
of the browser/Codex run. Windows Task Scheduler recorded `Last Result: 0`; persisted occurrence
`test_0c5af754e22e4cdca5d4164dbd8c9b70` and execution
`7d64e7e8-4d24-4557-a627-849f5cef4283` completed in 76.217 seconds with 9 saved evaluation
candidates, 3 renders, 2 selections and 0 provider requests. The exact temporary task
`ReelStudio-Phase21-Test-aaa374bddcc4` was removed; the subsequent native query found it absent.
Schedule status remains `enabled=false`, `registered=false`, `state=disabled`; recurring generation
remains off. Duplicate-occurrence protection is covered by the suite. This was an offline test, not
a fresh scheduled generation.

### Six-case correction benchmark status

| Case | Result | Evidence and remaining limit |
| --- | --- | --- |
| 1. Overlong/unsuitable text | Not demonstrated end to end | No latest live candidate failed the length gate. Replacing text requires a genuine rewrite and linked reassessment; no further generation call was made after the bounded fresh pilot. Existing saved candidate text was not presented as a new rewrite. |
| 2. Duplicate concept | Detection covered; correction not demonstrated end to end | The latest batch had no originality signals across 12 comparisons per selected candidate. Existing positive/negative duplicate fixtures are regression tests; no real duplicate was present to correct, and no synthetic owner acceptance is claimed. |
| 3. Unsuitable background | Production correction safely blocked | The local pool has no owner-accepted, production-authorized alternative. The latest two selections had no actual technical background failure, so an evaluation replacement was not fabricated. The separate production blocker remains. |
| 4. Invalid layout | Previously demonstrated | Controlled integrated layout planner failure was corrected before encoding; the corrected layout was rerendered and passed bounds/safe-area and media checks. This is not evidence of repairing a previously encoded clipping defect. |
| 5. Insufficient contrast | Not demonstrated as an actual correction | No latest selected render failed measured contrast. Prior matched transformation encodes passed their checks, but that comparison was not a localized contrast-correction case. |
| 6. Music mismatch | Corrected and verified locally | Regeneration initially lost context and emitted unnamed directions; tone/format recovery was fixed and tested. The subsequent correction selected three named options and reused the unchanged silent MP4. No audio or provider call was used. |

The full six-case benchmark is therefore not claimed as passed. Cases without an actual defect or
safe authorized correction remain explicitly unproven. The separate production-background case
fails closed and preserves the prior valid revision.

### Controlled six-case regeneration benchmark (final local fixtures)

The owner requested a bounded local-fixture pass before the Phase 23 checkpoint. The following
evidence combines corrected tests, already-recorded pipeline rerender evidence and the local CLI
correction validator. These are controlled engineering cases; they are not owner creative ratings,
live-provider evaluations or evidence of production authorization.

| Case | Local fixture and correction | Preserved / reassessed | Result and cost |
| --- | --- | --- | --- |
| 1. Long text | `QualityEngine` measured a controlled overlong English fixture as `warning`; a child revision supplied a concise replacement. | Background, typography and music fields stayed unchanged; length reassessment became `pass`; parent/revision identity was retained. | Passed locally; 0 provider requests. |
| 2. Repeated concept | A local originality fixture used the same concept identity as prior work; the correction created a genuinely different concept ID and text. | New revision is a child; local fingerprint comparison against the prior concept returned `pass`. | Passed under local heuristic; no global uniqueness claim; 0 provider requests. |
| 3. Unsuitable background | A failing relevance fixture was replaced with a matching evaluation-only local record. A separate latest CLI check (`07415c5e-e374-48a6-8ed6-55f9b235443b`) searched for production-eligible accepted alternatives. | Evaluation replacement retains `production_eligible=false` and unknown authorization. The production alternative list was empty; no render/export occurred. | Evaluation correction fixture passed; production correction correctly blocked; 0 provider requests. |
| 4. Invalid layout | Existing integrated pre-encode layout correction reduced the renderer fit floor and rerendered the same content/background. | Safe-area/bounds and actual encoded validation were reassessed; the corrected output passed. | Previously verified in the Phase 23 pipeline evidence; 0 provider requests. |
| 5. Low contrast | A controlled gray-photo fixture exercised bounded contrast margin and least-intrusive adaptive scrim. It rendered a 540×960, one-second MP4. | Text, font size and source background stayed unchanged; measured p10 contrast met 4.5:1 and FFmpeg full decode passed. Pipeline now retries a failed `visual.contrast` check using the bounded margin correction. | Passed as a synthetic render, not a 1080×1920 production sample; 0 provider requests. |
| 6. Unsuitable music | The local CLI validator replaced a controlled mood mismatch with a named local catalog recommendation. | Music revision reused the existing silent MP4; local pre-render music checks passed, while availability/rights and acoustic fit remain unknown. | Passed as metadata correction; 0 provider requests and no audio retrieved. |

All six controlled cases now have a demonstrated local correction pathway. The separate
production-background case remains blocked without an individually owner-accepted and cleared
asset. The Phase 23 full regression was rerun after these changes and is recorded below.

### Resource ledger and feasibility

After the final fresh session and music-only revisions, Gemini ledger is 12 successful, 0 failed,
0 pending, with 13,180 reported input and 5,215 output tokens. Against the configured local limits
of 16 reservations and 20,000 estimated-plus-reserved tokens, four request slots and 1,605 local
tokens remain. These are local accounting values, not Google account quotas. No paid service,
download, audio retrieval or dependency was used; reported additional expenditure remains $0.
Remaining allowance is not used for another live check because one further creative correction could
exceed the local estimate and the current validation evidence is sufficient to surface the blockers.

No suitable genuinely generated background method is installed or demonstrated within current
laptop capability, verified zero cost, permitted usage and dependable automation constraints. No
heavy model or external paid generator was introduced. The existing restrained transformation path
is the feasible option; generated, transformed and unmodified assets remain distinct.

The current owner-run 14-day plan is in [the operations guide](../operations/14-day-trial.md). It is preparation only; no days were
simulated and no recurring task is enabled. At the time this plan was drafted, Phase 23 awaited
owner approval and Phase 24 had not begun. The current status is summarized in [progress](../PROGRESS.md).

## Superseding current-code validation (2026-12-27)

After the first two fresh sessions, a third independent UI-started run used the current code. It
generated nine candidates (three each in English, Hindi and Hinglish), locally rejected two,
rendered three and selected two. Both selected outputs were English. This proves another fresh run
and exercises recent-asset exclusion plus recorded treatment lineage; it does not prove the revised
Hinglish classifier yields good Hinglish output or that creative quality is acceptable. Across all
three sessions, 27 candidates were generated, eight selected packages were produced, and every
package remains evaluation-only.

The private gallery was refreshed with the current-code run and real quality-assessment counts.
The two selected packages each record 42 check entries: 26 pass, two fail and 14 not assessed. The
two failures are duplicate background production-eligibility checks; they are not two separate
media defects. Technical and heuristic creative status are marked pass, originality is
not-assessed, and production eligibility fails. The automated creative pass is not a human quality
judgment. The review page now links the six-case transformation gallery and preserves its blank
owner-rating controls.

Language validation was corrected after inspecting the overly strict marker-count rule. A
manually labelled 40-example test fixture contains 10 English, 10 Roman Hindi, 12 Hinglish, four
ambiguous short examples and four unsupported-script examples. Mixed-language positive cases need
at least one detected lexical marker per language; ambiguous cases remain uncertain. Local
revalidation of 18 saved labels changed seven previously rejected labels and restored four records
to usable status. These deterministic checks do not assess idiom or cultural authenticity. A small
explicit familiar-cliche check is also covered by tests; it is not a general originality model.

Six matched before/after transformation cases cover two static-photo, two animated-photo and two
moving-footage outputs. All 12 encodes passed FFprobe, full decode and sampled-frame checks at
1080x1920 for 4.5 seconds; no provider calls or downloads were involved. Source/output hashes,
listed licenses and treatment parameters are recorded in the private comparison report. The
assets remain evaluation-only; a color grade cannot create rights. The measured visual change is
subtle, so aesthetic value remains subject to owner review.

The current local Gemini ledger snapshot is nine successful reservations, zero failed, zero
pending; it reports 9,883 input and 3,921 output tokens. With configured local caps of 16 requests
and 20,000 estimated-plus-reserved tokens, seven request slots and 6,196 locally accounted tokens
remain. These are local ledger/cap values, not Google's project quota. No additional inference was
made after the current-code run and no paid service or additional expenditure was introduced.

### Final technical checks

The earlier baseline suite was collected as 477 tests. All 477 passed in bounded native Windows groups with the
already installed FFmpeg/FFprobe: 89 + 99 + 87 + 14 + 1 isolated encoded-motion fixture + 53 + 76
+ 58. A full-suite invocation was interrupted at 289 tests, and a combined reliability/rendering/
research invocation was interrupted during the known motion fixture; neither partial invocation is
counted as a pass. The reliability motion fixture was separately run successfully. Ruff lint and
formatting checks passed. Biome frontend lint, TypeScript typecheck and Vite production build
passed; Vite retained two non-fatal Lucide `use client` directive warnings. `git diff --check`
passed before the final documentation/report update and is rerun at handoff.

The worktree is intentionally uncommitted/unpushed. Owner creative review and ratings remain
pending. The six-case integrated correction/regeneration benchmark, multi-day operation,
production-eligible background pool, music rights/availability and broader research relevance
remain unresolved. The AC-connected offline scheduled test was completed in the later refinement
record above. Phase 23 is not marked complete, and Phase 24 has not begun.

## Final native verification and current handover (2026-12-27)

The final regression collected 490 tests and passed all 490 in bounded native Windows groups:
193 + 93 + 129 + 46 + 14 + 14, plus one separately isolated encoded-motion fixture. The grouped
reliability invocation interrupted at that fixture; it is not counted as a failure or pass from
that invocation, and its subsequent isolated run passed. The latest selected files were separately
probed and fully decoded with the existing WinGet tools: H.264, 1080×1920, 9.0 seconds and 7.2
seconds. No audio stream was added.

`ruff check .` and `ruff format --check .` passed (202 Python files). Frontend Biome lint (four
files), TypeScript typecheck and Vite production build passed. Vite prints the two existing
non-fatal `lucide-react` module-level `use client` directive warnings. `git diff --check` passed
with only normal LF/CRLF notices. `.env.local`, four local SQLite databases and private reports
were confirmed ignored; `git ls-files -ci --exclude-standard` returned no tracked ignored files.
`UI_assets/` was not inspected, modified or staged.

At this evidence snapshot the local Gemini ledger shows 12 successful, zero failed and zero pending
reservations, with 13,180 input and 5,215 output tokens reported. The configured local budget has
four request slots and 1,605 estimated tokens remaining; this is not an account-specific Google
quota. No additional expenditure, paid service, download or audio retrieval occurred. The private
gallery is served at `http://127.0.0.1:8767/index.html`; the local app is at `http://127.0.0.1:8781/`.
Phase 23 is conditionally approved for development completion and its checkpoint is authorized.
Production export remains blocked; no owner rating, asset authorization or multi-day observation is
claimed. Phase 24 is authorized after the Phase 23 checkpoint and must remain uncommitted until owner
review.

## Final conditional development completion and checkpoint

The owner conditionally approved Phase 23 for development completion. The final six-case controlled
correction benchmark above and the one-time AC-only offline schedule test are complete. The latter
fired naturally, recorded nine saved evaluation candidates, three renders and two selections with
zero provider requests, and its temporary task was removed. Recurring scheduling remains disabled.
Historical sentences in earlier sections that say the six-case benchmark or AC-connected offline
check is outstanding are superseded by this final evidence and the issue register.

Phase 23 was committed and pushed to `origin/main` as
`d677f0adf9f89910c1c7981c897d7f5d8a9339b6`. Its native regression passed 490 tests in bounded
groups; Ruff, Biome, TypeScript, Vite production build, `git diff --check`, Git privacy checks, and
the latest selected MP4 FFprobe/full-decode checks passed. No Phase 24 changes were included in that
commit. Production rights, actual owner ratings, component correction limitations, and the manual
14-day operating trial remain unresolved; development completion is not production readiness.
