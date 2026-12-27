# Internet research engine

## Status and scope

The Phase 13–14 research adapters are complete for development. They collect bounded public metadata and search results for local review. The evidence so far is not sufficient to establish reliable creator diversity, multilingual relevance, or current trends. Do not treat account accessibility or a search result as evidence of creative fit.

The research path is separate from content generation and rendering. It does not publish, download Instagram media, send private references to a provider, or automatically claim that a topic is trending.

## Sources

### Meta Business Discovery

`src/reelstudio/research/meta.py` performs read-only, sequential requests for manually curated public Business/Creator account metadata and recent caption fields. It does not request or download media, fetch frames/audio, or invoke an AI model. The owner maintains the token locally; renewal is manual. Errors are bounded and sanitized. Provider rules, permissions and data-retention requirements must be checked before changing fields or collection frequency.

The last documented bounded owner-watchlist pass checked nine candidates. Eight accounts were API-accessible and each returned one item; the local caption filter found zero relevant or possible matches. Six timestamps were within 30 days, but caption language and creator suitability were not established. This proved a working request path, not research quality.

### Tavily and RSS

Tavily searches are explicit, capped, sequential and cached. Query intent is built locally. The engine stores source URLs and sanitized result metadata in ignored local SQLite, applies conservative filters, and preserves uncertainty. Provider-wide RSS feeds are supplementary and are not query-specific. No private reference text, IDs, evidence, media or owner ratings are sent.

The final documented pilot retained 57 unique Tavily URLs. No result had an independently source-reviewed relevant observation or verified publication date; no supported current trend was produced. One direct profile lead was API-accessible but not qualified for creative suitability. Search-language labels and relevance remain heuristics.

## Storage and safeguards

- Credentials are loaded from ignored `.env.local` or the process environment and never logged.
- Requests use configured caps, timeouts, pacing and bounded retries. Local budgets do not prove account-level provider limits or billing status.
- Meta-derived data is subject to provider-specific retention and deletion rules. Local cleanup is not physical erasure; custom exports need manual deletion.
- Search snippets and metadata are leads only. Review original publishers and dates before treating them as evidence.
- Do not send Meta Platform Data to another provider. Do not transmit private reference material.
- Keep paid billing disabled. Do not automate unattended searches unless current provider terms expressly permit the exact use.

## Maintenance

Provider contracts and source quality can change. Recheck official access terms, quotas, retention and permissions before changing adapters. See [trend memory](trend-research.md), [environment configuration](../ENVIRONMENT.md), and [open issues](../operations/open-issues.md).
