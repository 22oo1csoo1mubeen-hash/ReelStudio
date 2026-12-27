# Phase 16 — Originality and Diversity Engine

**Status: Completed and owner-approved for development on 2026-12-24.** Phase 16 checkpoint is
authorized. No Phase 17 quality-ranking work is included in this package.

## Scope and boundaries

The local engine builds a serializable creative fingerprint and compares it with bounded private
history. It explains the evidence it found, reports uncertainty, applies only soft diversity
penalties, and suggests a concrete next creative dimension to explore. It does not generate or
regenerate content, make final candidate rankings, infer global uniqueness, establish copyright
clearance, or decide whether a background is licensed for production. Those boundaries preserve
Phase 17 quality assessment and Phase 18 ranking/regeneration scope.

No paid provider, AI inference, model download, network request, database service, or dependency was
added. Fingerprints and reports stay local. The private reference database is consulted only
through the existing SHA-256 hash-only exact-visible-text safeguard. No reference text, identity,
media, or matched source is copied into a Phase 16 evaluation record or report.

## Fingerprint contract

`CreativeFingerprint` serializes content, background, typography, music and combined relationship
fields. Unavailable properties are `None` and displayed as unknown; absent evidence is never
inferred. The content includes original text, language, script, category, tone, optional explicit
concept ID/concept, perspective, writing structure, reading duration and thematic labels. Roman
Hindi text is retained exactly; a small conservative transliteration map is used only during
comparison.

Background identity can include provider/source ID, file SHA-256, local image dHash, up to 16
caller-supplied sampled-frame hashes, scene, atmosphere, motion, colour/brightness bands and the
existing production-eligibility value. Typography tracks family/category, size, weight, alignment,
placement, line structure and treatments. Music separates track identity, version, artist, mood,
energy, recommendation position, owner selection and owner-confirmed use. Recommendation is not
treated as selection or publication.

## Similarity rules and calibration

- Text comparison applies Unicode NFKC, case folding, punctuation/whitespace normalization,
  character trigrams, token Jaccard and `SequenceMatcher`. A normalized exact duplicate is a hard
  reject. For texts with at least five tokens, sequence similarity of 0.90 or character-trigram
  similarity of at least 0.84 plus token overlap of at least 0.78 creates a near-duplicate warning.
  Sequence similarity of 0.95 or more requires review. These thresholds are calibrated on the
  included small fixture set, not a large representative corpus.
- A small mapped phrase list can flag a few known English/Roman-Hindi concept pairs. An explicit
  shared concept ID is a stronger, caller-supplied signal. Both are warnings for human review;
  neither claims general semantic understanding. Same category alone never flags a duplicate.
- Recognized Roman-Hindi spelling pairs are normalized for comparison only. If the resulting token
  sequences match, the result requires review; the stored/displayed original text is unchanged.
- Exact provider asset ID or SHA-256 identifies a duplicate background. For local images, a
  64-bit difference hash at Hamming distance 6 or less gives a perceptual review warning. The
  visual threshold is provisional and must be reviewed with a broader accepted/rejected image set.
- Moving footage is not decoded by this engine. It can compare up to 16 frame hashes only when a
  caller supplies them; sparse samples can miss edits or near-identical footage. Similar scene
  labels or atmosphere alone do not count as a duplicate.
- Repeated typography and music identities are separately reported. Same-title/artist catalog
  variants receive a medium-confidence warning; remasters and versions are not merged as fact.
  Repeated combinations are called out when three or more independent fingerprint dimensions
  coincide.
- Creative reference text is checked against existing local exact hashes without loading the
  matched text into output. Similar paraphrases or distinctive narrative structures from private
  references are not yet detectable from hash-only observations.

## Diversity and memory

SQLite tables are additive in ignored `data/intelligence.sqlite3`, with indexes for recent
fingerprints, lifecycle state and evaluations. Lifecycle events remain separate: `generated`,
`evaluated`, `rejected`, `selected`, `exported`, `published`. Default review history includes only
the latest selected/exported/published state; rejected candidates do not count as published. CLI
candidate evaluation uses at most the latest 100 non-rejected local fingerprints. The store API
supports 7-, 14-, 30-day or longer bounded windows and selected state filters. A local run must
explicitly mark owner-confirmed publication; export is never silently promoted to published.

Diversity reports dimension counts across language, category, tone, structure, scene, background
type/atmosphere, typography and music. Category/language recurrence is contextual and not a hard
failure. Other dimensions can add a bounded soft penalty and actionable guidance; aesthetic fit
and legibility remain more important than satisfying a counter. Overrides are appended with a
required rationale and do not remove the evaluation or change eligibility, licensing, privacy or
production gates.

## CLI

```powershell
reel originality status
reel originality candidate <saved-candidate-id>
reel originality brief "A new original line" --language English --category life
reel originality brief-file <saved-phase12-brief-or-candidate-id>
reel originality fingerprint <fingerprint-id>
reel originality history --window-days 30 --limit 30
reel originality warnings --limit 100
reel originality state <fingerprint-id> selected --note "Owner selected"
reel originality override <fingerprint-id> pass "Reason for human override"
reel originality gallery
```

Brief evaluation uses local heuristics only. `brief-file` can attach a saved Phase 12 brief's local
background hash and composition fields. The current Phase 12 inputs are marked evaluation-only;
the fingerprint preserves their `production_eligible=false` value.

## Evaluation evidence

The private gallery is `references/reports/originality-diversity/phase16-review/index.html`. It
contains 12 labeled synthetic comparisons and eight saved Phase 12 creative briefs with local
muted background previews and provider/creator/license metadata. All eight are explicitly shown as
evaluation-only and remain ineligible for production. The 12 synthetic expected-decision labels
all agreed with the current rules; this is fixture agreement, not a false-positive/false-negative
estimate for real creative output. The eight real briefs have no independent human similarity
labels and are not used as ground truth.

The focused Phase 16 module suite has 29 passing tests; the full native Windows suite passed 371
tests in 68.86 seconds with FFmpeg/FFprobe integration. Ruff lint passed and 162 Python files passed
format checks. It covers normalized exact and near text, concept IDs and a small cross-language phrase map, Roman
Hindi variants, distinct same-category ideas, exact and perceptual image duplicates, temporal
sampling limits, music/typography/combined patterns, unknown data, local reference hashes,
serialization, saved brief integration, lifecycle persistence, overrides, gallery generation and
CLI registration. No tests establish general semantic accuracy or license eligibility.

## Performance observation

A local synthetic timing run evaluated one candidate against 50, 500 and 2,000 short fingerprints
in approximately 0.0114s, 0.1168s and 0.4643s respectively on the current Windows host. It uses small
synthetic strings, excludes database retrieval and is not a guarantee. CLI comparisons are bounded
to 100 records by default; no vector index or embedding model is used.

## Remaining limitations

Cross-language concept matching covers only a tiny phrase map and explicit concept IDs; implied
meaning and most paraphrases can be missed. Short-text similarity remains difficult. The near-text
threshold has not been independently validated on a large multilingual corpus. Image dHash can
misclassify crops or visually similar compositions, while the current moving-video path does not
extract frames. Typography/music/context fields are only available when callers supply or link
them. The initial gallery is evaluation evidence, not proof that the account will remain original
over hundreds of daily outputs. Passing originality checks is not global uniqueness or copyright
clearance.
