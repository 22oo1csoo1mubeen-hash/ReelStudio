# Candidate ranking and regeneration (Phase 18)

**Status:** Phase 18 is completed for development and checkpointed at `92b2fda2837e17484f18028dc64a4003d292f6a7`. Phase 19 integration is implemented and pending owner review.

## Local architecture

`reelstudio.ranking` is an offline coordinator over existing Phase 10, 12, 15, 16 and 17 data. It
does not recreate generation, discovery, rendering, music catalog or quality engines. Candidate
snapshots include stable candidate and revision IDs, text/language/script, attached Phase 17
checks, originality results, background provenance and eligibility, measured typography, named
music metadata, renderer path, lifecycle and ownership flags.

The pipeline first applies hard gates, then calculates evidence dimensions and compares eligible
candidates in a bounded pool. Production mode requires an exact revision-bound post-render
assessment, Latin-script output, no critical/required integrity defect, no confirmed originality
failure, and verified source/background authorization. Evaluation mode can retain uncertain or
evaluation-only candidates for private comparison; it labels them `review_required` or `ineligible`
and never upgrades that label to production readiness. Evaluation selections are not lifecycle
transitions to selected, exported or published.

The YAML policy in `config/ranking.yaml` weights content (0.24), visual evidence (0.28), originality
(0.20), named-music fit (0.12), owner preference (0.10), and verified research support (0.06). The
weights sum to one. Pair diversity contributes up to 0.08 during batch selection. Session limits are
20 candidates and five selected candidates; the product's normal daily target remains two. These
are transparent initial policy choices, not empirically calibrated engagement predictors.

Scores are lower-bound evidence scores from 0 to 100. Unassessed dimensions add no score. The
displayed upper bound adds the weight of missing dimensions, evidence coverage reports the assessed
weight, and confidence reports the weighted evidence-confidence estimate. No missing dimension is
normalized away. Content uses actual check outcomes and a clearly labelled reading-density proxy;
visual uses linked contrast, resolved size, measured bounds and safe-area results where present.
Originality is a local heuristic decision, not a plagiarism verdict. Music uses named identity and
editorial score factors; research uses only verified support. There is no inferred trend bonus when
evidence is absent. Equal scores remain possible and deterministic tie-breaking uses coverage and
stable identity ordering.

Pair selection blocks exact text duplicates and near-identical text within the same language. A
near-text ratio across different languages does not establish duplication and is not hard-blocked;
the evidence remains uncertain. Soft diversity rewards available differences in language, theme,
writing structure, scene, background mode, artist and font, without quotas. Candidate scores are
not estimates of saves, shares, reach or audience response.

## Correction and persistence

The planner maps only recognized Phase 17 check IDs to component-level actions. Typography fixes
preserve the original content/background. Background changes require an actual local asset record.
Music changes use existing local named-song metadata and preserve the silent encoded render.
Content and concept corrections require a real revised response from the existing generation
interface; no new external inference was used for this pilot. Unknown semantic issues remain for
human review.

Each revision is a child with an immutable identity. Content, music and background values enter the
revision hash. A music-only change preserves the render and other checks while marking music
assessment stale. A render-affecting change clears stale render/quality evidence; the exact revision
must be rendered and checked again. `reel rank reassess` rejects evidence without the exact revision
ID. Corrections stop at three attempts and two applied rerenders per candidate. Same-attempt actions
may cover multiple defects; attempts cannot skip numbers. Sessions, revision snapshots, current
correction state, and append-only session/action event snapshots are stored in the ignored local
`data/intelligence.sqlite3` database.

## CLI

```powershell
# Build the local 18-record Phase 18 evaluation pool and select two for review
reel rank evaluation --target 2

# Rank a supplied JSON file whose root has a `candidates` array
reel rank pool .\private-candidate-pool.json --mode evaluation --target 2

# Inspect, plan, apply a typed correction-input JSON, then attach a fresh full CandidateRecord JSON
reel rank inspect
reel rank plan <session-id> <candidate-id> --attempt 1
reel rank revise <session-id> <action-id> .\revision-input.json
reel rank reassess <session-id> .\fresh-reassessed-candidate.json
reel rank history <candidate-id> <session-id>

# Write/open the private report
reel rank gallery
```

`revision-input.json` accepts only `revised_text`, `music_recommendation`, and `background`; the
fields required by the planned action must be supplied. A revised candidate JSON for `reassess`
must carry a new `revision_id`, candidate-matching checks, and a fresh `quality_assessment` whose
`revision_id` equals that exact candidate revision. The pool JSON and report may contain private
creative text, so both belong in ignored local storage.

## Validation evidence and limitations

The private pilot at `references/reports/ranking-regeneration/phase18-review/index.html` contains
nine rendered Phase 17 evaluation Reels plus nine saved Phase 10 candidates. It spans English,
Hindi/Roman Hindi and Hinglish; the rendered subset covers static photo, animated photo and moving
footage. Two distinct evaluation winners link to actual silent MP4s and mobile-size frames. The
latest persisted session scores the rendered subset from 53.66 to 55.62 at 64% evidence coverage.
Nine unrendered
saved candidates have no attached quality evidence and score zero rather than receiving inferred
credit. It selected one Hinglish romance candidate (55.62) and one Roman Hindi nostalgia candidate
(55.44). Both remain `review_required`; all backgrounds are evaluation-only.

The Phase 17 tie root cause was coarse pass/warning/review/fail aggregation followed by averaging
dimension outcomes. Phase 18 supplements categories with genuine measurements already attached to
the renderer evidence. It does not add artificial noise; candidates with equivalent evidence may
still tie. Exact rendered-revision hashes now bind stored text and encoded-file evidence.

The corrected Phase 17 fixtures now show an actual named melancholic track for humorous writing as
a music warning, and a distinct-ID exact duplicate history as a critical originality failure. One
synthetic clipped-text control was rerendered through the existing unified renderer; its linked
text-bounds and safe-area checks pass, the MP4 fully decodes, and technical validity passes. One
music correction uses the local catalog and changes named-track compatibility from warning to pass
without rerendering or downloading audio. Background reselection is blocked in this pilot because
the local pool contains no production-authorized alternative. These demonstrations are private
development controls, not licensed production assets.

Remaining limitations: semantic naturalness, emotional authenticity, audience fit, aesthetic
judgment, subject suitability, continuous readability and lyrics/audio suitability need human or
future permitted evidence. Originality lacks eligible publication history for these evaluation
examples. Owner preferences and research support are unassessed. Apple catalog identity is not
Instagram availability or usage rights. The correction gallery demonstrates two successful
component fixes and one blocked background attempt; it is not a six-case production benchmark.
No paid service, provider call, media download, model download or dependency was used; additional
expenditure is $0. The complete native regression and code-quality results are recorded in the
Phase 18 completion section of `docs/PROGRESS.md` after final validation.


## Phase 19 integration follow-through

The end-to-end orchestrator consumes Phase 18 ranked candidates and immutable revisions, retains hard technical/originality/authorization gates, and records shortlist and final selection separately. Phase 19 now corrects a known layout-planning failure using a bounded typography change that lowers the true renderer maximum, then reassesses the encoded result; a controlled fixture passed. A separate synthetic music-mood mismatch was corrected using the local catalog without rerendering the silent video; a production-background correction remained blocked with no authorized alternative. These targeted integrations do not close the six-case benchmark or establish generalized correction quality. Existing limited content/music score differentiation, incomplete owner-preference/research/history evidence, and production-ineligible evaluation backgrounds remain explicit constraints.
