# Automated Semantic Reference Analysis (Phase 2B)

Phase 2B is a corrective subphase before Phase 3. It does not alter the seven-stage, 25-phase roadmap. This document
records implementation, connectivity resolution and full-corpus validation as of 2026-12-14. The five-reference pilot
passed, and semantic analyses for all 120 unique references completed.

## Privacy and approval boundary

Reference assets and derived records are private. The user explicitly authorized Gemini transmission for the Phase 2
pilot and full analysis, limited to reference images and necessary extracted video frames; Groq is deferred unless Gemini
becomes unsuitable. The CLI still requires
`--allow-external-media` on each individual run as a technical guard. Provider adapters read keys from the ignored
project-root `.env.local` or the process environment; process environment values take precedence. Never paste a key into
chat, logs, source, or a committed config file. `.env` and `.env.*` are ignored except `.env.example`, which contains empty
placeholders only. The local file is present and ignored; credentials were not printed.

Groq documents that inference inputs/outputs are not retained by default, but may be temporarily logged for reliability or
abuse investigations for up to 30 days; its account controls offer Zero Data Retention. Its retained customer data is in
US GCP buckets. Google's unpaid Gemini terms
allow submitted content and responses to be used to improve products, with possible human review. That makes Gemini a
more sensitive choice for private references even though it supports images, video, structured JSON and India is an
available region. The user confirmed that their AI Studio project shows Free Tier, billing is not enabled, and the
configured key belongs to that project. A read-only model-list request authenticated and listed `gemini-3.8-flash`;
Google does not disclose the key's owner project through that endpoint. Gemini inference was authorized and performed
on the pilot. Groq's model-list request returned HTTP 403 with an opaque non-JSON body. Account-specific Gemini quotas
remain unavailable and are not a blocker.

## Provider feasibility

| Approach | Multimodal and structured output | Free/cost facts | Privacy and hardware | Current decision |
|---|---|---|---|---|
| Local Ollama + Qwen2.5-VL 3B | Image understanding and visual text/layout; video can be represented with ordered sampled frames. Ollama exposes JSON format support. Hindi/Hinglish quality needs pilot validation. | Model listing reports 3.2 GB download. No API fee or recurring quota. | Images stay on device. Ollama 0.40.22 is installed, but `ollama list` is empty. CPU time and peak memory have not been measured. | Retained as optional future fallback. The user declined downloading a local model now due to prior CPU cost and speed. |
| Groq `qwen/qwen3.8-27b` | Official vision docs list image input (up to 3 images/request, 2,048 image tokens each) and JSON mode. Analyze video from at most 3 ordered frames per request. JSON is validated locally against ReelStudio's schema. | Published Free Plan limits list 30 RPM, 1,000 RPD, 8K TPM, 200K TPD; exact account limits are unavailable. | User authorized Phase 2 reference/frame transfer. Provider documents up-to-30-day exceptional logs; Zero Data Retention is available in account controls. Current account returned HTTP 403 on read-only model listing. | Deferred; use only if Gemini becomes unsuitable and Groq free access is established. |
| Gemini `gemini-3.5-flash-lite` | Read-only model listing showed `generateContent`; official docs list image and video input and structured output. Analyses of all 120 references completed and passed local schema validation. | Official pricing lists Free Tier inference. The user confirmed the configured key belongs to the project showing Free Tier and billing disabled. Account quota numbers remain unavailable. | User authorized Phase 2 image/frame transfer. Unpaid terms permit submitted content and responses to be used to improve products, with possible human review. | Primary model used for the completed semantic corpus. |
| Hugging Face Inference Providers | Routed model availability and modalities vary. | Free users receive $0.10 monthly credits (subject to change); extra use is pay-as-you-go and requires credit purchase. | External transfer; provider-specific data handling. | Not a dependable zero-cost full-corpus option. |

Official sources: [Ollama Qwen2.5-VL model](https://ollama.com/library/qwen2.5vl), [Groq vision](https://console.groq.com/docs/vision),
[Groq rate limits](https://console.groq.com/docs/rate-limits), [Groq data handling](https://console.groq.com/docs/your-data),
[Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite),
[Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [Gemini terms](https://ai.google.dev/gemini-api/terms),
[Gemini available regions](https://ai.google.dev/gemini-api/docs/available-regions),
[Hugging Face inference pricing](https://huggingface.co/docs/inference-providers/pricing).

## Architecture and schema

- `references/semantics.py` defines schema version `1.0`, prompt version `phase2b-2`, provider-neutral requests/results and
  strict validation. Dimensions include content, emotion, background, aesthetic, typography, composition and motion.
- Each observation identifies a dimension and attribute, a typed value or `null`, confidence (`high`, `medium`, `low`,
  `unknown`) and evidence entries. Non-null values require evidence. Video evidence may include a timestamp. Confidence is
  model-reported and is not treated as calibrated accuracy.
- Relationships connect two supported dimension/attribute pairs and require evidence. The prompt prohibits causal claims,
  invented text, inferred motion from stills, and reproducing reference content as production copy.
- `semantic_providers.py` contains Gemini, Groq and localhost-only Ollama adapters. Cloud requests send prepared image
  bytes and minimal allowlisted dimensions/motion context only; local paths, file names, unrelated metadata and manual
  annotations are excluded. Provider error bodies are suppressed. Gemini output is capped at 4,096 tokens.
- Video analysis uses at most five chronological extracted frames (three for Groq), reusing the Phase 2 frame cache. The
  full source video and audio are not sent. Frame choice currently follows the existing sampler; scene-change intelligence
  is not implemented.
- `semantic_service.py` stores each result in local SQLite schema v5, keyed by unique reference ID with source hash,
  schema/prompt versions, provider/model, timestamp, usage, separate human corrections and sanitized error codes. It skips
  unchanged successful results, records request use before sending, bounds retries and stops at a configured daily
  request budget. Requests are sequential with a five-second inter-reference delay. Transient network/5xx errors receive
  up to three attempts with exponential backoff; HTTP 429 honors a valid `Retry-After` only when it is at most 60 seconds.
  Other responses are classified distinctly (HTTP status, DNS, TLS, socket permission, timeout, invalid JSON/schema or
  content block). Safe rate-limit headers, exception class/socket codes and model-reported token usage are persisted
  without provider response bodies or credentials. Changed source hashes invalidate cache. SQLite and reports are
  covered by `.gitignore`.
- Human annotations remain in their existing table and are copied into a separate corrections field; automated reanalysis
  does not overwrite those values.

The schema stores verbatim visible text only when the model reports it as legible. This content stays in private local
SQLite and reports; it is not fed into the production writing system by Phase 2B.

## Commands

```powershell
reel references semantic --help
reel references semantic --provider ollama --pilot --limit 10
reel references semantic --provider groq --pilot --limit 10 --allow-external-media
reel references semantic --provider gemini --id <reference-id> --allow-external-media
reel references semantic --resume --daily-budget 10
reel references semantic-status
reel references semantic-report
```

Do not run full collection processing until all five pilot references have successful, quality-checked results. Under
the accelerated Phase 2 authorization, proceed automatically when that gate passes; do not request routine approval.
The cloud flag is still required for each run. Credentials are read from `.env.local` or process environment variables.
The default Gemini model is `gemini-3.5-flash-lite`; Ollama remains optional and no local model download is authorized
at this stage.

The local HTML report is `references/reports/semantic-pilot.html`. It embeds private previews and results; do not share or
commit it.

## Test and validation status

Automated tests use synthetic payloads and mocked HTTP responses only. They do not consume provider quota or transmit
reference media. The test suite covers schema validation, unknowns, evidence, mocked adapters, persistence, cache reuse,
correction retention, database migration and the existing Phase 2 regression tests. Current results are recorded in
`docs/PROGRESS.md`.

## Execution results: 2026-12-14

### Connectivity root cause and resolution

- In the Codex restricted PowerShell execution, DNS resolution for `generativelanguage.googleapis.com` succeeded, but a
  TCP connection to port 443 failed with `PermissionError`, Windows `WinError 10013` (socket access denied). Python
  surfaced this as `urllib.error.URLError(reason=PermissionError(...))`. The earlier adapter grouped non-timeout
  `URLError` reasons into `network_unavailable`, hiding that distinction. The original failed rows retained only that
  category; the underlying per-request exception was not persisted at the time.
- The same DNS/TCP/TLS/HTTPS probe outside the restricted sandbox succeeded: DNS resolved, TCP connected, TLS 1.3
  negotiated and Google's unauthenticated discovery endpoint returned HTTP 200. No HTTP proxy variables or Python proxy
  settings were configured. This isolates the initial `network_unavailable` errors to Codex sandbox socket restrictions.
- Actual Gemini requests outside that restriction also received intermittent HTTP 503 responses from the model service.
  These were distinct from the sandbox denial and resolved through bounded retries. No HTTP 429 or free-tier quota
  exhaustion was observed.
- Video request bodies in the pilot were approximately 27–56 KB. No payload-size response occurred, so frame count,
  resolution and JPEG quality were left unchanged. Gemini's 300-second request timeout was retained because no confirmed
  timeout caused the failures. DNS, TLS, proxy and timeout faults were not observed outside the sandbox.

### Completed analysis and validation

- Inventory: 121 reference files (50 image files including one exact duplicate, and 71 videos), yielding 120 unique
  references (49 images and 71 videos). All 120 have complete semantic records using
  `gemini-3.5-flash-lite`. All five pilot references (three images, two videos) were visually reviewed against their
  source images or representative video frames before full-corpus processing.
- Phase 2A and Phase 2B were reviewed and approved by the project owner. Reported financial expenditure is $0; billing
  remained disabled and no paid services or local models were used.
- Database validation: 120/120 rows complete, 120/120 reference semantic statuses complete, source hashes and
  schema/prompt versions match, and all stored results pass local semantic-schema validation. The records contain 1,418
  observations across all seven dimensions and 184 evidence-backed relationships.
- API-reported usage totals are 511,973 input tokens and 163,167 output tokens for successful analyses. The local
  request-reservation counter is 261 for the UTC day; it includes retries and sandbox-denied attempts and is not Google's
  quota. Successful responses contained no account quota headers; no quota values are inferred.
- The user confirmed the configured Gemini key belongs to the AI Studio project showing `Free tier` and `Set up
  billing`; billing remains disabled. No paid service or local model was used.
- The private full semantic report is `references/reports/semantic-pilot.html`; the concise connectivity/completion
  checkpoint is `references/reports/phase2b-run-report.html`. Both are Git-ignored. The full report contains private
  previews and derived observations; do not share or commit it.

### Error handling and verification

The provider adapter now distinguishes HTTP status codes, DNS resolution, TLS verification/protocol errors, socket
permission denial, connection refusal/reset, request timeout, empty/blocked responses, invalid provider JSON and invalid
semantic JSON/schema. It persists only sanitized diagnostics and allowlisted rate-limit headers, never provider error
bodies, secrets or private payloads. Retryable network and 5xx errors receive at most three attempts with 2- and 4-second
exponential waits; inter-reference pacing is five seconds. `Retry-After` is honored only within the 60-second bound.

Verification: `python -m pytest` — 74 passed; `ruff check .` passed; `ruff format --check .` passed; `git diff --check`
passed. Tests include mocked DNS, TLS, socket, timeout, HTTP and model-response classification. Actual inference was
verified separately in the unrestricted PowerShell execution context.

To resume safely from native PowerShell if future connectivity work is needed:

```powershell
# Run from the ReelStudio project root.
.\.venv\Scripts\reel.exe references semantic --provider gemini --model gemini-3.5-flash-lite --resume --daily-budget 360 --allow-external-media
```

The current corpus is complete, and Phase 2A and Phase 2B have owner approval. Phase 3 has not started; begin it only when
the user explicitly instructs the project to do so.
