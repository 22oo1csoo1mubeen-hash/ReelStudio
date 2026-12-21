# Architectural Decisions

## ADR-014: Phase 2B semantic analysis uses provider-neutral contracts and private local persistence

- Status: Accepted; Phase 2B completed and approved by the project owner on 2026-12-14.
- Use standard-library HTTP adapters rather than adding a provider SDK runtime dependency.
- Use a provider-neutral semantic contract and strict local validation. Gemini `gemini-3.5-flash-lite` completed the
  authorized pilot and full corpus on the confirmed Free Tier project; the project owner reported billing disabled.
  Groq and Ollama adapters remain optional and were not used for the corpus.
- Store model observations, provenance, schema/prompt version, usage and human corrections separately in the ignored local
  database. Reject unsupported fields and observations without evidence; unknown values are valid.
- Reuse the Phase 2 frame cache and submit only a bounded ordered sample of video frames. Do not submit source videos or
  audio for this objective.
- Never call providers in unit tests. Cloud data transmission requires explicit user authorization and the per-run CLI
  flag. The representative pilot passed quality review before processing the full collection.
- Preserve all private semantic records locally as Phase 3 inputs. Phase 3 was separately authorized by the project owner
  on 2026-12-14.
- Final Phase 2 evidence: 121 reference files represent 120 unique references (49 unique images and 71 videos), with
  100% technical and semantic coverage, 1,418 observations, 184 relationships, 74 passing tests, and $0 reported
  financial expenditure.

## ADR-015: Phase 3 builds deterministic local knowledge aggregates in SQLite

- Status: Accepted; Phase 3 completed and approved by the project owner on 2026-12-14.
- Use the existing SQLite database and a versioned migration, preserving original Phase 2 observations and provenance.
- Build a deterministic snapshot only from complete semantic records with matching source hashes and a currently present
  reference location. Fingerprint inputs and make a no-op on unchanged data; atomically replace derived tables so a
  failed build retains the prior valid snapshot.
- Normalize whitespace/case and only explicitly safe aliases. Store the observed variants. Keep dimensions, attributes
  and values open-ended in data, so additional taxonomy values need no schema redesign.
- Discover profiles as recurring cross-dimension pairs supported by at least three distinct references; aggregate
  shared features and show support counts rather than a rigid creative template. Aggregate relationship records from
  their structured endpoints, without copying model descriptions or evidence prose.
- Exclude quotes/visible text, meaning, creator identities, watermarks and media from knowledge aggregates. Keep all
  source-derived data and reports in Git-ignored local storage. Distinguish machine observations and manual corrections;
  model confidence is qualitative and not a calibrated probability.
- Provide local multi-attribute retrieval with matched-field explanations, alternatives and insufficient-evidence
  responses. No network/provider, paid service or local-model download is part of Phase 3.
- Limits: frequency describes this private collection and does not establish effectiveness, causation, trend status or
  broad population preference. Current reference data has no manually entered annotations; schema retains support for
  future human corrections.

## ADR-016: Phase 4 uses installed Edge and a small redistributable local font library

- Status: Accepted; Phase 4 was approved and checkpointed on 2026-12-16.
- Use Playwright's sync API with the installed Edge stable channel, rather than downloading a second browser. Keep the
  typed typography spec independent from HTML, escape all text and embed only locally bundled fonts in browser documents.
- Bundle five Google Fonts families under their SIL Open Font License 1.1 texts, recording file hashes, source URLs and
  revisions. Keep optional Windows system fallbacks referenced by name without copying their files.
- Measure browser layout and shape actual text before producing exact-size transparent RGBA PNG overlays. Fail validation
  for overflow or unsupported character coverage, and report safe-area violations for human correction.
- Treat requested font size as the upper bound in shrink-to-fit mode; fixed mode honors it exactly and grow mode is
  explicit opt-in. Include normalized custom placement, block italic style and independently styled multi-block layouts.
- Query Phase 3 aggregates read-only as evidence; do not copy reference wording or impose deterministic emotion-to-font
  templates. Keep all sample outputs, private crops, previews, reports and benchmark artifacts Git-ignored. The final
  visual review contained 24 compositions and passed layout validation; 113 tests passed.
- Rationale: Reuse the ARM64 Edge/Playwright proof, support Hindi shaping without network access and keep design evidence
  traceable while preserving the local-first architecture.
- Limits: Mobile readability and Hindi orthographic quality still require human judgment beyond browser layout and cmap
  validation. Reference photographs used for review are not production-licensed assets.

## ADR-001: Standard src-layout package

- Status: Accepted
- Decision: Use `src/reelstudio` with an installable `reelstudio` package.
- Rationale: Clear import boundaries and editable installation.
- Alternatives: Flat layout.
- Unresolved: None.

## ADR-002: Typer and YAML

- Status: Accepted
- Decision: Use Typer for CLI and PyYAML for configuration.
- Rationale: Lightweight, maintainable and appropriate for the Phase 1 scope.
- Alternatives: Click, argparse and JSON.
- Unresolved: Future provider configuration may require additional validation.

## ADR-003: SQLite for persistent data

- Status: Accepted for future implementation
- Decision: Use SQLite for persistent local state.
- Rationale: Built-in, local and low-overhead.
- Alternatives: File-only storage.
- Unresolved: Final schema is deferred.

## ADR-004: No premature future dependencies

- Status: Accepted
- Decision: Install only Typer and PyYAML for runtime plus Pytest and Ruff for development.
- Rationale: Minimize resource use and ARM64 compatibility risk.
- Alternatives: Installing the full future stack now.
- Unresolved: Browser, AI, image and embedding dependencies will be introduced only in their implementation phases.

## ADR-005: Windows ARM64 first environment check

- Status: Accepted
- Decision: Retain Python 3.12 ARM64 as the development and validation baseline.
- Rationale: The host is ARM64 and dependency binaries may differ.
- Alternatives: None in this phase.
- Unresolved: Check each future dependency against Python 3.12 ARM64 before adding it; use emulation only when
  explicitly justified and tested.

## ADR-006: CPU FFmpeg is the baseline

- Status: Accepted for future rendering experiments
- Decision: Use the verified x264 CPU path as the baseline; treat hardware paths as optional.
- Rationale: Synthetic 1080x1920 static, animated-still and moving-video outputs succeeded. The available FFmpeg executable is
  x64 under Windows emulation; listed hardware encoders do not prove Qualcomm hardware support.
- Alternatives: Require an unverified GPU encoder.
- Unresolved: Benchmark longer, real-world assets and power/thermal behavior in rendering phases.

## ADR-007: Reuse installed ARM64 Edge for browser typography

- Status: Accepted for future typography implementation
- Decision: Prototype with Python Playwright controlling installed Edge (`channel="msedge"`), and avoid a separate browser download.
- Rationale: Python ARM64 Playwright and Edge produced a transparent 1080x1920 screenshot with local Devanagari shaping.
- Alternatives: Install Playwright's matching Chromium; use x64 browser emulation; use FFmpeg text drawing alone.
- Unresolved: Compare premium bundled OFL fonts and verify final render quality/performance in Phase 4.

## ADR-008: Keep image metrics lightweight

- Status: Accepted
- Decision: Start with Pillow and NumPy for image metadata, resizing and simple color/brightness/edge metrics; use OpenCV only
  if a measured later-phase requirement justifies it.
- Rationale: Both Pillow and NumPy had native ARM64 wheels and passed isolated runtime checks. OpenCV's ARM64 wheel is
  documented but not needed to prove feasibility.
- Alternatives: Install OpenCV and a machine-learning framework immediately.
- Unresolved: Validate visual-composition metrics on an authorized, labelled reference set.

## ADR-009: Keep hosted AI conditional and avoid heavy local models

- Status: Accepted
- Decision: Keep Gemini and Groq integration conditional on verifying actual account/model free-tier availability and
  current terms. Do not require heavy local model inference, and never fall back silently to paid API usage.
- Rationale: 16 GB-class RAM, slow prior local CPU inference and no verified native Windows ARM64 PyTorch stack make local
  LLMs a poor baseline. Public free API limits are dynamic/conditional.
- Alternatives: Download a large local model or enable a metered provider by default.
- Unresolved: No provider integration until current account-level quota, region, privacy and billing conditions are
  verified in the appropriate future phase.

## ADR-010: Keep OCR optional

- Status: Accepted
- Decision: Do not make OCR a Phase 2 prerequisite. Consider a local OCR engine only after its Windows ARM64
  compatibility, accuracy on authorized references and practical value are established.
- Rationale: Tesseract executable compatibility on this host and Hindi accuracy were not verified; OCR cannot replace human interpretation of decorative or expressive Reel text.
- Alternatives: Require OCR for every reference or upload references to a hosted model.
- Unresolved: Evaluate only if Phase 2 analysis needs demonstrate measurable value; any installation or reference
  sharing follows the Human-Assistance Protocol.

## ADR-017: Stream photo frames to FFmpeg and composite approved typography last

- Status: Accepted and implemented; Phase 5 was visually approved by the owner on 2026-12-17.
- Decision: Prepare each still photograph once, generate one background frame at a time, composite the existing
  transparent Phase 4 overlay after any photo-only motion, and stream RGB frames to the existing CPU `libx264`
  encoder. Validate the resulting MP4 and decoded frames before publishing outputs.
- Rationale: This preserves static photos when requested, keeps typography stationary during optional motion, avoids
  intermediate frame files, and uses only installed local dependencies.
- Alternatives: Render typography into the moving image first, materialize every full-resolution frame, or require an
  unverified hardware encoder.
- Limits: A previous machine-specific Python-plus-FFmpeg working-set sample was approximately 390 MiB at 75-ms polling
  and may miss short peaks. The approved gallery's Pexels evaluation assets and provenance remain local and Git-ignored;
  they are not a bundled stock library. Automatic subject detection and background-aware text placement remain out of
  scope. Moving-footage rendering is implemented as a separate Phase 6 path; see ADR-018.

## ADR-018: Keep moving footage as a separate explicit render pipeline

- Status: Accepted and implemented; Phase 6 was approved by the owner on 2026-12-18.
- Decision: Add a video-specific validated JSON/Python spec and FFmpeg renderer while sharing Phase 5 value objects and
  tool discovery. Select the first video stream by default, retain a fixed explicit crop through the clip, apply optional
  user-requested processing, composite a Phase 4 RGBA overlay, remove all source audio and fully validate the final MP4.
- Rationale: Native video movement must be preserved and kept distinct from still-photo animation. Existing Phase 5
  crop/color/tool/output capabilities can be reused without replacing the approved renderer or adding dependencies.
- Alternatives: Route video through the still-image renderer, introduce automatic subject tracking or add a paid/cloud
  video service.
- Limits: HDR tone mapping, temporal subject tracking, trimmed-segment loops, crossfades and audio are excluded. Repeat
  applies to the complete source with a hard cut. Synthetic tests/benchmarks prove technical paths and timing only.
  Fifteen locally licensed evaluation Reels were visually reviewed and approved; creator attribution remains unverified
  for eight sources. The local-only provenance and gallery remain Git-ignored. Phase 7 may add a separate optional
  composition layer without changing this explicit rendering contract.

## ADR-019: Add optional local visual-metric composition over approved renderers

- Status: Implemented, validated and approved by the owner on 2026-12-18; checkpointed in the Phase 7 feature commit.
- Decision: Keep composition as a separate optional layer. Analyze already transformed background samples, generate a
  bounded candidate set, measure layouts with the existing Phase 4 Edge renderer, enforce explicit safe/protected
  regions, and render through the existing Phase 5 photo or Phase 6 video pipeline. Preserve manual typography as an
  explicit override. Use the Phase 3 knowledge base read-only with a capped soft score contribution.
- Rationale: Reuse approved local tooling and renderer boundaries, produce inspectable alternatives, and avoid cloud,
  model downloads, new dependencies or autonomous decisions.
- Alternatives: Change providers, use a downloaded vision model, modify static/video renderers to make autonomous
  choices, or infer protected subjects without evidence.
- Limits: Image luminance/edge/detail measures are not semantic understanding or subject tracking. Videos use fixed
  placements based on discrete samples; callers supply hard protected regions. Score priors do not prove creative
  effectiveness. Keep private galleries and source provenance ignored. Phase 8 may optimize and unify renderer invocation
  without changing the composition heuristics or importing private records into production outputs.

## ADR-020: Unify renderer invocation while preserving approved implementations

- Status: Completed, validated and owner-approved on 2026-12-21 after review of the revised Phase 8 gallery.
- Decision: Provide `ReelRenderer` over the existing composition layer and route all three background modes to their
  existing photo/video renderers. Batch the bounded candidate typography measurements in one local Edge page; cache
  font bytes and parsed cmap coverage with file size/mtime invalidation. Through the unified profile, use a midpoint
  cover by default and preserve explicit cover overrides. Keep older renderer and CLI entry points backward compatible.
- Rationale: Future creative modules need one stable API, while optimization evidence identified repeated browser/page
  setup and repeated font parsing as avoidable costs. Existing renderer encoding and full-output validation remain the
  proven implementation.
- Alternatives: Replace the photo or video renderer, add a third encoder pipeline, parallelize CPU work, or introduce
  additional dependencies.
- Limits: The API accepts an explicit background and text/composition constraints; it does not generate content,
  discover assets, recognize subjects or track temporal changes. Performance figures are machine-specific. The benchmark
  did not reliably measure peak Edge/FFmpeg process-tree memory or peak temporary-disk use. V05 and V02 were slower than
  baseline in final timing; aggregate median and mean improved. The revised gallery was approved by the owner on 2026-12-21.

## ADR-021: Centralize AI access behind a free-tier guarded intelligence layer

- Status: Completed, validated and owner-approved on 2026-12-21.
- Decision: Expose one capability-based request API, reuse Phase 2B's Gemini HTTP/key infrastructure, route only to the
  dated free-model allowlist, validate structured output locally, persist request accounting privately, and provide a
  deterministic mock. Keep Gemini as the only enabled live provider; do not infer Groq account eligibility from model
  availability. Keep reference-derived Knowledge Base context local unless separately authorized for transmission.
- Rationale: Later phases need stable task routing and centralized reliability controls without multiplying APIs or
  risking paid inference. Gemini is the only currently verified candidate for this unbilled project.
- Alternatives: Add another provider now, add a local model dependency, or allow automatic provider fallback.
- Limits: Gemini's exact project RPM/TPM/RPD is not visible from the available API and remains unknown. Google documents
  that free-tier inputs and outputs may be used to improve products. The initial ten live synthetic calls passed, though one sandbox connection was denied and a normal PowerShell probe
  received HTTP 503 after bounded retries. Prompt refinement covered 12 tasks: both 3.5 Flash Lite batches validated; the
  stronger 3.8 Flash batch timed out after two bounded attempts. One specifically authorized dimension-only KB aggregate
  was sent; raw private content was not. The unblinded quality review is small and mixed, and does not establish
  statistical superiority or sustained availability. Final regression passed 167 tests; Ruff lint/format and diff checks passed.
