# Phase 14 — Trend Analysis, Memory and Research Quality

## Status

Authorized and in progress (2026-12-23). Do not begin Phase 15. The Phase 13 baseline was 98 unique Meta records, 45 possible, 51 unrelated and two tag-only; 16 potentially relevant records in 30 days remained concentrated in two creators. The last batch found zero new relevant captions. The implementation and a bounded live pilot are complete enough for owner review, but the research-quality acceptance gate remains unmet.

## Current implementation

- `reel research tavily-run --max-queries N`: user-invoked basic Tavily Search only, at most ten queries/run and ten locally reserved credits per UTC day. Eight purpose-separated intents cover English, Hindi and Hinglish. Results are public editorial leads, not Instagram engagement evidence.
- `reel research trends analyze`: analyzes eligible, unexpired non-Meta evidence with publication-date freshness and source-domain deduplication. `emerging_candidate` means repeated public-web discussion in this small sample, never an Instagram-wide trend claim. Google Trends search-interest evidence remains distinct.
- `reel research trends memory`: shows persisted state and local Tavily credit usage. Evidence links cascade on source deletion or expiry; no independent copy of Meta data is made.
- `reel research trends recommend`: creates evidence-linked web-inspired briefs and uses local generalized Creative Knowledge Base profiles for clearly labeled evergreen fallback. No private KB data is transmitted.
- `reel research trends report`: writes and opens `references/reports/internet-research/phase14-review/index.html` (Git-ignored).
- `reel research watchlist list` and `reel research meta-run` remain the existing qualification workflow. Direct Instagram profile URLs returned by Tavily may become unverified local candidates; Business Discovery is still required to confirm access, and access/editorial tags do not prove creative suitability.

## Tavily terms and local budget

Official Tavily docs/help reviewed on 2026-12-23 list 1,000 free Researcher credits per month without a card. Basic search costs one credit; advanced search costs two. Billing help says charges occur only if pay-as-you-go is enabled. Reasonable automated API use is permitted under Tavily's terms guidance, while publisher rights still apply to returned content. The integration uses basic depth, disables generated answers/raw content/crawl/images, stores short snippets for 30 days, and caches responses for 24 hours.

The current local caps are 10 credits/day, 300/month and 10 queries/run, leaving at least 700 of the currently advertised 1,000 monthly free credits outside this workflow's local cap. An uncached request reserves one credit before network access. Uncertain failures remain counted. A confirmed Windows socket denial (WinError 10013) before HTTP is recorded as zero actual credits; this was the single sandbox-blocked attempt. The app never enables pay-as-you-go. Account billing settings and dashboard usage are not visible to ReelStudio. On 2026-12-24 eight successful basic searches used eight daily credits; the monthly local ledger is 12 (including four earlier successes) and one failed reservation remains counted. No paid billing was enabled and additional expenditure remains $0 reported.

Configure the key only as `TAVILY_API_KEY=...` in `C:\ReelStudio\.env.local`. Never share or print it.

## Evidence, memory and recommendation limits

Trend analysis groups only relevant, current, publication-date-known, non-Meta sources. Repeated URLs are deduplicated and distinct source domains are counted. Search-interest, editorial web results and YouTube Blog records remain provider-specific. Tavily search rank is never treated as popularity. Unknown publication dates do not establish freshness.

Trend memory links derived states to source evidence in the existing SQLite database. Foreign-key cascades remove linked observations when their evidence expires or is deleted; an empty memory entry is deleted as well. Expiry runs when the research engine opens, not on a background schedule. The overall research database is not application-encrypted.

Meta API access does not establish permission to aggregate creator metrics or derive trends. The app currently disables Meta-derived trend and performance calculations until that use is established. Meta captions, metrics, IDs and derived labels never go to Tavily or Gemini. Within-creator median/MAD performance comparison code requires explicit authorization and at least five age-matched baseline posts; it is not connected to real Meta data. A single snapshot cannot show growth, and views/interactions do not establish organic virality or causation.

If current evidence is insufficient, recommendation fallback uses generalized local Creative Knowledge Base profiles for original evergreen directions and optional historical visual guidance. These profiles stay local and do not establish current trends. The 2026-12-24 refinement retained 57 unique Tavily URLs; strict reclassification leaves zero source-reviewed relevant observations and zero supported trend signals. Publication dates remain unknown, and independent publisher pages could not be opened in this execution context. One direct profile lead passed an API-accessibility check, but creative suitability is unverified. Fifteen distinct briefs cover nine categories and English/Hindi/Hinglish (4/6/5). Sixteen local aggregate KB profiles provide broad visual-trait support for all 15, but zero briefs has an exact topic/language profile match. The profile set is sparse and weighted toward English quote/poetry and serif presentation. The briefs are original editorial directions, not evidence of current trends or effectiveness. Phase 14's research-quality gate remains unmet; later independently reviewed observations are needed.

## Live pilot and validation (2026-12-23)

The first default-sandbox attempt was blocked before HTTP by Windows `PermissionError: [WinError 10013]`; DNS resolved. That local reservation was reconciled to zero after the socket denial was independently reproduced. In the network-enabled native execution context, four basic Tavily searches succeeded and consumed four credits. They returned 20 rows, 19 unique URLs from 13 domains, eight query-only items and 11 heuristic possibilities pending manual review. All 19 lack provider publication dates. Language heuristics reported English for 13, Devanagari Hindi for five and unknown for one; no Hinglish evidence or verified creator lead was found. No current Tavily signal was emitted, and only a few evergreen recommendations were available. The relevance, freshness, creator-diversity, multilingual and recommendation-breadth acceptance criteria remain unmet.

Validation: focused research/CLI coverage passed 71 tests with one FFprobe-dependent skip before native validation. The final native Windows regression passed **304 tests in 87.64 seconds** using the existing installed FFmpeg/FFprobe binaries. Ruff lint passed for `src` and `tests`; Ruff formatting check reported 118 Python files formatted; `git diff --check` passed with line-ending notices. Privacy checks confirmed `.env.local`, the research database, local watchlist and private HTML report are ignored; only font assets and `.gitkeep` files are tracked under assets/data/references. No paid billing, added dependency, Meta/Gemini request or media download was used; $0 additional expenditure is reported. Phase 14 remains pending owner review; Phase 15 has not started.

## Free-provider alternatives

Tavily remains the only tested general-search API in this implementation. Brave Search API advertises recurring monthly credits, but activation requires a credit card; its help also says API results cannot be retained without a custom plan. That conflicts with the no-card/no-paid-service constraint and the required persistent evidence memory. Google's Custom Search JSON API is closed to new customers and existing customers must transition by 2027-01-01. Microsoft retired Bing Search APIs on 2025-08-11. Existing public RSS feeds remain available but are provider-wide rather than query-specific and have not supplied adequate niche evidence. No alternate general-search API currently meets the project's free, no-card, retainable-evidence constraints better than Tavily.

## References

- [Tavily Python quick start](https://docs.tavily.com/sdk/python/quick-start)
- [Tavily credits and pricing](https://docs.tavily.com/documentation/api-credits)
- [Tavily billing and usage limits](https://help.tavily.com/articles/8298987937-billing-credits-usage-limits)
- [Tavily terms](https://www.tavily.com/terms)
- [Tavily permitted use](https://help.tavily.com/articles/5880393096-permitted-use-customer-applications)
- [Tavily storage and retention](https://help.tavily.com/articles/1612400809-storing-caching-retaining-output)
- [Tavily third-party rights](https://help.tavily.com/articles/4716869118-attribution-third-party-content-rights)
- [Meta DPA content and derived-data definition](https://developers.facebook.com/docs/resp-plat-initiatives/individual-processes/data-protection-assessment/content)
- [Brave Search API plans](https://brave.com/search/api/)
- [Brave API quickstart and activation requirements](https://api-dashboard.search.brave.com/documentation/quickstart)
- [Brave API retention restrictions](https://api-dashboard.search.brave.com/documentation/resources/help-feedback)
- [Google Custom Search API availability and transition](https://developers.google.com/custom-search/v1/overview)
- [Bing Search API retirement notice](https://learn.microsoft.com/en-us/lifecycle/announcements/bing-search-api-retirement)

## Final quality refinement (2026-12-24; not approved)

Eight query families now separate direct profile discovery, niche examples, cultural conversations, independent patterns and aesthetic presentation in English, Hindi and Hinglish. The API request asks for publication metadata and uses the documented time-range parameter where appropriate. The local Instagram domain filter returns profile candidates, not post evidence. Candidate tags from a query remain hints. Persistent query feedback is versioned; older broad-match outcomes remain in the ledger but are excluded from v2 ranking. Repeated low-relevance candidates are downranked without being deleted or permanently rejected.

The previous broad filter marked 23/30 rows possible in the first new pilot. After stricter metadata rules, the current local record has 57 unique Tavily URLs, zero independently source-reviewed relevant observations and no supported trend signal. Provider publication dates remain unavailable/unknown; the public page-open attempt could not retrieve representative publishers. Search-language labels remain heuristic. One direct profile lead was confirmed API-accessible by one bounded official Meta request, but account access does not establish topical suitability or current popularity. Meta data and private reference material were not passed to Tavily.

Fifteen distinct original briefs are available in the private gallery. Coverage: nine categories; English four, Hindi six, Hinglish five. Each brief specifies a human situation, structure/tone, narrative, background, typography/composition, reading experience, rationale and uncertainty. The private KB contains 16 generalized profiles; aggregate visual traits guide all 15 briefs, but exact category/language matching supports zero. Its aggregate supports overlap and remain historically descriptive, not evidence of current trends. Recommendation quality is therefore an editorial pilot; it has not been audience-tested.

Tavily run `614da6b8-1095-4bef-b995-06c56151c1ae` used six uncached credits, returning 30 rows and saving 28 unique URLs with one direct profile lead. Run `85c6c5cc-fcf8-45b0-be0d-9de0677805b6` processed eight planned intents, six cached and two uncached, returning 40 rows, saving ten new URLs and skipping 30 duplicates. Current local ledger: 8 credits today, 12 this month, 12 successful and one earlier failed reservation. The Tavily key remains secret and Git-ignored. Free-tier published allowance is 1,000 monthly credits without a card; local limits are 10/day and 300/month. Pay-as-you-go remained disabled; no additional expenditure was reported ($0).

Creator discovery is not yet adequate: one direct candidate is API-accessible but no creator is creative-qualified; previously listed accounts remain weak or poetry-concentrated. Multilingual source coverage and fresh relevance are not established. No publisher-reviewed evidence was retained. Therefore Phase 14 is not marked complete, the owner must review the private report, and Phase 15 remains unauthorized.

Final native Windows regression passed **311 tests in 71.06 seconds**, using the existing installed FFmpeg/FFprobe binaries. `ruff check src tests` passed; `ruff format --check src tests` reported 118 files already formatted; `git diff --check` passed with only standard Git LF-to-CRLF notices. Privacy checks confirmed `.env.local`, `data/research.sqlite3`, the private creator watchlist, generated report and Phase 14 test-temp paths are ignored. `git ls-files -ci --exclude-standard` returned no tracked ignored files; only expected font assets and placeholder files are tracked. No new dependencies, AI calls, media downloads or paid services were used; additional expenditure remains $0. The owner has not reviewed the refreshed report. Phase 14 is conditionally complete for development; Phase 15 is authorized and in progress.
