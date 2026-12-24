# Phase 13: Instagram-First Creative Signal Collection

## Status and boundary

Phase 13 was conditionally approved for development completion on 2026-12-23. The owner accepted the documented research-quality limitations; this is not a production authorization. The
Meta Business Discovery path now works in the actual ReelStudio research engine and has collected
live caption/metric metadata. Phase 14 trend memory, longitudinal scoring, outlier detection, music,
scheduling and posting are out of scope. This pilot does not establish platform-wide trend coverage,
production authorization or unattended reliability.

## Why the source strategy changed

The original Google Trends RSS and YouTube Blog sample returned only two plausible editorial items
and no niche Google Trends match. Search interest and publisher announcements do not show what
Instagram creators publish or how their posts perform. The project owner therefore authorized a
read-only Instagram-first approach using Meta's Business Discovery endpoint for a private, curated
watchlist of relevant professional creators.

## Meta adapter and observed results

`src/reelstudio/research/meta.py` uses the documented `GET /<app-user-ig-id>?fields=business_discovery.username(...)`
endpoint, configured Graph API version and existing local token. It reads only a nested recent-media
page and fields required for source attribution, captions, timestamps, Reel classification and
available public counts. It does not request media URLs, fetch media objects, download media, inspect
frames/audio or call Gemini/another AI provider. Meta documents that this endpoint returns basic
metadata and metrics about other Business/Creator accounts, supports cursor pagination, and does not
grant direct media-object access. Its documentation warns `view_count` can include both paid and
organic views.

The initial live refresh (superseded by the final update below) used run `d80a850f-f847-477f-84ec-a17da29b31d2`: 5 candidates,
4 accessible accounts, 65 media objects received over the 12-request local ceiling, 44 new unique
records saved and 21 duplicate records skipped. A stricter local caption filter marked 34 of the new
records possible/relevant and 10 unrelated; one candidate failed with Meta's invalid-user-id error.
The run is partial because the bounded request budget was reached and one candidate failed. Across
all currently unexpired Meta evidence there are 74 unique records: 47 possible, 25 unrelated and two
short/tag-only `query_match_only` records. Six accounts have qualified as accessible professional
accounts across runs; one candidate was rejected and two remain unverified. The latest pilot exceeds
the requested approximate 15?25 relevant-record range by nine; collection stopped at the configured
request cap. No further live calls are warranted for this review.

Caption-only language heuristics currently label 45 Hindi (Devanagari), one Hinglish (Roman Hindi
markers), and 18 English-like Latin records; 10 records have no language label. English-like is not
verified English, and one Hinglish marker is only a heuristic. Consequently Hindi is demonstrated,
but robust English/Hinglish coverage is not. The category counts are overlapping labels: shayari 38,
love 15, humor 4, heartbreak 3, friendship 1 and motivation 1. These are metadata vocabulary
matches, not findings about visual design, audience sentiment or causal engagement. Original Reel
permalinks, publication/observation times, available metrics and uncertainties are in the ignored
private HTML report at `references/reports/internet-research/phase13-review/index.html`.

The local reference database was inspected without exporting reference text, IDs or media. It has no
external source URLs in its provenance fields, so it did not provide creator handles for the
watchlist. Candidate handles instead retain the public article/listing URL and a short source note in
the ignored local `data/creator_watchlist.json`. Account availability was verified by Business
Discovery responses, not assumed from the listings. The evidence list is user-configurable through
`reel research watchlist`.

The requested media field list is configurable through `meta_media_fields` in
`config/research.yaml`. Fields are allowlisted, `id` is mandatory, and unrecognized fields such as
`media_url` are rejected. The default list includes only fields used for provenance, classification
and available public metrics in this phase.

## Evidence, privacy and retention

Every caption is treated as untrusted provider text. A local deterministic classifier removes
hashtags, mentions and URLs when measuring substantive caption text; short tag-only matches are
excluded from the relevant count. Caption categories and languages are heuristic. The report
separates provider-reported likes/comments/views from caption observations and explicitly says no
visual observation was made. Missing metrics remain absent rather than becoming zero.

The local SQLite database and watchlist are Git-ignored. Captions, Meta identifiers, usernames,
permalinks, metrics, tokens and labels are Meta Platform Data. The 30-day local expiry purge runs at
the next research/report command; manual `reel research delete-local-data` clears the research DB,
watchlist and default HTML report. If the computer is off, timed cleanup waits until the next command;
custom report exports must be manually removed. The database is not encrypted at the application
layer, so local disk protection and the app's exact Data Protection Assessment obligations remain
important before expanding operation. Meta's current DPA FAQ defines Platform Data to include
aggregated/derived data and access tokens; eligibility for specific assessment obligations depends on
app permissions/access and cannot be determined from this local pilot. No claim of complete legal
compliance is made.

The owner confirmed the app is in Development mode and the permissions include `instagram_basic`,
`instagram_manage_insights`, `pages_read_engagement`, `pages_show_list` and `public_profile`. The
successful live reads confirm the configured token could call the endpoint at the time of each read;
they do not prove all permissions, token type, expiration date, data-access expiration or production
access. Same-app `META_APP_ID` and `META_APP_SECRET` are not configured, so the token debugger could
not be called. Meta's debugger requires the token being checked and a valid token from the same app.
The local provider handles authentication/permission errors and stops; it does not log token values.

No refresh operation was attempted. The token was created through Graph API Explorer, and its actual
type/lifetime is unknown. The official token debugging tool can show token type, validity, scopes and
expiry. A long-lived exchange uses an unexpired token and same-app credentials; invalid/revoked tokens
require the owner to authorize again. No endless-refresh assumption is made. For unattended operation,
the owner's remaining manual check is to inspect token details in Graph API Explorer and confirm the
app's access mode/requirements in the Meta dashboard; never send the token or app secret in chat.
Own-account Insights were not queried because no published Reel performance is available/required for
this pilot. No performance data is claimed.

## Request safety and failures

Meta requests are sequential, paced, limited to 12 requests per run and at most 10 candidate accounts.
Each page is persisted immediately; pagination cursors are used only during the current run. Existing
media IDs are skipped while pagination proceeds to newer unseen records. One retry is allowed for
HTTP 500?504 with a short capped wait. HTTP 429 is recorded and creates a provider cooldown without an
immediate retry loop. Authentication, permission and permanent account failures do not retry. A partial
run retains successful pages and records error classes. Current account qualification is time-limited
to 30 days. No scheduling or unattended polling is enabled.

## Supplementary providers

Google Trends RSS remains a broad search-interest signal; the official YouTube Blog remains editorial
evidence. The YouTube Data API stays hard-disabled for this creative inference/cross-source workflow,
with its prior privacy safeguards intact. Tavily's current official quickstart lists 1,000 free API
credits per month and no credit card, but no key is configured and no request was made. Tavily is not
integrated as an active provider in this phase. If added later, it must receive only sanitized local
query intents, never Meta captions, metrics or derived labels; current provider data-processing terms
must be reviewed first. No Tavily-dependent setup is required for the successful Meta pilot.

## Commands and local data

```powershell
reel research sources
reel research watchlist list
reel research watchlist seed
reel research meta-run --max-creators 5 --per-creator 10 --refresh-verified
reel research runs
reel research report <run-id>
reel research delete-local-data
```

The default report is private and Git-ignored. `delete-local-data` removes it plus the database and
local watchlist. Remove any separately chosen custom report export manually.

## Validation and remaining gates

The Phase 13 regression suite includes provider configuration/secret-sanitization, read-only query
construction, caption classification, metrics and timestamps, expiry/deletion, watchlist provenance,
relevance filters, and cursor pagination that skips existing IDs. The latest full regression, Ruff,
format, `git diff --check`, privacy and report opening results are recorded in `docs/PROGRESS.md`.

Remaining limitations for owner review:

- Evidence is from a small selected watchlist, not all Instagram; app remains in Development mode.
- The latest batch met the relevance count but exceeded the approximate 15?25 target (34 matches).
- Hindi is represented; English is not verified and Hinglish has one marker-only label.
- No media visuals, on-screen text, save/share counts or audience response were observed.
- Token type and expiry were not verified; recurring credential maintenance is unresolved.
- Meta's exact app-level production access and DPA requirements need dashboard/owner confirmation.
- Local SQLite is not application-encrypted; local disk controls and custom report deletion remain the owner's responsibility.
- 30-day purge runs on a later command, not a background timer; long-term unattended operation is unproven.
- Tavily is not configured/integrated, and RSS is only supplementary editorial/search-interest evidence.
- Six accessible accounts were confirmed across small pilots; this is not evidence of long-term provider stability.

This interim gallery snapshot predates the later token and niche-watchlist runs below. It is superseded by the conditional development completion record at the end of this document;
At this Phase 13 documentation checkpoint, Phase 14 had not yet been authorized. The current Phase 14 implementation and bounded Tavily pilot are documented in [Trend Analysis and Memory](TREND_ANALYSIS_AND_MEMORY.md).

## Official documentation checked

- [Meta Business Discovery overview](https://developers.facebook.com/documentation/instagram-platform/instagram-api-with-facebook-login/business-discovery)
- [Business Discovery endpoint, permissions and cursor pagination](https://developers.facebook.com/documentation/instagram-platform/instagram-graph-api/reference/ig-user/business_discovery)
- [Meta access-token debugging](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging)
- [Meta long-lived token guidance](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived)
- [Meta Data Protection Assessment](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/content)
- [Meta DPA FAQ: Platform Data includes derived data and tokens](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/faq)
- [Tavily Python quickstart and free allowance](https://docs.tavily.com/sdk/python/quick-start)
- [Tavily pricing](https://www.tavily.com/pricing)
- [Google Trends RSS export](https://support.google.com/trends/answer/3076011?hl=en-uk)
- [YouTube API Developer Policies](https://developers.google.com/youtube/terms/developer-policies)
- [YouTube policy compliance guide](https://developers.google.com/youtube/terms/developer-policies-guide)
- [Meta Content Library](https://developers.facebook.com/documentation/meta-content-library)


## Initial focused refinement snapshot (2026-12-23; superseded by later token/request validation)

This update supersedes earlier pilot-summary counts where the stricter caption classifier changed labels. At that point in the investigation, the previous collection `d80a850f-f847-477f-84ec-a17da29b31d2` was the only successful Meta pilot. The final validation run `0f3e2b31-9077-4e77-bead-1c405875d626` reached Meta from the native execution path and returned `token_expired_or_invalid` after one request. It received/saved zero records and stopped without retry. A preceding Codex-sandbox attempt failed before provider response as `network_unavailable`. No token, app secret or error payload was printed.

The watchlist now includes two additional provenance-backed candidates: `dharnaaaaa`, described by SocialKetchup as relatable everyday-life comedy, and `shivannitiwari_`, described in a public agency case study as Roman-Hinglish work-life/career Reels. These descriptions are discovery leads, not verified account findings. Their Business Discovery status remains candidate-unverified because the token was rejected. The local 120-reference provenance fields contained no external source URLs or creator handles, so reference data could not support account discovery. Other public editorial sources were kept as candidate provenance rather than treated as API evidence. Unreachable and zero-item candidates were disabled for the next deliberate check; previous records were retained.

The refreshed 74-record Meta store contains 45 possible, 27 unrelated and two tag-only items. Current publication-age totals are 9/17/31 Meta records and 3/7/16 possible/relevant records published within 7/14/30 days. The 16 recent possible/relevant records remain concentrated in two accessible creators. Language labels across the 45 substantive possible/relevant captions are ten Devanagari-script Hindi heuristics, one Roman-Hindi-marker Hinglish heuristic, seven English-like Latin-script but unverified, and 27 mixed-script/unverified. This indicates mixed-script variety, not verified English/Hinglish diversity. Overlapping caption categories remain dominated by 35 shayari, then 15 love, four humor, three heartbreak and one friendship. These labels do not characterize visuals or actual audience response. No successful new-media batch was collected after the watchlist/refinement changes, so the requested improvement to recent creator diversity is not yet demonstrated.

The local classifier now works on substantive caption body independently of hashtags; generic `student`/`relatable` vocabulary cannot establish relevance. Explicit promotional, tutorial and exam-notice phrases are rejected. Search-interest records are reclassified with a separate narrow vocabulary, removing stale broad matches such as the unrelated exam-city headline. Direct Instagram explanations no longer use RSS wording. Repeated or previously seen media IDs now contribute to the run's duplicate-skip count. The report separates <=30-day relevant captions, historical inspiration, unknown publication dates and rejected/tag-only records; only actual publication time determines age. RSS remains separately labeled as search-interest or editorial content.

SQLite uses `secure_delete=ON`. When an expiry purge deletes rows, the code checkpoints/truncates the WAL and vacuums the DB; full local deletion also compacts. These safeguards reduce residual logical pages but are not encryption or guaranteed physical erasure. Expiry still runs only when a research/report command executes, so cleanup can wait while the computer is off. Application-level encryption and device-protection state are unverified. Meta's DPA content says data should be deleted as soon as reasonably possible (generally not over 120 days) and defines Platform Data broadly to include derived values; that guidance is not a blanket safe harbor or an app-specific legal determination. The project's 30-day expiry is a local safeguard. No background scheduler is enabled.

Meta's App Review documentation says permissions/features without approval are limited to app-role users; broader use may require Advanced Access/App Review. The owner reported Development mode, but app dashboard access levels and exact DPA/Data Use Checkup obligations were not independently verified. The API adapter only performs user-invoked, bounded reads. No unattended collection is enabled; this review did not establish blanket approval for future automated or production operation. [Meta App Review](https://developers.facebook.com/docs/resp-plat-initiatives/app-review/introduction/), [data-handling FAQ](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-handling-questions/faqs/), [DPA deletion/security questions](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/content).

### Token lifecycle and latest validation (2026-12-23)

The owner reports that Meta's Access Token Debugger displays `Valid: True`, token type `User`, existing required permissions, and ReelStudio Facebook Page authorization. The owner-provided Unix token expiry `1803220971` converts to **2027-02-21 14:42:51 UTC**; data-access expiry `1805819532` converts to **2027-03-23 16:32:12 UTC**. These are recorded as debugger-provided dates, not independently verified by ReelStudio.

After the owner configured that token, one bounded native validation run (`dea49584-5378-485d-9741-f4eb68454b62`) attempted the first account with one API request, received zero items, saved zero records, and stopped. Meta returned Graph code 190, locally classified `token_expired_or_invalid`. At that earlier point the request did not prove token usability and the adapter did not retain the detailed Graph subcode/message. Later chronology and successful requests with the updated local token resolved the request-path issue as recorded below. No token or secret was printed.

First check the app and user identity in the official [Graph API Explorer](https://developers.facebook.com/tools/explorer/): select the existing ReelStudio app and the Facebook User associated with the configured Instagram/Page ID. Do not create a second app or add unrelated scopes. Recheck that the debugger token being tested is the exact current `.env.local` value and shows the stated same app/user, permissions and future expiry. If the pairing differs, generate/re-authorize through that existing app/account, inspect the new token in Meta's [Access Token Debugger](https://developers.facebook.com/tools/debug/accesstoken/), and replace only `META_ACCESS_TOKEN` in `C:\ReelStudio\.env.local`. If the pairing matches, inspect the debugger/Explorer error subcode and follow Meta's [token debugging guide](https://developers.facebook.com/docs/facebook-login/guides/access-tokens/debugging). Never send the token, app secret, or a screenshot containing them in chat. Once the mismatch is resolved in the local file, the already-authorized workflow can perform one more bounded native validation (maximum five accounts, 12 requests, sequential) and regenerate the report. There is no automatic refresh; invalidation can happen before the displayed expiry. See Meta's [long-lived token guidance](https://developers.facebook.com/documentation/facebook-login/guides/access-tokens/get-long-lived).

Validation: 32 focused research tests passed and the complete native Windows suite later passed 275 tests in 106.66 seconds with existing FFmpeg/FFprobe. Ruff lint passed, formatting check reported 141 files already formatted, `git diff --check` passed with line-ending notices, and ignore/tracked-file checks confirmed credentials, private media, databases, local watchlist and reports remain untracked. No AI call, media download, paid service or additional expenditure occurred ($0). Phase 14 was unauthorized at this historical checkpoint; its current status is documented in [Trend Analysis and Memory](TREND_ANALYSIS_AND_MEMORY.md).


## Follow-up request-path diagnosis and niche validation (2026-12-23)

The owner reported a valid Meta User token and confirmed its exact value was saved in `.env.local`. Inspection did not expose the value: there was one token line, no process-environment override, and no whitespace, quote or control-character issue. The configured Instagram/Page ID matched the Explorer account ID and API version matched `v27.0`.

A native Python HTTPS request using the exact successful Blue Bottle fields succeeded and returned the owner-reported username and counts. The current ReelStudio provider then succeeded with its full configured media fields against Blue Bottle. The earlier Graph error 190 occurred at 16:36:05 UTC; the `.env.local` file write timestamp is 16:44:16 UTC, about eight minutes afterward. This supports the previous token being present during the failed request and the owner-updated token being loaded later. The updated token passed the exact minimal request and the existing provider. The old subcode/message was discarded, so the stale-token diagnosis is supported by chronology but the exact Graph subcode is unrecoverable. No persistent credential-loader, account/version configuration, or provider-wide authentication defect was found. The provider now retains bounded Graph error code/subcode/type/message only after redacting token values, authorization values and URLs; a regression test verifies redaction.

One bounded niche run, `579c16ab-5c59-46aa-8150-d628d37eaf3d`, used 12 requests, reached four accounts, received 52 items, saved 24 new unique records and skipped 28 duplicates. The three accounts with newly saved records were `dharnaaaaa`, `shivannitiwari_` and `alankar.mishra.1276` (eight each); all 24 captions were classified unrelated and zero new relevant captions were found. One other account was accessible but returned no new items, and the fifth was not reached before the request cap. This is metadata-only relevance; account listings were not used as evidence. The store now holds 98 unique Meta records (45 possible, 51 unrelated, two tag-only). Recent possible/relevant totals remain 3/7/16 at <=7/14/30 days and remain concentrated in two creators. The discovery adapter is working, but this run did not demonstrate a creative relevance/diversity improvement. Do not weaken the filter. This was the pre-approval status. The owner later conditionally approved development completion with this research-quality limitation retained; Phase 14 remains unauthorized.

The owner-reported token expiry is 2027-02-21 14:42:51 UTC and data-access expiry is 2027-03-23 16:32:12 UTC. No automatic token renewal exists. Reauthorize manually through the existing Meta app/user before expiry or earlier invalidation, inspect in the Access Token Debugger, then update only the local ignored token entry.

Final regression after this diagnostic change: 275 passed in 106.66 seconds; Ruff lint/format and Git/privacy checks are recorded in the handover.

## Conditional development completion (2026-12-23)

The owner approved Phase 13 for conditional development completion after successful live request-path validation. The phase is not declared production-ready and the final batch did not meet a meaningful-relevance/diversity target.

The exact current token loaded from the single local `.env.local` entry passed both a minimal native Python HTTPS request and the existing Meta provider request. A prior Graph code-190 response was logged before the `.env.local` update; the update occurred approximately eight minutes after the failed request. This supports stale local token state as the cause. The old provider discarded its subcode/message, so the exact subcode is not recoverable. The current provider records bounded sanitized Graph diagnostics with token/auth values and URLs redacted. Token and data-access expiry dates above are owner-reported; renewal remains manual.

The latest bounded watchlist run received 52 items across four reached accounts under 12 requests, saved 24 new unique records and skipped 28 duplicates. Zero of the new captions passed the local substantive relevance classifier. Current retained Meta records total 98 (45 possible, 51 unrelated, two tag-only); 16 relevant/possible items in the last 30 days remain concentrated in two creators. These results demonstrate a functioning integration, not adequate creator diversity, multilingual coverage, trend discovery or research quality. Caption classifications are heuristics and no visual content was fetched.

The complete native Windows suite passed **275 tests in 106.66 seconds**; Ruff lint passed, 141 files passed formatting check, and `git diff --check` passed. Credential, database, watchlist and private-report ignore checks passed. No additional media or AI inference was used; reported additional expenditure is **$0**.

### Gates and next-phase priority

At the Phase 13 checkpoint, Phase 14 had not yet been authorized. It is now authorized and in progress; the current bounded Tavily pilot, relevance shortfall and remaining gates are recorded in [Trend Analysis and Memory](TREND_ANALYSIS_AND_MEMORY.md). Meta Platform Data and private reference information remain excluded from Tavily requests.

The development approval does not grant production access or unattended-collection authority. Meta app mode and access tiers must be reviewed; App Review/Advanced Access may be needed for non-role users. Determine applicable DPA/Data Use Checkup requirements with appropriate review. Keep user-invoked bounded reads, least privilege, 30-day local expiry and manual token renewal. SQLite is not application-encrypted; cleanup occurs on command execution and cannot guarantee physical erasure. Custom exported reports require manual deletion. No public policy draft was published.

## Phase 14 quality refinement update (2026-12-24)

The Phase 14 query planner now separates eight purposes and three language variants, limits direct-profile discovery to Instagram results, requests publication metadata and an editorial time range, and stores query-family feedback with a classifier version. The initial classifier was overpermissive: it marked 23 of the first 30 rows as possible based on broad terms. Current strict classification treats search result titles/snippets as leads only; generic Instagram posts, quote collections, SEO/marketing, creator tools and unrelated platform news do not qualify as source-reviewed observations. Feedback downranks repeated weak query families and creators while preserving them for later samples.

The final live pilot used eight basic credits on 2026-12-24. Run one received 30 rows and retained 28 unique URLs; a second processed eight intents, reused six cached queries, made two calls, received 40 rows and saved ten new URLs. Total retained unique Tavily URLs: 57. One direct public profile was found and confirmed API-accessible with one bounded read-only Meta request, but its creative suitability remains unverified. No Meta Platform Data or private reference material was sent to Tavily. Publication dates remain unknown, no publisher pages were independently reviewed, no source-reviewed relevant observation exists, and no trend is claimed.

The private review now contains 15 original creative directions spanning nine categories and English/Hindi/Hinglish (4/6/5). The 16-profile local Knowledge Base contributes optional aggregate visual style cues to all briefs, but none has exact topic/language support; its patterns remain weighted toward English quote/poetry and serif presentation. Search language labels are heuristics. The external source-open attempt was unavailable in this execution context; the report contains clickable source URLs for owner review. This does not satisfy the requested 15-25 source-reviewed evidence target or creator diversity/relevance gate. Phase 14 remains pending; do not begin Phase 15.

Final technical validation after this update: 311 native Windows tests passed in 71.06 seconds with existing FFmpeg/FFprobe; Ruff lint passed; formatting check passed for 118 files; `git diff --check` passed with standard line-ending notices. Git privacy checks found no tracked ignored files. Additional expenditure: $0.


### Phase 14 reference-grounded creator audit (2026-12-24)

- Audited the 71 local reference videos and 49 unique reference images using the saved download manifest, source URLs, local Phase 2 analyses, FFprobe metadata, 355 stored video frames (five per video), English Windows OCR and visual contact sheets. OCR found text in 54 sampled video frames and no reliable `@handle`; sparse samples and English-only OCR cannot rule out small, non-English or unsampled watermarks. No ambiguous marks were turned into usernames.
- One image carries a clearly visible `@archiewrites_` credit. It is recorded as a high-confidence reading of the visible attribution, not proof of an Instagram account, original creator, or ownership; it may credit an artist or reposter. A one-request read-only Meta check returned Graph error 110/subcode 2207013 (`Invalid user id`). API accessibility, current activity and creative suitability remain unconfirmed. No reference-grounded creator currently qualifies; one supporting image is insufficient to establish consistent Reel-format suitability.
- A private asset-by-asset gallery is generated at `references/reports/internet-research/phase14-review/reference-creator-discovery.html` and linked from the Phase 14 report. It exposes local previews and source links but omits raw OCR and quote text. The web-search-led comparison yielded no source-reviewed qualified creator; reference-led inspection found one attributable visible mark but still zero qualified creators. This improves provenance specificity, not research quality.
- Knowledge retrieval now normalizes supported language/category variants and computes topic, language and joint support from intersected unique reference IDs, without inventing co-occurrence. Live local examples: Hindi/poetry has 10 topic references, seven language references and four shared references; English/humor and Hinglish/heartbreak have no supported topic term and zero joint matches. Empty evidence remains empty.
- Phase 14 quality acceptance remains unmet. No Phase 15 work, commit or push is authorized by this update. No additional provider credits, AI inference, media downloads or expenditure were used for this audit; one bounded Meta request was made.


### Original saved Reel URL resolution (2026-12-24)

The local manifest contains 71 unique successful video URLs. All are normalized Instagram Reel links with shortcodes and map to local reference IDs. The Phase 14 link-resolution pass selected three references for each exact local language label: English (`DPG9uS9DFqt`, `C3QQHK5ILiw`, `C84oXWVtZ3H`), Hindi (`DEKXA4YhLTk`, `DMBG57JTHxc`, `DZ5BsaNS20G`) and Hinglish (`DfjTNGIhNC2`, `DfzTfD8IhwE`, `DGs6u2JiedY`). The available public page reader could not retrieve any of these nine URLs. This execution-context result does not show that Instagram itself blocks the links or that the posts are unavailable. No further bulk access attempt or unofficial scraping was made.

The private owner-assistance gallery at `references/reports/internet-research/phase14-review/reference-link-mapping.html` shows the local video and representative frame beside each original link, reference ID, saved language/category, current unknown status and a publisher-username field. Its client-side JSON export contains only entered mappings. `reel research watchlist import-reference-mappings <file>` imports the export, validates the JSON schema, username, shortcode and canonical Instagram URL, groups references by publisher, and preserves unknown original-creator status. API access and current activity remain distinct. The implementation is ready for a one-time owner review; it does not claim those identities have been recovered.

Before this direct-link work, broad web search yielded zero source-reviewed suitable creators, and local OCR yielded one visible image credit only. The direct links provided no additional identities because the page reader could not access them. No measured creator or research-quality improvement is claimed. A bounded Meta verification of the one image credit returned code 110/subcode 2207013 (`Invalid user id`); do not treat that username as a verified account.

The consolidated Phase 14 report links both private galleries and retains current research/Knowledge Base evidence. Phase 14 remains in progress until the owner either provides a small set of link mappings and the resulting bounded verification is assessed, or explicitly accepts conditional development completion with that validation gap documented. This did not use Tavily credits, AI inference, media downloads or paid services. Phase 15 is not authorized.


Final validation for this Phase 14 link-resolution update: **316 native Windows tests passed in 68.06 seconds** with the existing FFmpeg/FFprobe installation. Ruff lint passed; Ruff formatting passed for 146 files; `git diff --check` passed with standard CRLF conversion notices. Ignore checks confirmed `.env.local`, both SQLite databases, the consolidated report and both galleries remain excluded from Git. No media, AI inference, Tavily credit, billing or additional expenditure was used; direct-link access was attempted through the public reader only. The report and nine-link mapping gallery were regenerated and opened locally. Owner mapping and the final conditional-completion decision remain pending.
### Phase 14 owner-curated watchlist result

The owner supplied nine language-labelled candidates. One bounded pass used nine Meta requests: eight accounts were API-accessible and one returned sanitized Graph error 110/subcode 2207013. Each accessible account returned one metadata item; all eight were locally classified unrelated, with zero possible/relevant matches. Six timestamps were within 30 days. Caption language and category coverage were not established. Owner tags remain preference metadata, not evidence. See `docs/PHASE14_FINAL_REVIEW.md` for the exact limitations and status.
