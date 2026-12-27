# Trend research and memory

## Status

Trend analysis is implemented as a conservative, local evidence layer. The completed Phase 14 development work did not meet the research-quality target: the available public sample is sparse, undated and weakly relevant. ReelStudio currently has no supported current-trend signal. It must say “unknown” when dated, relevant evidence is missing.

## Flow

1. Build bounded query intents locally from the requested language, category and research purpose.
2. Collect only permitted public metadata through the configured research adapters.
3. Normalize URL identity, cache results, and record provider usage in the private local store.
4. Apply relevance and date checks. Keep “possible”, “unrelated” and “unknown” distinct; a query label is not an observation.
5. Aggregate retained observations into trend memory and recommendations only when source relevance and time support it.
6. Expire or delete provider data according to the relevant provider rules. Do not turn absence of data into a negative claim.

`src/reelstudio/research/` owns source collection and query feedback; `src/reelstudio/trends/` owns analysis and memory. Meta and Tavily evidence remain separate. Meta data is not sent to Tavily or an AI model.

## Evidence and limitations

The final Tavily pilot retained 57 unique URLs and produced no independently source-reviewed relevant observations, no verified publication dates, and no supported trend signal. Fifteen editorial briefs covered nine categories: four English, six Hindi and five Hinglish. The local Knowledge Base supplied only broad visual-style cues; no exact topic/language profile match supported those briefs.

The owner-curated Meta pass checked nine candidates. Eight accounts were accessible and all eight sampled captions were classified unrelated. Six timestamps were within 30 days, but language and creator suitability were not established. The active collection remains concentrated and cannot support broad creator or language claims.

These outcomes are historical pilot evidence. They do not show audience performance, causation, trend velocity or present-day popularity. Text classifiers and language labels are heuristic. Search-result snippets are not independently verified source content.

## Privacy, cost and operations

- Queries are bounded and user-invoked; provider requests obey configured pacing and local budgets.
- Private reference media/text, exact reference IDs, personal ratings and Meta data are not shared with general-search providers.
- Local budget values are not provider-side quota confirmation. Keep paid billing disabled.
- Respect provider terms for use, attribution, storage and deletion. Do not infer permission for unattended collection.
- Do not label generated briefs as trending without current, dated, relevant evidence.

See [Internet research](internet-research.md), [open issues](../operations/open-issues.md), and [the trend implementation decisions](../DECISIONS.md).
