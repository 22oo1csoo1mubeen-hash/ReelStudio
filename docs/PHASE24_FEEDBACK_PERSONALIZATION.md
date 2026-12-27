# Phase 24: Feedback and personalization

**Status:** approved for development completion and checkpointed on `origin/main` (2026-12-27).
Development completion does not establish production readiness. Phase 23 is checkpointed at
`d677f0a` on `origin/main`.

## Implemented behavior

- The loopback API stores feedback in the existing ignored `data/intelligence.sqlite3` database.
  Every record is bound to the exact candidate, revision, and session. Import of the Phase 23
  browser export validates that exact revision; a matching candidate ID alone is insufficient.
- Approve/reject is the quick path. It records a conservative overall signal; an optional card
  section accepts 1–5 ratings for content, naturalness, originality, background aesthetics and fit,
  typography, emotional fit, music, and willingness to publish. Notes, favorite status, and typed
  rejection reasons are optional. Regeneration requests are recorded separately and do not by
  themselves count as negative feedback.
- Feedback is append-versioned per candidate revision. A later edit supersedes that revision's
  active learning record without rewriting the saved Reel. Duplicate imports are idempotent.
  Reset disables historical feedback from learning but preserves the feedback records. Learning can
  be paused in Settings. No feedback is sent to an external provider.
- Preference summaries group coarse traits (language/category/format/tone/length; background
  mode/scene/atmosphere; font family/alignment/size band; music mood/energy/track/artist). Notes,
  Reel text, references, and candidate IDs are not included in the summary passed to creative
  generation. At least two independent active ratings are needed for ranking/background/music
  signals; font-family preference requires three. Confidence is `n/(n+3)`. Effects are bounded:
  owner ranking is a weighted soft dimension, background metadata gets at most a 0.035 tie-break,
  and named catalog music receives at most a 0.06 score adjustment. Originality, technical checks,
  rights, and production eligibility remain hard gates.
- Language/category/format/tone instructions from a run are checked before feedback guidance and
  ranking. Recent history and background de-duplication still run. Only supported installed font
  names are considered, and approved sizing/placement defaults are unchanged.
- Existing one-page UI now has optional card feedback and a compact Settings section for learning
  status, evidence support, import, pause, and reset. No new dashboard was added. The existing
  review buttons, regeneration controls, schedule settings, and rights review remain in place.

## Controlled evidence and limits

`tests/test_feedback.py` and `tests/test_webapp.py` use disposable databases. They cover exact
revision binding, schema/range/timestamp validation, import idempotency, component separation,
confidence thresholding, ranking evidence, version supersession, learning pause/reset, and the
production gate. Synthetic rows are source-labelled `synthetic_test` and excluded from the normal
owner preference summary. Synthetic change is evidence that the mechanism responds as specified;
it is not evidence of better live writing, owner taste, audience performance, or publishing success.

No actual owner rating has been submitted to this Phase 24 store. The user's Phase 23 gallery
ratings, if exported, can be imported from Settings. Until they are imported, status is “awaiting
owner feedback.” No provider request or music download is needed for this feature.

The memory currently produces direct content guidance and candidate ranking preference, background
metadata tie-breaks, supported font-family preference, and named-track/artist ranking adjustments.
Rejection reasons stay component-specific. Automatic content/background/typography regeneration
remains gated where the existing product reports a blocker; storing a request is not a claim that
the component was regenerated. Learned scene fit is metadata matching, not computer vision.
Multi-dimensional correlations and preference calibration are intentionally lightweight and need
real usage review.

## Product-wide readiness snapshot

The planned software phases 0–24 are implemented and have phase-specific evidence, but some
phase statuses are conditional development completion rather than production approval. The normal
local website has a fresh-generation path and an explicit offline evaluation path. The live selected
1080×1920 MP4s and earlier native FFmpeg/FFprobe evidence are documented in Phase 23. The controls
are connected to the existing pipeline and local state.

Not established: an adequate owner-approved/licensed background pool; rights and Instagram
availability for named songs; robust semantic scene/subject detection; reliable zero-cost original
background generation; current trend relevance; worldwide originality; continuous encoded-video
readability; a component-specific regeneration path for every component; an eligible production
export; a real 14-day run; or creative quality improvements from real owner feedback. Scheduling
is still disabled. Publication confirmation is owner-entered and no publishing integration exists.
See [the consolidated readiness checklist](FINAL_READINESS_CHECKLIST.md) and [open issue register](POST_DEVELOPMENT_ISSUE_REGISTER.md).

## Validation status

Final native Windows validation collected **500 tests**. Before the latest feedback-withdrawal test,
bounded regression groups covered 499 tests; the added test brings the current count to 500. The feedback,
webapp, and video-rendering group passed 36 tests in 10.24 seconds with the installed FFmpeg/FFprobe.
The earlier full-suite attempt stopped at a slow encoded-motion fixture; bounded groups covered the
suite, and that fixture passed separately. No failed test is being reported as a pass.

Ruff lint and formatting passed across `src` and `tests` (165 Python files). Frontend Biome lint
(four files), TypeScript typecheck, and Vite production build passed; Vite emitted two existing,
non-fatal Lucide `use client` directive warnings. `git diff --check` passed with ordinary LF/CRLF
notices. Edge/Playwright opened the current local app at `http://127.0.0.1:8782/`, captured the
studio and feedback Settings views, and reported zero page errors. The current real database shows
zero genuine Phase 24 ratings; the saved previous-session cards remain visible. Screenshots and the
review page are local and Git-ignored.

Privacy checks confirmed `.env.local`, `data/intelligence.sqlite3`, and the Phase 24 report path are
ignored. `git ls-files -ci --exclude-standard` returned no tracked ignored files. No external
provider requests, media downloads, paid services, or additional expenditure were used. Phase 24 is
approved for development completion and checkpointed on `origin/main`; additional expenditure was
₹0. No owner feedback has been
fabricated or inferred. Do not activate recurring scheduling or publish content.
