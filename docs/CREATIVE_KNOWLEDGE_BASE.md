# Phase 3: Creative Knowledge Base

## Purpose and boundaries

Phase 3 turns the approved Phase 2 semantic records into reusable, local, traceable creative knowledge. It generalizes
recurring characteristics and relationships; it does not copy reference wording, media, identities, branding or exact
designs. It does not research trends, generate content, select/download backgrounds, render Reels, or contact an AI
provider. Phase 3 was approved by the project owner on 2026-12-14 after full-corpus validation and regression testing.

## Data and privacy

The knowledge tables are part of the ignored local `data/references.sqlite3` database. They preserve the original
Phase 2 semantic rows. A build includes only complete semantic results whose source hash still matches a ready asset
with at least one present location. Exact duplicate files remain one reference, so support counts count unique
references. When the source set changes, the builder recomputes an aggregate snapshot. It fingerprints all inputs and
does nothing when they are unchanged. Writes replace all derived tables and the active fingerprint in one SQLite
transaction; an interrupted or failed build leaves the prior snapshot intact. A removed, unavailable or modified source
does not contribute until it has a current semantic result.

Aggregate terms include only the allowlisted creative dimensions and attributes. They omit visible text, meanings,
evidence prose, creator identities, watermark notes and source media. Taxonomy values remain open-ended in SQLite;
case/spacing normalization and a small set of explicit aliases merge only clear variants. The observed variants remain
available with each aggregate. Manual annotation/correction values are retained separately from model observations and
counted as human-confirmed support. Existing corpus annotations are currently empty.

## Knowledge model

- **Terms:** `(dimension, attribute, canonical value)` with observed variants, unique-reference support, qualitative
  model confidence counts, and human-confirmed counts.
- **Profiles:** recurring pairs of traits from different semantic dimensions, each with at least three supporting
  references. Additional shared traits show commonality without flattening every source into a rigid template.
- **Relationships:** structured source and target traits from Phase 2 relationship records, aggregated by their
  observed values, with distinct-reference support and confidence-label counts. Relationship descriptions and evidence
  prose remain in the original private semantic record and are not copied into knowledge tables.
- **Evidence:** reference identifiers and unique-reference support counts allow private trace-back. Confidence labels
  are the model's qualitative labels, not calibrated probabilities. Sample frequency and association do not establish
  cause, quality, popularity, trend status or effectiveness.

The profile finder is a bounded deterministic frequent-pair method, not a trained model or a claim that all possible
creative patterns have been discovered. It uses content category, emotion, aesthetic, background environment,
typography category, composition negative space and motion pacing as profile anchors, then retains frequently shared
features from all supported dimensions. More taxonomy terms and dimensions can be added without changing a fixed enum
in the knowledge schema. Any future semantic-dimension contract changes still require the Phase 2 semantic schema to be
updated deliberately.

## CLI

```powershell
reel knowledge build
reel knowledge build --force
reel knowledge status
reel knowledge profiles --limit 25
reel knowledge inspect <profile-id>
reel knowledge query --emotion example-mood --category example-category
reel knowledge query --language example-language --typography example-font --limit 10
reel knowledge validate
reel knowledge report
```

Queries accept combinations of category, emotion, language, aesthetic, background, typography, composition and motion.
Results explain which requested fields matched, show source-support counts and alternatives, and return
`insufficient_evidence` when no recurring profile supports the request. No-match output does not invent a substitute.

`validate` checks local source coverage, semantic schema validity, evidence presence, aggregate referential support and
the current source fingerprint. `report` forces a measured deterministic build, runs ten corpus-grounded query examples,
validates source and aggregate records, and writes the private `phase3-validation-report.json` benchmark/validation
report plus `creative-knowledge.html` under the Git-ignored `references/reports/` directory. Timings and traced Python
memory are host-specific measurements.

## Phase 2 source audit

Before aggregation, the available local corpus contained 121 present media files representing 120 unique references: 49
unique images and 71 videos. Phase 2 recorded 1,418 semantic observations and 184 evidence-backed relationships, with
complete technical, visual and semantic status across the collection. Phase 3 validation rechecks actual local rows,
hashes, schema and evidence; it does not infer semantic accuracy merely from completion status. The private corpus has
not received a new model call during Phase 3.

## Verification and limitations

Tests use synthetic SQLite inputs only. Real-corpus validation and benchmark output are private and ignored by Git.
There is no manual annotation in the current corpus, so human-confirmed evidence paths are covered with synthetic tests.
Profiles are collection-dependent and confidence is not statistically calibrated. No Phase 4 implementation is
included. Phase 3 is complete only after all checks pass and the project owner reviews and approves the result.
