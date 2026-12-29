# Phase 9 — AI Intelligence Layer

## Status

Phase 9 was completed, validated and user-approved on 2026-12-21. Phase 10 used this layer for a 12-candidate prompt-v4 multilingual pilot and was completed, validated and owner-approved on 2026-12-22. Its final status and evidence are recorded in [Multilingual content generation](content-generation.md). Phase 11 is completed and owner-approved; Phase 13 is conditionally completed for development; Phase 14 is authorized and in progress. It uses no AI inference and keeps Meta data out of external queries. Phase 13 does not send research results to Gemini or another model. YouTube API data is disabled because current policy guidance conflicts with the intended creative classification and cross-source inference; see [Automatic internet research](internet-research.md).

## Provider selection and dated evidence

Research checked against official provider documentation on 2026-12-21:

| Candidate | Capabilities and cost evidence | Decision |
|---|---|---|
| Google Gemini `gemini-3.5-flash-lite` | The current Google model/pricing pages list the model and show Standard free-tier input and output as free of charge. It accepts text and image inputs. India's region is supported. | Primary allowlisted candidate. The owner previously confirmed that the configured API key is from the same AI Studio project that visibly showed Free tier and Set up billing, with paid billing disabled. A 10-case synthetic inference evaluation has now succeeded. Account-specific limits remain unknown. |
| Groq `qwen/qwen3.8-27b` | Official Groq pages list text/image input, reasoning, vision and JSON modes. The current Free Plan rate-limit table lists this model. | Not enabled. The project's prior Groq request returned HTTP 403; the account's present plan and model access have not been verified. Do not route or fall back to it automatically. |

Official references: [Gemini models](https://ai.google.dev/gemini-api/docs/models), [Gemini pricing](https://ai.google.dev/gemini-api/docs/pricing), [Gemini rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [Gemini available regions](https://ai.google.dev/gemini-api/docs/available-regions), [Gemini Additional Terms](https://aistudio.google.com/docs/terms), [Groq Qwen 3.8 model](https://console.groq.com/docs/model/qwen/qwen3.8-27b), [Groq rate limits](https://console.groq.com/docs/rate-limits).

Google states that quotas vary by project and model; the active RPM, input TPM and RPD are visible to the account in AI
Studio but not exposed by the currently available application lookup. No exact account quota is asserted here. The
owner has disabled ReelStudio-local daily request and estimated-token ceilings; this does not change Google's Free
Tier limits. The local ledger still records each request reservation, provider-reported usage, failures and cooldowns.
Successful requests are accounted with provider-reported token counts when available; estimates and output reservations
remain for failed/unknown requests. Only requests definitively denied before inference by the local sandbox are
reconciled out. HTTP failures and timeouts remain conservatively counted. Requests are paced at 1.5-second intervals,
retried at most once within a request, and use a persisted provider backoff after rate limits or repeated 503s. A
configured 90-second timeout is used.

The project owner confirmed the Google project is unbilled and remains on its Free tier. The selected model is listed
with free Standard inference. No paid endpoint, paid model, grounding tool, billing mutation or second provider is used.
The key's presence and API success alone are not treated as proof of no cost. Reported additional expenditure for this
work is $0; there is no billing receipt or project-quota data in the local report.

Google's unpaid-service terms say prompts and outputs may be used to improve Google products, and advise against sending
sensitive, confidential or personal information. The initial Phase 9 evaluation contained synthetic prompts and a
synthetic Pillow-generated image only. For the later prompt-refinement comparison, the owner specifically authorized a
dimension-only aggregate summary of Knowledge Base diversity. That summary omitted exact trait values, reference text,
IDs, evidence and media. No other private-derived context was transmitted. The general provider gate remains fail-closed
unless a caller passes separate informed authorization.

Google's current terms also state that its developer services are for professional or business development, not consumer
use. The owner should ensure any future use is within those terms.

## Architecture and API

The public entry point is `reelstudio.intelligence.IntelligenceClient`:

```python
from reelstudio.intelligence.contracts import Capability, IntelligenceRequest
from reelstudio.intelligence.config import load_intelligence_client

client = load_intelligence_client(project_root)
request = IntelligenceRequest(
    task="creative_line",
    prompt="Write one original, understated line about finding hope after rain.",
    capabilities=frozenset({Capability.TEXT, Capability.STRUCTURED}),
    language="English",
    template_id="creative_eval",
    response_schema={
        "type": "object",
        "required": ["line"],
        "properties": {"line": {"type": "string", "minLength": 1}},
    },
)
response = client.generate(request)
print(response.data)
```

`contracts.py` provides task capabilities and immutable request/response/model objects. `providers.py` contains a generic
Gemini adapter and deterministic local mock. Gemini uses Phase 2B's existing standard-library HTTP transport, error
classification and `.env.local` key loader; it does not introduce another SDK or secret-loading path. `registry.py`
records model identifiers, capability declarations, free-tier eligibility and verification dates. `service.py` routes
to the first configured, enabled free model whose capabilities cover a request, records the reason, validates returned
JSON and centralizes retry/budget behavior. There is no active fallback. Model names and limits live in
`config/intelligence.yaml` and the dated registry; changes must be rechecked against official current documentation.

Versioned templates in `prompts.py` set original-writing, language and untrusted-input instructions. The current local
JSON schema validator supports JSON object/array/scalar types, required object fields, nested properties/items, enum and
string-length constraints. A malformed response gets at most one same-request retry; it is rejected if still invalid.
This is deliberately a small supported schema subset, not a general JSON Schema implementation.

`knowledge.py` queries the Phase 3 Knowledge Base for relevant filters and builds compact generalized trait guidance from
the matched result's nested profile. It strips support reference IDs, evidence prose and source text, retaining only
dimension/attribute/pattern values and aggregate unique-reference support count. A local check against the existing
16-profile/535-term snapshot retrieved three matched profiles and built sanitized context; it did not transmit that
context. The context remains local by default. A caller must make
an explicit `allow_private_context=True` request after obtaining separate transmission authorization before the client
will attach it. The current live evaluator never takes that path.

## Configuration and CLI

`config/intelligence.yaml` contains the free-only gate, provider/model allowlist selection, daily reservations/token
caps, request interval, retry limit and timeout. API keys remain in `.env.local` or the environment. Commands:

```powershell
reel intelligence providers
reel intelligence models
reel intelligence check
reel intelligence mock
reel intelligence usage
reel intelligence evaluate                 # offline mock, no provider call
reel intelligence evaluate --live --limit 1 # first synthetic live probe
reel intelligence evaluate --live           # resume and run remaining cases
```

`check` only reports local configuration and whether a credential is present; it does not claim connectivity or
inference. `evaluate --live` is explicit and never sends private Knowledge Base context.

## Usage and recovery

The ignored local database `data/intelligence.sqlite3` stores provider/model/task labels, reservation status, attempt
count, local approximate input tokens, reserved output tokens, provider-reported token counts, latency, safe HTTP status,
and a safe error code. It never stores prompts, images, responses or credentials. Request pacing and provider cooldowns
persist there. Usage from the mock provider is counted separately from Gemini and Groq. Estimated input-token figures
and output reservations are local bounds, not official provider usage.

The loopback UI's generation screen reads this same local ledger through `/api/state` and `/api/budget`.
It shows tracked usage, actual provider-reported tokens, unconfirmed failed-call estimates, cooldown and the next
ledger rollover converted to Indian Standard Time. The underlying provider quota day still changes at midnight
Pacific. Raw exception text and credential values are not displayed. Google account quota is not queried, so the
panel is not a live RPM/TPM/RPD meter.

The budget card separates Gemini-reported tokens from estimates held for failed calls. A failed HTTP 503
reservation remains counted because the app cannot establish from that response alone whether inference began;
the held estimate is not confirmed provider consumption. One Generate action can issue multiple provider requests.
HTTP 503 is temporary service unavailability, not a daily quota verdict. The web worker waits through the recorded
backoff and automatically resumes saved work up to three times, reusing completed language tasks. A persistent outage
or provider rate/quota response can still pause a run; no local configuration can guarantee continuous Gemini
availability or reveal account-specific Google limits.

The private synthetic evaluation report is written under
`references/reports/ai-intelligence/phase9-evaluation/`. Each successful case is atomically written immediately, so
`--resume` skips already successful case IDs. Failures are recorded without provider response bodies. HTTP 429 triggers
bounded retry and persisted cooldown; HTTP 5xx and transport timeouts are retryable; authentication/configuration errors
are not retried. A retry-after above 30 seconds stops immediately and leaves a cooldown for a later run.

## Evaluation and current results

Ten offline synthetic cases cover English, Hindi, Hinglish, emotion, humor, image description, background search-query
formulation, structured instructions, cultural context and creative variety. The visual case uses a locally generated
geometric image with no external assets. The evaluation report records actual JSON responses, selected model, routing
reason, latency and provider-reported token counts when present. It is a practical capability sample, not a human-scored
quality benchmark, language-grammar certification or daily-production load test.

Offline results: **10/10 deterministic mock cases passed**; these confirm routing, schema validation, report persistence
and resume behavior only, not model quality.

Live results: **10/10 synthetic cases succeeded** through Gemini `gemini-3.5-flash-lite` and passed local schema
validation. Coverage includes English, Devanagari Hindi, Roman-script Hinglish and a synthetic-image description. The
complete CLI evaluation took 21.078 seconds; Gemini reported 1,717 input and 633 output tokens across successful
requests. The English sample was: “After the storm of the day, I chose the quiet shelter of my own peace.” The local
report includes all actual multilingual responses, per-case latency and routing diagnostics. A separate sandbox attempt
was rejected with `network_permission_denied`; a normal PowerShell probe received HTTP 503 after bounded retries.
Those errors are preserved in the private usage ledger and were not counted as successful cases. No response bodies or
credentials were logged for failed attempts. The private report is at
`references/reports/ai-intelligence/phase9-evaluation/evaluation.md`.

## Limitations

- Live inference succeeded for the 10-case sample, but this small evaluation does not establish sustained provider
  availability, calibrated output quality, idiomatic multilingual quality or production-scale daily throughput.
- Account-specific quota values are unavailable. The app's local safeguards do not guarantee the project has remaining
  provider quota.
- Groq is not a fallback until its account plan and inference access are explicitly verified.
- Gemini free-tier data-handling terms make private reference-derived context unsuitable for default external use.
- There is no general-purpose multimodal file abstraction yet; current vision requests accept a single in-memory image.
- Quality evaluation is synthetic and not rated by a human. This phase does not create finished Reel scripts, discover
  backgrounds, research trends, select music, autonomously direct creativity, rank candidates or publish Reels.
- No dependency was added. No local model was downloaded. Reported additional expenditure is $0.


## Prompt-refinement comparison (2026-12-21; owner-approved)

The private report at `references/reports/ai-intelligence/phase9-prompt-refinement/comparison.md` contains all ten exact original prompts and historical responses, original settings/schema/system templates, the synthetic image, the improved prompts, the controlled results and individual qualitative notes. The 12-task sample covers English, Hindi, Hinglish, romance, heartbreak, friendship, nostalgia, motivation, humor, creative reasoning, practical background search and visual understanding. Five representative creative tasks received two alternatives (17 completions per batch).

Gemini `gemini-3.5-flash-lite` baseline and improved batches both passed local structured-output validation. Baseline took 4.828 s and reported 1,857 input/1,550 output tokens; improved took 5.438 s and reported 2,152/1,495 tokens. The original exact user prompts were reused for matching prior tasks; new categories use explicit simple baseline prompts. Both batches received the same owner-authorized dimension-only Knowledge Base aggregate. Historical original responses had no KB context. The batch envelope extends the historical per-case schema with case ID and alternative number; each nested completion uses the original response/language/rationale fields. Original user prompts are reproduced from the runtime evaluation source; the batch baseline reuses them where available, while new task categories use simple matched baseline prompts. The controlled visual baseline shares the creative system template at batch level; the historical visual request used a different system template, which is a stated comparison limitation.

Gemini `gemini-3.8-flash` was available as a dated, free-tier eligible opt-in candidate but its single comparison batch timed out after two attempts (181.469 s); no response or token counts were returned. The configured default remains Gemini 3.5 Flash Lite. The task-by-task one-to-five ratings cover all 34 paired completions and 10 original historical responses. They are unblinded assistant qualitative review, not owner review, a language certification or statistical evidence. The 12-task sample had mixed quality and does not claim a universal prompt improvement. Final regression passed 167 tests in 69.97 s; `ruff check .`, `ruff format --check .` (101 files), and `git diff --check` passed. The private comparison artifacts and usage database are ignored by Git; `.env.local` remains ignored. No paid service, new dependency or local model was used; reported additional expenditure remains $0.
