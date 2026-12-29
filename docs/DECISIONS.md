# Architectural Decisions

## ADR-051: Remove application-local Gemini daily caps and recover from temporary 503s

- Status: Accepted for the current application configuration on 2026-12-28.
- Decision: Disable ReelStudio-local daily request and estimated-token ceilings at the owner's direction. Continue recording provider-reported usage and conservative failed-request estimates. Preserve request pacing, free-tier model eligibility, provider error classification, and provider backoff. The web worker resumes saved work automatically up to three times after HTTP 503, reusing completed language tasks.
- Reason: The previous 16-request/20,000-estimated-token local caps were mistaken for Google's quota and could stop work despite unavailable account-specific limit data. Repeated 503 errors also required manual resume after each cooldown.
- Limits: Removing local ceilings does not change Google Free Tier limits, prove remaining account quota, or guarantee availability. HTTP 429 and persistent 503 responses can still pause generation. Failed calls with no provider usage report remain conservatively represented in the local ledger.
- Validation: Controlled tests cover unbounded local accounting, provider cooldown guards, and automatic 503 recovery. No new provider request was made to validate this change.

## ADR-050: Normal UI runs must generate fresh candidates

- Status: Accepted; Phase 23 development completed for conditional owner approval and checkpoint
  on 2026-12-27. Remaining production gates are documented separately.
- Context: Normal Generate previously selected saved-candidate evaluation through a false UI
  default, API default and worker `saved_only` argument. This created new session IDs while
  re-presenting historical text as new work.
- Decision: Default new UI/API runs to fresh provider generation. Saved-candidate reuse requires
  the explicitly labelled offline-evaluation control. Persist and show the generation mode for
  sessions and packages. Resume uses the existing session's mode and completed-stage state;
  provider failure must not trigger saved-candidate substitution.
- Evidence: API/UI regressions cover fresh default and explicit offline mode. Two independent
  browser-started sessions generated nine candidates each across English, Hindi and Hinglish. Each
  rendered three and selected two. The first session encountered bounded HTTP 503 and sandbox
  denial before successful native resumption. Both output sets remain evaluation-only and need
  owner review.
- Limitations: Consistent creative quality, production rights, complete web workflow acceptance and
  multi-day operation are not established.

## ADR-022: Phase 10 reuses the guarded AI and local knowledge layers

- Status: Accepted; Phase 10 completed and owner-approved on 2026-12-22.
- Reuse Phase 9 `IntelligenceClient`, verified free-tier routing, bounded retries, pacing and its private request ledger. Keep display text separate from structured candidate metadata.
- Query Phase 3 dynamically. The owner authorized sanitized short aggregate trait labels and support counts only. Drop profile identity, source associations, evidence, explanations, visible text and media before prompt construction.
- Persist prompts, results, rejection reasons and resume metadata in the existing ignored intelligence database. Deterministic language/script, length, exact-hash and within-batch similarity checks are safeguards, not worldwide originality or creative-quality claims.
- Keep semantic duplication, long-term diversity, quality ranking, background selection, trends, music, scheduling and rendering-direction decisions in their later phases.
- Initial connectivity and token-reservation failures were preserved in the local ledger. Subsequent native Windows Free Tier calls completed the separate prompt-v2, v3 and v4 pilots; see ADR-024. The 54-candidate evaluation was not run.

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

## ADR-022: Account local daily usage by the provider's quota date and reconcile only proven pre-inference denials

- Status: Accepted; this accounting policy remains in use after Phase 10 completion.
- Decision: Keep the existing local limits (16 reservations and 20,000 estimated input plus reserved output tokens),
  but bucket Gemini usage by the midnight-Pacific quota date documented by Google. On successful responses use
  provider-reported token counts when available. Reconcile only a request explicitly rejected by the local network
  sandbox before HTTP/provider inference; retain reservations for HTTP errors, timeouts and ambiguous outcomes.
- Evidence: The saved Phase 10 run was stopped by `local_token_budget` despite having no matching intelligence request
  reservation. The ledger had bucketed rows by UTC, mixing requests from an earlier Google quota day into its 16-request
  and 20,000-token bucket, and counted a `network_permission_denied` row with null HTTP status.
  Native PowerShell then passed the local budget check and reached Gemini, which returned HTTP 503 after bounded retries.
  The 18-candidate batch estimate is 594 input plus 2,970 reserved output tokens and fits within the unchanged cap.
- Alternatives: Raise local limits, erase the ledger, or reconcile uncertain provider failures. These were rejected
  because account quota values are unavailable and there is no reliable evidence of zero inference for HTTP/timeouts.
- Limits: Google's project/model quota values remain account-specific and unknown. Pacific DST date conversion is
  covered by boundary tests and assumes current U.S. daylight-saving rules. A 3-candidate probe and two 3-candidate
  English evaluation batches succeeded; a later 3-candidate request returned HTTP 503. The application pauses five
  minutes after two failed 503 attempts before a new reservation and resumes using 3-candidate batches. The current
  local token ledger has 620 tokens remaining, so it cannot safely start another batch in this quota day.

## ADR-023: Keep prompt refinements separately versioned and pilot-gated

- Status: Accepted; the v2/v3 pilot history is preserved as a separately versioned Phase 10 record.
- Decision: Preserve the prompt-v2 pilot and introduce prompt v3 as a separate version and task-key namespace. Use a six-case follow-up (two per language) when v2 review identifies specific weaknesses. Keep the full 54-candidate evaluation gated until the owner approves the latest pilot.
- Rationale: The v2 pilot passed structured usability checks but retained recognizable stock imagery in Hindi and scripted/generic humor. V3 adds a private cliché and spoken-rhythm review while preserving assigned format variety and all earlier candidates.
- Evidence: V2 completed 9/9 candidates. V3 completed 6/6 after the first English request returned HTTP 503 and the saved run resumed successfully after the configured cooldown. Preliminary review found improvements in Hindi heartbreak and Hinglish humor, with familiar turns remaining in English/Hindi love and Hinglish heartbreak.
- Limits: The targeted samples are small. Deterministic checks do not establish idiom, originality, emotional impact or audience response. The owner later approved the v4 direction; the planned 54-candidate evaluation was not run.

## ADR-024: Calibrate v4 with selected owner examples and local writing-shape evidence

- Status: Accepted; Phase 10 completed and owner-approved on 2026-12-22.
- Decision: Keep prompt v4 as the Phase 10 generation strategy. Select up to four owner-approved examples by requested language/theme/format, while locally checking all candidates against all examples for close lexical matches. Ask for a relatable concept and audience connection before writing the final on-screen text within one structured request.
- Reference boundary: Inspect private visible text locally only to derive coarse line/length/POV/question/quote structures. Send only structure labels and unique-reference support counts (minimum three). Require at least three matching references for category-level structure guidance; otherwise label fallback as language-level. Never send source text, IDs, evidence or media.
- Research boundary: Accept optional manually curated format, topic and unverified trend-note inputs. Do not implement automatic research or claim an item is currently trending.
- Evidence: Twelve live v4 candidates were generated, four per language. After final language validation, eleven passed and one English-only Hinglish-labelled candidate was rejected. The owner reviewed and approved the creative direction. The full 54-candidate evaluation was not run. One additional v2 English-only Hinglish label was reclassified. Across 36 stored candidates, none exceeded the calibration-example similarity rejection threshold.
- Verification: Full native Windows regression passed 193 tests in 65.32 seconds, including FFmpeg/FFprobe integration. Ruff lint, Ruff formatting check (113 files), `git diff --check` and private-artifact ignore checks passed. No additional expenditure was reported.
- Limits: The Hinglish validator uses a small Roman Hindi marker lexicon and can miss valid transliterations. Visible-text structure classification is heuristic. Similarity uses token-set Jaccard and does not establish worldwide originality. No audience response or trend effectiveness is measured.

## ADR-025: Use a paced, cached Pixabay adapter with private review and explicit media gates

- Status: Accepted; Phase 11 completed and owner-approved on 2026-12-23.
- Decision: Use the owner's configured free Pixabay key for its photo and video search endpoints. Keep discovery local-first: derive short visual queries locally, retrieve public metadata sequentially, score tag overlap and technical crop/duration locally, and persist candidate records and source provenance in ignored SQLite. Cache each response for 24 hours, observe provider rate headers/cooldowns, and use configured request pacing, result count, download size, library size, duration and portrait crop minima. Download only allowlisted Pixabay HTTPS URLs; validate image bytes locally and run FFprobe plus full FFmpeg decode for videos. Require owner review before a candidate becomes production eligible.
- Rationale: Pixabay provides a single documented API credential for photos and videos, source/creator listing URLs and public license information; using one provider avoids additional credential flows and paid services. Local persistence allows review and reuse without repeating searches.
- Evidence: Pixabay video search and downloads worked for the tested user-invoked workflow. Twenty distinct downloaded videos passed FFprobe/full decode; 10 were selected for the owner-approved gallery after metadata and sampled-frame inspection. Standard photo variants do not meet the configured 1080x1920 effective crop minimum; the owner's free full API access request remains pending.
- Privacy/cost: No private references, exact reference text or media are included in provider requests. The API key is never emitted by CLI/gallery; direct media URLs are excluded from JSON reports. No AI API or paid service was used; reported additional expenditure is $0.
- Limits: Provider titles/tags do not prove visual relevance. No automatic subject/face, text, negative-space or semantic scene detection exists. A few sampled frames can miss transient overlays or framing issues. Pixabay API documentation calls for real human requests, cautions against many automated queries, requires 24-hour search caching and prohibits systematic mass downloads; full-resolution entitlement does not extend these permissions. Pixabay's content license does not resolve third-party rights, trademarks, recognizable people, property permissions or all usage restrictions. Local acceptance and rights review remain required for each production asset.

## ADR-026: Add Openverse as a constrained alternative photo source

- Status: Accepted; Phase 11 completed and owner-approved on 2026-12-23 with the owner-approved reduced photo pilot.
- Decision: Add anonymous Openverse image search as a photo-only adapter alongside Pixabay, filtering to photograph category, large size, non-mature results and CC0/CC BY licenses. Preserve creator, source, title, license and attribution metadata. Validate downloaded bytes and actual decoded dimensions locally; reject derivatives that fail the existing effective 1080x1920 crop gate. Do not fall back to scraping or substitute metadata dimensions for measured image dimensions.
- Rationale: Openverse permits anonymous API search and exposes reusable-license metadata, providing a no-key option while Pixabay full image access is pending. Provider rate limits and source-host availability remain binding.
- Evidence: The owner accepted the reduced two-photo pilot: two distinct Openverse images passed actual dimensions and effective crop checks. Other “large” search results resolved to smaller derivatives; several source downloads returned HTTP 429 and were not retried. Anonymous search quota was exhausted. Pexels key issuance is paused and no key is configured; Pixabay full access is pending.
- Limits: Openverse terms prohibit scraping and rate-limit circumvention; the API does not verify individual license claims. Search-result metadata and tags do not prove image content, license rights or source-host reliability. Attribution and current license terms require review. The smaller sample is an accepted Phase 11 evaluation, not a general production asset library.

## ADR-027: Keep discovery user-invoked and apply provider-specific automation limits

- Status: Accepted for Phase 11; provider permissions were reviewed separately from media resolution access.
- Decision: Keep discovery as explicit user-invoked CLI actions, sequentially paced and cached for 24 hours. Do not schedule unattended search, run periodic polling, issue bulk query sweeps, scrape provider pages or evade rate limits. Preserve provider-specific terms and headers; parse `Retry-After` seconds or HTTP dates, persist the requested cooldown (bounded to 24 hours), and fail clearly during cooldown rather than retrying in a loop. A batch download stops at its first HTTP 429 after recording the provider response.
- Rationale: Pixabay's API guide says it is intended for real human requests, discourages lots of automated queries, requires 24-hour response caching and disallows systematic mass downloads. Full-resolution API approval governs access to image variants and does not independently authorize unattended search. Openverse's terms require adherence to rate limits, prohibit catalog scraping and circumvention, and make the user responsible for verifying individual license terms. Pexels cannot be integrated until a valid key is available and applicable terms/attribution can be applied.
- Verification: Mocked tests cover search and download HTTP 429 handling, `Retry-After` seconds, HTTP-date parsing, upper bounds, persisted cooldown diagnostics, synonym-aware phrase matching and separated rejection/failure report groups. The owner accepted a reduced evaluation gallery containing 10 videos and two Openverse photos. Full native Windows regression passed 224 tests, Ruff and format checks passed, and no further provider calls were made for this refinement.
- References: [Pixabay API documentation](https://pixabay.com/api/docs/), [Pixabay Terms of Service](https://pixabay.com/service/terms/), [Openverse Terms of Service](https://docs.openverse.org/terms_of_service.html), [Openverse API](https://api.openverse.org/v1/), [Pexels API documentation](https://www.pexels.com/api/documentation/).

## ADR-028: Resolve creative direction locally and reuse the existing renderer

- Status: Completed and technically validated after the owner authorized a final targeted aesthetic refinement; the final revised gallery is not represented as personally reviewed by the owner.
- Decision: Build deterministic, typed creative briefs from usable Phase 10 candidates, private aggregate Knowledge Base evidence and already-local backgrounds. Keep a future AI-assisted path possible but make no inference calls for this phase. Pass adaptive font-size preference, family/weight/style, automatic alignment/color, safe-area and background motion guidance to Phase 7/8 composition/rendering. Reject production briefs that reference evaluation-only or unaccepted media.
- Rationale: Existing local content, background and rendering functions are sufficient for a focused direction layer without transmitting private information, searching providers, adding dependencies or duplicating rendering behavior. Evidence and uncertainty remain inspectable.
- Evidence: Nine 1080x1920 multilingual MP4s use nine distinct autonomous local asset/mode choices and all pass FFprobe/full decode; final sampled contrast ranges from 4.546:1 to 18.174:1. The private gallery includes 360x640 previews, full-resolution encoded midpoints and before/after pairs. The full test and code-quality results are recorded in `docs/PROGRESS.md`.
- Limits: Provider tags and content metadata are weak indicators, not semantic vision. Query phrases cannot establish a match. Background negative space and scene meaning are not automatically detected. Gallery backgrounds are evaluation-only. The final revised gallery is not represented as personally reviewed by the owner.

## ADR-029: Keep Phase 13 evidence provider-specific and gate YouTube API requests

- Status: Provisional implementation decision; superseded for phase approval by ADR-036, which accepts development completion while retaining research-quality limitations.
- Decision: Use Google Trends Trending Now RSS for search-interest evidence and the official YouTube Blog
  RSS for editorial evidence. Store short normalized metadata and provenance, never raw feed payloads or
  audiovisual content. Keep the optional YouTube Data API adapter behind an explicit CLI flag and require
  valid public client privacy-policy and terms URLs before making a request. Keep private reference text,
  IDs, media and evidence local. Treat source text as untrusted data.
- Rationale: The Google Trends API is still limited alpha, Meta Content Library requires controlled
  research access, and RSS permits a no-key live path. YouTube Data API policies require accessible
  privacy disclosures and user agreement, and non-authorized API data needs refresh or deletion within
  30 calendar days. A local API key alone does not satisfy those conditions.
- Evidence: The initial native Windows RSS run received 10 Google Trends and 20 YouTube Blog entries.
  After rejecting a broad exam-news false positive, the final 30-day run retained two possible YouTube
  Blog metadata items and no Google Trends niche match. Two HTTP requests were made for that run. This
  does not meet the requested 15–25 relevant-item target.
- Limits: Provider-wide RSS is not query-specific; headlines and summaries do not establish audiovisual
  content or broad audience behavior. Search-interest buckets and YouTube metrics are not Instagram
  engagement. Public privacy/terms URL configuration and reliable expiry cleanup remain unresolved, so
  no YouTube Data API request was made. Phase 14 scoring and trend memory are out of scope.
- References: [Google Trends RSS export](https://support.google.com/trends/answer/3076011?hl=en-uk),
  [Google Trends API alpha](https://developers.google.com/search/apis/trends),
  [YouTube API Developer Policies](https://developers.google.com/youtube/terms/developer-policies),
  [YouTube Terms of Service](https://www.youtube.com/t/terms),
  [Meta Content Library](https://developers.facebook.com/documentation/meta-content-library).

## ADR-030: Disable YouTube API data for Phase 13 creative inference

- Status: Accepted implementation safeguard; final phase disposition is recorded in ADR-036.
- Decision: Do not call YouTube Data API Services for the current creative-research use. The adapter
  fails before credential or network access, the engine reports the use as disallowed, and local
  storage rejects YouTube API evidence. Privacy/terms pages and a 30-day purge mechanism cannot
  override the prohibited data use. Do not create an acceptance record or claim the owner accepted
  YouTube terms.
- Rationale: The official policy compliance guide prohibits inferring a video's category/type from
  API Data and prohibits merging API Data with other data; the policy document also prohibits using
  API Data to create new/derived data or metrics except where explicit audit/approval applies. The
  current Phase 13 plan depends on classifying search results and combining sources for creative
  conclusions, which is incompatible. The YouTube Researcher Program is limited to qualified
  academics at accredited higher-education institutions intending to publish research; eligibility
  has not been established.
- Data handling: No API data was fetched or stored. The local key is configured but not used. The
  general research deletion command clears database records/cache and the default private report;
  report retrieval excludes expired evidence. RSS evidence remains provider-specific.
- Policy hosting: `site/research-policy/` contains unpublished draft pages and a manual-only workflow.
  Publishing them requires a later explicit owner approval and does not enable YouTube API calls.
- References: [Developer Policies](https://developers.google.com/youtube/terms/developer-policies),
  [policy compliance guide](https://developers.google.com/youtube/terms/developer-policies-guide),
  [YouTube Researcher Program](https://www.research.youtube/policies/),
  [Meta Content Library](https://developers.facebook.com/documentation/meta-content-library).


## ADR-031: Use read-only Meta Business Discovery for selected Instagram creators

- Status: Implemented and live-pilot validated; Phase 13 disposition is recorded in ADR-036.
- Decision: Query only Business Discovery public metadata for a curated local list of professional accounts. Keep requests sequential and capped at 12 per run, persist pages immediately, use in-run cursors, skip known media IDs, and never fetch media URLs/objects. Label captions locally and mark tag-only hits as `query_match_only`.
- Evidence: On 2026-12-23, run `d80a850f-f847-477f-84ec-a17da29b31d2` received 65 records, saved 44 new unique records, skipped 21, found 34 possible caption matches, and reached four of five attempted accounts. The current 74-record active set has 47 possible, 25 unrelated and two tag-only records. The latest run reached the 12-request ceiling; one candidate returned an invalid-user-id error.
- Data handling: No media, AI or private reference content was sent. Captions, metrics, handles, IDs and derived labels are treated as Meta Platform Data and purged locally after 30 days on the next command; custom HTML exports need manual removal. SQLite is not encrypted at the application layer. Exact Data Protection Assessment applicability, production access and token expiry remain unknown.
- Limits: Language/category classifications are caption-only heuristics. Hindi dominates; English-like text is not verified English and one Hinglish label is marker-based. The pilot does not prove visuals, trends, long-term reliability or unattended readiness.
- References: [Business Discovery](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery), [endpoint permissions/pagination](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/business_discovery), [token debugging](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging), [Meta Platform Data FAQ](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/faq).


## ADR-032: Keep Phase 13 freshness, relevance, and token gates evidence-based

- Status: Implemented; the renewed-token live check passed. Final disposition is recorded in ADR-036.
- Decision: Use published timestamps for cumulative 7/14/30-day windows. Keep older captions as historical inspiration and missing dates unknown. Show only substantive caption-matched possible/relevant records in the default recent view; retain unrelated and tag-only records in collapsed diagnostics. Do not infer visuals, on-screen typography, sentiment or trend strength from captions/metrics.
- Watchlist: Add only publicly sourced candidates with recorded provenance. Business Discovery responses, not editorial descriptions, determine account access; current new candidates are unverified because Meta rejected the existing token.
- Retention: Enable SQLite secure-delete and compact/truncate after expiry deletion. Preserve command-triggered 30-day cleanup and explicitly describe unencrypted DB/offline timing limits; do not claim legal compliance.
- Evidence: Earlier pilot remains 74 records; refreshed classifier gives 45 possible, 27 unrelated and two tag-only. Current 30-day relevant count is 16 across two creators. One bounded native run returned token_expired_or_invalid after one request, with zero saved records. No additional live attempts follow until owner reauthorization.
- Sources: Meta [App Review](https://developers.facebook.com/docs/resp-plat-initiatives/app-review/introduction/), [data handling FAQ](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-handling-questions/faqs/), [DPA content/deletion](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/content), [token debugger](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging).


## ADR-033: Treat the debugger-valid/API-rejected token as unresolved

- Status: Resolved operationally by the owner-updated token; conditional development approval is recorded in ADR-036.
- Evidence: The owner reports a valid User token, required permissions and ReelStudio Page authorization. Owner-provided expiry is 2027-02-21 14:42:51 UTC and data-access expiry 2027-03-23 16:32:12 UTC. After updating `.env.local`, minimal Python and provider calls succeeded. The bounded niche run reached four accounts and saved 24 new records, all caption-classified unrelated.
- Resolution: The code-190 request started at 16:36:05 UTC; `.env.local` was written at 16:44:16 UTC. A metadata-only loader check found one token entry and no environment override/formatting issue. The new file value passed the minimal native Python query and the existing full-field provider request. The prior token is the supported root cause; the prior handler discarded the exact error subcode/message. No persistent provider or account/version configuration defect was found.
- Renewal: No automatic refresh exists. The owner must use the official same-app Meta flow, inspect token type/permissions/expiry in the Access Token Debugger and manually update the ignored `.env.local`. Token invalidation may occur before the displayed expiry.
- References: [Graph API Explorer](https://developers.facebook.com/tools/explorer/), [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/), [token debugging](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging), [long-lived token guidance](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived).


## ADR-034: Preserve sanitized Meta Graph error detail and distinguish API success from relevance

- Status: Implemented; conditional Phase 13 development approval is recorded in ADR-036.
- Decision: Keep provider request errors sanitized and retain bounded Graph code, subcode, type and message after replacing token values and removing URLs/authorization values. Do not include request URLs or auth headers in messages. A regression test covers redaction.
- Diagnosis: The earlier code-190 failure preceded the `.env.local` write by about eight minutes, supporting that a stale prior token was loaded. Local parsing, account ID and API version are correct. The updated token passed both the exact minimal Blue Bottle request and existing full-field provider request. The previous subcode was discarded; its exact message is unavailable. The current provider path is functional.
- Latest niche evidence: Run `579c16ab-5c59-46aa-8150-d628d37eaf3d` made 12 requests, reached four accounts, received 52 records, saved 24 and skipped 28. All 24 new captions were locally classified unrelated; zero new relevant records were saved. Do not loosen the filter or count external account descriptions as creative evidence. Phase 13 remains technically ready but its relevance/diversity gate requires owner judgment.
- Token lifecycle: owner-reported expiry 2027-02-21 14:42:51 UTC, data-access expiry 2027-03-23 16:32:12 UTC; no automatic refresh. Renew/re-authorize manually before expiration or earlier invalidation.

## ADR-035: Treat the watchlist batch as API-valid but relevance-insufficient

- Status: Implemented; owner-approved for conditional development completion under ADR-036.
- Evidence: Run `579c16ab-5c59-46aa-8150-d628d37eaf3d` reached four accounts in 12 requests, received 52 items, saved 24 new unique items and skipped 28 duplicates. All new captions had zero configured substantive topic matches and were classified unrelated.
- Decision: Keep the narrow classifier and accurately present the result; do not convert public account descriptions or hashtags into relevant creative evidence. The API is working, but the new batch does not demonstrate requested creator/content diversity.

## ADR-036: Conditionally complete Phase 13 development while retaining research and production gates

- Status: Accepted by the owner on 2026-12-23 for conditional development completion.
- Evidence: The updated owner-verified long-lived token passed a minimal native Python HTTPS request matching Graph API Explorer and the existing full-field provider request. The prior code-190 request preceded the local token-file write by about eight minutes; stale prior token state is supported by chronology, but the original subcode/message was not retained. The latest bounded watchlist run used 12 requests, reached four accounts, received 52 items, saved 24 unique records, skipped 28 duplicates and found zero new relevant captions. The native regression passed 275 tests.
- Decision: Mark Phase 13 development complete without claiming research-quality sufficiency or production readiness. Keep the narrow relevance filter. Current diversity/language coverage, metadata-only evidence and heuristic classification are limitations. Token renewal remains manual; production access, App Review/Advanced Access, exact DPA/Data Use Checkup obligations and unattended collection remain unresolved gates.
- Phase 14 boundary: The owner separately authorized Phase 14 on 2026-12-23. Its priorities are watchlist/creator diversity, multilingual coverage and research relevance, including evaluation of Tavily under then-current terms, cost and privacy rules. Never send Meta Platform Data or private reference material to Tavily.

## ADR-037: Bound Phase 14 web research and exclude unapproved Meta-derived analytics

- Status: Accepted implementation direction under owner-authorized Phase 14 (2026-12-23).
- Tavily: Use basic Search only, no generated answer/raw page content/crawl/images. Search queries contain public creative intents only. The local ledger reserves before network access and enforces 4 credits/day, 200/month, 4 queries/run. Uncertain failures remain counted; a confirmed pre-HTTP Windows socket denial is recorded at zero actual credits. HTTP 429 stops the current batch, persists a bounded cooldown and is not retried automatically. Recheck account terms and no-pay-as-you-go configuration. A one-day cache and 30-day evidence expiry are stricter local choices.
- Evidence: Store public result provenance and bounded snippets as editorial leads; source owners retain rights. Discard Tavily score as non-popularity data. A query hit alone does not imply relevance. Unknown publication date does not imply freshness. Keep RSS search-interest and editorial records source-separated.
- Meta: Do not derive trends, cross-creator engagement baselines or rankings from Meta Platform Data until the exact operation is permitted and applicable review is complete. Provider access is not analytics approval. Meta data never leaves the laptop for Tavily or Gemini.
- Trend memory: Persist source links and derived classifications in the existing SQLite file with cascading deletion; expire provider evidence and its derived memory together. No daily scheduler.
- Recommendations: If current signals are inadequate, return original, clearly labeled evergreen creative briefs from local generalized Knowledge Base traits; never fabricate a trend or transmit private KB data.
- Limitations: Tavily search cannot establish Instagram view counts or content visual properties, and short live pilots cannot establish longitudinal trend growth. The first bounded live pilot completed four basic searches and produced 19 unique URLs across 13 domains. All 19 lacked publication dates; zero direct creator leads were verified, and no Hinglish result evidence was observed. Only a few evergreen recommendations were available. The Phase 14 quality gate remains unmet; see `docs/PROGRESS.md` and the private report.
- Validation: The final native Windows regression passed 304 tests in 87.64 seconds with existing FFmpeg/FFprobe; Ruff lint and formatting passed. No paid billing was enabled; $0 additional expenditure is reported. The owner must review the private report before the Phase 14 completion decision. Do not commit/push Phase 14 or begin Phase 15 before that review.
- Alternative-provider check: Brave's recurring monthly credits require a card to activate, and its help prohibits retaining API results without a custom plan. Google Custom Search is closed to new customers and has a 2027-01-01 transition date for existing users; Bing Search APIs retired in 2025. Existing RSS feeds remain an insufficiently targeted supplement. Tavily is the best currently verified fit for no-card/no-paid operation, but its live results did not satisfy the quality gate.

## ADR-038: Tighten Phase 14 evidence quality and retain honest uncertainty

- Status: Implemented under Phase 14 authorization; owner review pending (2026-12-24).
- Search: Separate eight public query purposes across English, Hindi and Hinglish. Use an Instagram domain filter for creator profile leads and provider-supported date metadata/time ranges for editorial searches. Keep query intent tags distinct from creator language/category evidence.
- Feedback: Persist aggregate query-family outcome counts with classifier versions. Do not let v1 broad-match counts train v2; downrank repeatedly low-yield queries and creators, but do not permanently exclude either from future sampling.
- Relevance: A matching title/snippet term alone is insufficient. Reject search-only Instagram posts, generic quote collections, SEO/marketing, creator tools and unrelated feature news as evidence. Provider dates remain unverified until the publisher page is checked. A profile's API accessibility is not creator qualification.
- Knowledge Base: Return 15 distinct original evergreen briefs as editorial suggestions when web evidence is insufficient. Use local aggregate visual traits selectively, disclose zero topic/language profile matches, and never convert historical support into a current-trend claim.
- Cost: Local Tavily limits are 10 credits/day, 300/month and ten queries/run. The current ledger after the pilot is eight credits today and 12 this month; no paid billing or additional expenditure occurred.
- Evidence and status: Eight new basic searches retained 57 unique URLs in total; none is source-reviewed relevant, all dates remain unknown and no trend signal is supported. One direct profile lead passed one bounded Meta API-accessibility check, with creative suitability unverified. The owner has not reviewed this revised report. Phase 14 remains in progress and must not be committed/pushed or marked complete before owner review; Phase 15 has not begun.
- Final verification: 311 native Windows tests passed in 71.06 seconds with existing FFmpeg/FFprobe; Ruff lint and formatting passed; `git diff --check` passed; no ignored private files are tracked.


## ADR-039: Resolve creator identity from saved original Reel links with bounded owner review

- Status: Implemented under owner-authorized Phase 14; final owner review and Phase 14 completion decision pending (2026-12-24).
- Evidence: The local manifest contains 71 unique successful video URLs and shortcodes mapped to reference IDs. Nine references with exact English/Hindi/Hinglish local labels were tried using the available public page reader; zero were accessible in that context. This does not establish platform-side unavailability.
- Decision: Do not use unofficial scraping, bypass login, or repeat broad searches. Provide nine local previews and original links in a private one-time mapping gallery. The user may export a JSON mapping and import it to the local watchlist. Validate usernames and canonical link/shortcode pairs.
- Verification semantics: An owner-reviewed publishing username is evidence for that specific Reel reference. It does not assert that the publisher authored the original material, has a consistent account-wide creative style, is currently active, or is accessible through Meta API. Creator qualification remains independent.
- Gate: Current direct-link recovery added no username. The existing visible image credit remains unverified and no new creator is qualified. Phase 14 quality acceptance remains unresolved pending owner mapping or explicit conditional completion approval; Phase 15 is not authorized.
## ADR-040: Require Latin-script production text while separating language metadata

- Status: Implemented under Phase 14 authorization; owner completion decision pending (2026-12-24).
- Decision: New production output is limited to English, Hindi written as Roman Hindi, and Hinglish, all using Latin-script letters. Store content language, script and presentation independently; preserve historical source scripts and evaluation records.
- Validation: Prompt v5, deterministic candidate checks, research metadata and creative-direction validation carry the contract. Devanagari and Urdu letters are rejected from new production text. The 15 local evergreen recommendation labels passed script/language consistency tests.
- Limitation: Lexical language identification is heuristic and can miss spelling variants and code-switching nuance. This does not upgrade current trend evidence or production authorization.

## ADR-041: Keep Phase 15 music guidance local and separate from audio licensing

- Status: Superseded by ADR-042 for track identity/retrieval. Its rights boundary and no-audio
  decision remain in force (2026-12-24).
- Decision: Rank up to three category- and context-specific mood/search directions from saved
  candidates (preserving their historical scripts) or Latin-script validated creative briefs.
  Score emotional fit, visual atmosphere,
  reading pace, language fit, energy, owner preferences and recent repetition transparently.
- Evidence boundary: The engine and 15-case private gallery assert no track title/artist, current
  popularity, Instagram catalog availability or usage rights without source evidence. Local
  Knowledge Base inspection found zero music/audio profiles among 16 aggregate profiles, so no
  historical music traits are claimed. No source content or audio is retrieved.
- Source decision: Meta's publishing docs do not establish music-catalog access. Apple's store
  metadata/previews are promotion-restricted and would not establish Instagram rights. MusicBrainz
  is limited to one request/second and supplies metadata rather than Instagram popularity/licensing.
  Spotify's current Web API restrictions do not support a useful recommendation integration.
  None is configured; local recommendations remain available without credentials or network.
- Storage and boundary: Store recommendations, local preference labels and feedback in additive
  tables in the ignored existing `data/intelligence.sqlite3`. The gallery has no audio or unrelated
  background preview; atmosphere/mode inputs are labelled as compatibility exercises.
- Cost: No provider calls, audio generation/downloads, billing or new dependencies; additional
  expenditure is $0.
- Gate: Technical validation and owner review of
  `references/reports/music-recommendation/phase15-review/index.html`. Do not commit/push Phase 15
  before approval or begin Phase 16.

## ADR-042: Recommend named songs from a metadata-only India-store catalog

- Status: Implemented and owner-approved for development; checkpoint authorized (2026-12-24).
- Decision: Extend, rather than replace, the local compatibility engine with up to three named
  songs from parsed Apple India Store identity records. Store title, performer, record ID, official
  store URL, retrieval timestamp, store country and album; derive an optional version label only
  from the returned title. Keep editorial mood/category/energy/tempo/vocal suitability separate
  from provider facts. Preserve mood/search directions only as an explicit fallback.
- Pacing and fields: On-demand requests are capped at 50 rows, use a 15-second timeout and a
  persisted four-second minimum interval (about 15 calls/minute). The adapter allowlists identity fields and discards
  preview/artwork URLs and all audio-related promotional data. No credential is required. Apple
  documents an approximate 20-request/minute limit and recommends minimizing result counts and
  caching for larger use; Phase 15's pacing is conservative.
- Ranking: Primary/secondary category and editorial mood lead; visual atmosphere, motion, reading pace, soft
  language fit, energy, local preferences, metadata freshness and editorial confidence refine the
  order. Recent suggestion/selection penalties and distinct-artist/mood selection reduce repetition.
  Scores are comparative heuristics, not engagement predictions.
- Evidence boundary: A Store result verifies catalog identity metadata only. No current popularity,
  Instagram trend, Instagram availability or use-rights claim is inferred. The local KB has no
  music profiles; no reference media or exact reference text was sent externally. Owner must
  confirm each track in Instagram for account, region and intended use.
- Evaluation: 247 parsed identity records and 49 editorially tagged tracks support a 15-case
  gallery with 15/15 named-track primaries (five English, five Roman Hindi, five Hinglish) and
  45 named options. Actual local Phase 12 evaluation-only backgrounds show muted video or photo
  previews with provenance and current-use warning. No audio, lyrics, previews, artwork, media
  downloads, Tavily/Gemini calls or paid services are used. Reported additional expenditure: $0.
- Gate: Phase 15 commit/push is owner-authorized. Phase 16 is separately authorized; keep its
  changes uncommitted pending review and do not begin Phase 17.

## ADR-043: Keep originality decisions local, layered and uncertainty-aware

- Status: Implemented and owner-approved for development; checkpoint authorized (2026-12-24).
- Decision: Persist typed creative fingerprints, lifecycle events, comparisons and owner override
  audit records in additive tables in the ignored intelligence SQLite database. Hard-reject only
  normalized exact text and exact private-reference text-hash matches. Near text, explicit or
  mapped concepts, perceptual asset matches and repeated creative patterns generate review or
  warning signals; diversity contributes only a bounded soft penalty.
- Similarity: Use NFKC/case/punctuation/whitespace normalization, character trigrams, token
  Jaccard, sequence similarity, a small Roman-Hindi spelling map, explicit concept IDs and a tiny
  local English/Roman-Hindi phrase map. Use SHA-256/provider asset IDs and local image dHash; only
  compare moving-video frame hashes when a caller supplies them. Shared category, mood or
  atmosphere alone is not duplication evidence.
- Memory: Keep generated/evaluated/rejected/selected/exported/published lifecycle events separate.
  Export is not publication. Rejected records do not count as selected/exported/published history.
  Owner overrides require a reason and do not clear production, privacy or licensing gates.
- Evidence: 12 synthetic expected-decision fixtures agree with current rules; eight actual Phase
  12 briefs with evaluation-only backgrounds are in the private gallery without being labeled
  ground truth. Private reference wording is checked through existing local hashes; paraphrases and
  distinctive reference structures remain undetectable from those hashes.
- Limits: Semantic and cross-language comparisons are heuristic; no global uniqueness, plagiarism
  or copyright conclusion is available. Image dHash can produce false matches/misses and moving
  footage is not decoded for new frame samples. Phase 17 quality and Phase 18 ranking/regeneration
  remain out of scope. No dependency or additional expenditure.
- Validation: 29 focused Phase 16 tests and 371 full native Windows tests passed in 68.86 seconds
  with FFmpeg/FFprobe. Ruff lint and formatting passed (162 Python files).

## ADR-044: Keep quality assessment evidence-aware and separate from selection

- Status: Phase 17 completed for development and owner-approved on 2026-12-24; checkpointed on
  `origin/main`. Phase 18 has not started.
- Decision: Assess pre-render metadata and post-render encoded media in separate stages. Each
  check records a status, evidence, confidence and actionable recommendation. Preserve unknowns as
  `not_assessed`; independent creative, technical and production-use outcomes never collapse into
  one score.
- Technical evidence: Post-render checks use FFprobe metadata, FFmpeg full decode and up to three
  sampled frames for gross near-black defects. Composition JSON may provide renderer-measured font
  size, safe-area bounds and contrast. Missing signals are not reconstructed from pixels.
- Creativity boundary: Text length, script and reading-time estimates are deterministic heuristics.
  Optional Phase 16 results can be attached, but they do not prove global originality. Semantic
  background fit, visual beauty, human-like language, emotional resonance, nuanced music fit,
  continuous readability and likely audience response still need review.
- Storage: Assessment versions and owner feedback are append-only tables in the ignored
  intelligence SQLite database. Feedback requires a reason and never changes the saved assessment.
  Ranking, selection and regeneration remain Phase 18 work.
- Evaluation: The private gallery contains nine fresh current-language renders and eight controlled
  encoded defect cases. The controls matched their intended targeted check outcomes (8/8), but no
  independent adjudicated dataset exists; accuracy, false-positive/false-negative rates and
  aesthetic success are not claimed.
- Historical validation status (superseded by the final native validation below): Seven focused
  tests passed in 0.10 seconds; Ruff lint and formatting passed.
  Full suite attempt: 349 passed, four FFprobe-dependent tests failed and 25 multimedia checks
  skipped in 34.15 seconds because this process cannot resolve FFmpeg/FFprobe. Native full
  regression remains required before Phase 17 review. No paid service, inference, dependency or
  additional expenditure.
- Validation: Native Windows regression passed 342 tests in 67.33 seconds with FFmpeg/FFprobe;
  Ruff lint and formatting, `git diff --check`, and Git-ignore checks passed. Reported extra cost
  is $0. The private gallery remains pending owner review.

### ADR-044 refinement record (2026-12-24)

- The earlier three-sample implementation and FFmpeg-unavailable validation paragraphs above are
  historical and superseded by this refinement record.
- Evidence now hash-binds brief, text, composition, renderer manifest, background and exact encoded
  output. Mismatched/stale inputs are rejected. Renderer-provided text bounds, safe area,
  transformed-background contrast and sample metrics are consumed without claiming OCR from output.
- Post-render checks use five distributed samples plus full decode and stream/container/FPS/aspect/
  duration/audio policy. Moving-footage freeze screening is coarse and mode-specific; static photos
  are not treated as freezes. Optional unknowns do not block all candidates; required missing
  evidence requests review, and critical failures override scores.
- Fresh private nine-Reel validation covers English, Roman Hindi, Hinglish and all three modes. Four
  encoded controls observed the intended wrong-resolution and all-black failures, moving-freeze
  warning and invalid-container failure. Eleven pre-render synthetic cases remain branch fixtures,
  not human-labelled truth. Encoded clipping/glyph/low-contrast defect detection is not yet
  demonstrated.
- Phase16 local originality history and Phase15 named recommendation metadata are connected. Music
  is metadata-only; no song audio is retrieved or analyzed. Eight encoded controls cover technical,
  motion and text-related cases; text fixtures use known bounds/colors, not OCR or generalized pixel
  analysis. Native regression: 387 passed in 72.72s. Final Ruff lint/format, privacy and diff checks
  passed. Additional expenditure $0.
  Final owner review approved Phase 17 for development completion. Phase 18 opening requirements
  are mandatory and documented in `ROADMAP.md`; Phase 23 comprehensive validation remains required.

### ADR-044 completion record (2026-12-24)

- Nine representative Reels all scored 80.6 at 71% assessment coverage; the current score does not
  meaningfully differentiate them. All nine originality results remain `review_required`.
- Synthetic music-mismatch and duplicate-history fixtures returned `pass`; Phase 18 must correct
  and verify these cases before consuming the signals for selection.
- Text defect controls rely on fixture-supplied geometry/color, not general OCR or arbitrary
  encoded-pixel analysis. Missing-glyph, continuous readability, semantic background fit, emotional
  authenticity and subjective aesthetic assessment remain limited.
- Evaluation backgrounds remain production-ineligible. Music popularity, Instagram availability
  and rights are unknown. Phase 17 development completion is not production readiness.
- Gallery timing means: pre-render 0.010 s, post-render 1.649 s and render 7.409 s per Reel. Native
  Windows regression passed 387 tests in 72.72 seconds; Ruff, formatting, diff and privacy checks
  passed. Additional expenditure: $0.

## ADR-045: Keep ranking evidence-aware and correction revision-bound

- Status: Phase 18 is authorized and implemented for owner review as of 2026-12-25. Do not
  checkpoint it until approval; Phase 19 has not started.
- Decision: Rank only explicit evidence with visible coverage, confidence and score upper bounds.
  Hard technical, originality, language and production authorization gates remain separate from
  weighted preference. Evaluation mode may expose an ineligible candidate for comparison but never
  changes its production status.
- Selection: A bounded pair-aware selector blocks exact and same-language near-duplicate text and
  rewards available differences without mandatory distribution quotas. Equivalent evidence may
  tie. Scores are not predicted audience engagement.
- Corrections: The planner accepts known Phase 17 issue IDs and typed component inputs. Every
  change creates an immutable revision. Render-affecting changes require exact-revision rerender
  and reassessment. Music-only changes preserve silent render evidence, mark music assessment
  stale, and never download audio. Actions are bounded and persisted with append-only history.
- Evaluation: Two actual component correction paths passed (a synthetic clipped-text rerender and
  a local music metadata replacement); background replacement was blocked because no eligible
  alternative exists. This is not a six-case benchmark. Two selected sample candidates remain
  review-required and production-ineligible. Originality and aesthetic judgments remain
  incomplete.
- Privacy and cost: Private candidate text, reports and SQLite records remain local/Git-ignored.
  No inference, provider request, download, dependency or paid service was used. Additional
  expenditure is $0.
- Validation: Final native Windows test, Ruff, formatting, diff and Git privacy results are
  recorded in `docs/PROGRESS.md` after final verification.


## ADR-046: Orchestrate existing engines with resumable, production-gated sessions

- Status: Phase 19 completed for development, owner-approved and checkpointed at `bff4652` (2026-12-26).
- Decision: Use a local versioned session and idempotent operation events to coordinate existing content, direction, music, quality, originality, ranking, renderer and report interfaces. Do not introduce a parallel creative engine or cloud orchestration service.
- Resource rule: Fresh generation is capped to one sequential call per supported language by default and preflighted against the existing Gemini ledger. Completed language batches and renders are reused on resume. No mock content is substituted for missing live inference.
- Eligibility: Evaluation outputs remain explicitly evaluation-only. Production selection fails closed when owner-accepted local background authorization is absent; named song metadata is not proof of platform availability or rights.
- Evidence: Fresh pilot produced nine candidates, three renders and two evaluation package selections from three Gemini requests. Offline run used no provider requests. Explicit static, animated-photo and moving-footage renders passed local decode checks. Controlled layout correction passed post-render assessment; synthetic music mismatch was locally replaced and reassessed without rerender; background replacement failed closed. Additional expenditure reported as $0.
- Limitations: The correction cases are targeted fixtures, not the six-case benchmark. Evaluation assets remain production-ineligible; mode selection was explicit; score calibration and semantic/aesthetic evidence remain incomplete. Phase 20 owns the user interface and output-management layer.


## ADR-047: Keep the Phase 20 application local and reuse the pipeline API boundary

- Status: Owner-approved for development completion and authorized checkpoint (2026-12-26).
- Decision: Serve a built React/TypeScript single-page application and its validated API from the existing Python process, bound to `127.0.0.1`. Use the standard-library threaded HTTP server and existing SQLite pipeline store; do not add a second service framework, cloud database, provider-facing browser code or authentication system.
- Persistence: Keep preferences, creative review events, idempotent request keys and revision lineage in additive tables in the ignored intelligence database. Existing pipeline session state and package manifests remain authoritative for generation and outputs.
- Safety: Default to saved-only generation. Require an actual JSON boolean to opt into live inference. Preserve evaluation/production separation and enforce production export eligibility in the server. An owner creative decision cannot authorize media rights.
- Scope: The UI exposes the locally supported music-only regeneration path. Other regeneration requests return a clear conflict instead of pretending to regenerate. Cancellation and scheduling remain unavailable.
- Validation: Browser checks confirmed actual 1080x1920 media playback, responsive layouts, local-only network traffic, synthetic approval/rejection persistence and supported music-only revision lineage. Additional regression results are recorded in `docs/PROGRESS.md`.
- Tradeoff: Use project CSS and local system fonts to avoid extra packages or external font requests. The API and UI remain local-first; no production hosting or publishing path is added.
- Visual refinement: Use installed Book Antiqua for editorial headings and Segoe UI for interface text; apply regional ambient glow and smooth transitions rather than fetch web fonts. Keep a short centered brand reload state and gentle background/spark/status motion. Honor reduced-motion settings.

- Final owner review: Details/provenance and song-alternatives panels are viewport overlays that do not reflow either Reel player. The smallest interface text was increased modestly. Desktop and mobile checks confirmed stable player geometry.

## ADR-048: Schedule through the existing local pipeline and durable ledger

- Status: Phase 21 completed for development and owner-approved; recurring task remains disabled (2026-12-26).
- Decision: Use one user-scoped Windows Task Scheduler task that invokes `reel schedule run` from the project root. Keep configuration and unique local-date execution identities in additive tables in the existing ignored SQLite database. Reuse `PipelineEngine` and its resumable sessions rather than creating a scheduler-specific content pipeline.
- Concurrency: Claim occurrences in a SQLite transaction and use a separate persistent pipeline-operation lease shared by UI, CLI and scheduled invocations. This prevents duplicate occurrences and concurrent pipeline work across processes.
- Recovery and budgets: Start-when-available catches only the latest relevant occurrence; an interrupted execution reuses its saved session after its lease expires. Retries are capped at two after the initial attempt, with a configured 5–60 minute cooldown. Existing provider ledgers and production preflight remain authoritative.
- Activation: Save configuration disabled by default. Persist enabled state only after Windows confirms registration and enabled status; require explicit UI or CLI confirmation. The owner has not selected a time or activated recurring generation.
- Test boundary: The one-time Task Scheduler check uses saved evaluation candidates with no provider calls. It does not claim live creative quality or production readiness. Full native execution evidence and the AC-only timer limitation are recorded in `docs/PROGRESS.md`.
- Cost and privacy: No new dependency, hosted service or paid provider; credentials remain outside task arguments. Additional expenditure is $0.
- Limitations: An interactive user must be signed in and the laptop powered on and connected to AC for daily generation. No wake-from-sleep or system power setting is changed. The status-only trigger was timed and observed; the AC-only daily generation trigger was not tested while connected to AC. The current settings expose two stable zones (Asia/Kolkata and UTC); broad Windows/IANA timezone mapping is not implemented. Normal fresh UI generation and Phase 23's broader end-to-end quality gates remain open.


## ADR-049: Measure static frames within matching H.264 reconstruction states

- Status: Phase 22 implementation is completed, validated and owner-approved; checkpoint authorized (2026-12-27).
- Evidence: The Phase 19 static false-positive MP4 was not retained. An identical-frame encoded
  fixture reproduced large I/P reconstruction differences. The old start/mid/end metric can compare
  samples from different GOP reconstruction states even when source frames are identical.
- Decision: For static-photo mode, inspect FFprobe picture types and compare exact-index P frames
  within the longest single GOP. Keep the 1.5 mean-difference failure bound; retain changed-pixel
  fraction as a diagnostic rather than an independent failure gate. Preserve full FFprobe and
  full-decode validation. If suitable P-frame metadata is unavailable, retain the timestamp-based
  fallback and report its sample policy.
- Trade-off: Single-GOP sampling can miss very slow changes spanning GOP boundaries. A complementary
  cross-GOP structural comparison now downsamples and blurs frames before checking; the controlled
  identical-texture fixture measured 1.0326 while slow one-pixel-per-GOP shifts measured 3.1279 to
  6.3684 against a 2.0 bound. This is not a universal semantic motion detector. The prior rejected
  output cannot be retrospectively reclassified.
- Reliability slice: Add local health/storage commands, a 256 MiB free-space preflight, payload-
  redacted rotating stage logs and a consistent SQLite backup/isolated-restore path. The fixed
  reserve is documented, tested and does not trigger deletion.
- Performance/cost: Three repeated same-input runs per mode and three saved-only pipeline repeats
  report medians/ranges for wall time, stage/render time, process-tree CPU/working set and temp
  footprint in `operations/reliability.md`. Historical Phase 19/22 work differed and is not a
  valid before/after comparison; no speedup is claimed. All 465 collected native tests passed across
  bounded groups; some combined invocations ended in `KeyboardInterrupt` at the cross-GOP fixture,
  which passed in isolation. Ruff lint/format and diff checks passed. No provider calls, dependencies
  or expenditure were added. Phase 22 is owner-approved; the AC-connected one-time scheduler test
  remains outstanding. Phase 23 is authorized after this checkpoint.


### ADR-045 Phase 23 current package evidence and review boundary (2026-12-27)

- Status: Accepted for conditional Phase 23 development completion and checkpoint. Final native
  validation on 2026-12-27 passed 490 tests in bounded groups. Python/frontend quality checks and latest selected
  MP4 validation passed; see `history/phase23-validation.md`.
- Decision: Preserve the owner-approved typography size and placement. Package/API presentation must expose genuine named-song metadata or an explicit unavailable reason, the linked local originality result, and source-to-render background lineage. Do not infer rights, global originality, current music popularity or owner acceptance.
- Evidence: Four independent fresh UI/API sessions generated 36 candidates. The latest selected one Hindi and one Hinglish Reel with three named catalog options each; both local originality checks compared 12 records with zero similarity signals. Treatment and source/output hashes match the package manifest. The AC-only one-time scheduler test completed naturally in offline mode with zero provider requests and was removed; recurring automation remains disabled.
- Validation: Native regression and frontend checks are listed in `history/phase23-validation.md`. The latest packages were playable through the MP4 range endpoint, evaluation export returned 206, and production export correctly returned 403.
- Limits: The originality system is heuristic; automatic selection is not owner acceptance; transformations do not create rights; current song availability/rights remain unknown; production backgrounds remain unavailable; the six-case correction benchmark uses controlled fixtures and does not replace owner review; no multi-day pilot is claimed. Phase 24 is authorized after this checkpoint.


### ADR-050 Phase 24 local, revision-bound owner feedback (2026-12-27)

- Status: Approved for development completion and checkpointed on `origin/main` (2026-12-27).
- Decision: Store feedback in the existing ignored intelligence SQLite database and require exact
  candidate, revision, and session association. Keep every edit versioned; imports are idempotent;
  reset removes prior records from learning while preserving history. Synthetic tests use separate
  temporary databases and are not included in owner summaries.
- Preference rule: Use simple confidence `n/(n+3)`, two-example minimum for most learned traits and
  three for learned font-family choice. Keep explicit instructions, hard gates, recent-history and
  diversity penalties authoritative. Bound owner ranking, metadata background, font-family, and
  music catalogue adjustments. Component feedback affects only its corresponding traits; a
  regeneration request does not count as rejection.
- Privacy: No feedback text, notes, identifiers, or private reference material is sent to AI or
  research providers. The Phase 23 owner export must match exact revisions still present locally.
- Validation boundary: Synthetic tests show persistence and specified deterministic influence only.
  The local Phase 24 store has no genuine owner rating; creative improvement is not established.
  Production asset authorization, song rights/availability, generation budget controls, publication
  and recurring scheduling are unchanged.
- Final validation: The native suite collected 500 tests and bounded groups covered all test modules;
  frontend Biome, TypeScript, Vite build, Ruff lint/format, privacy and diff checks passed. No extra
  expenditure was incurred. See `engines/feedback-personalization.md` and the private review report.
