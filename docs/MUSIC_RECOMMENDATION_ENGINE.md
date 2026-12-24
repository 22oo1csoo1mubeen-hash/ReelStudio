# Phase 15 — Identifiable Song Recommendation Engine

**Status: Completed and owner-approved for development on 2026-12-24.** The implementation is
authorized for the Phase 15 checkpoint. Phase 16 is authorized and in progress separately.

## Purpose and boundary

Recommend up to three identifiable songs for a Reel, with exact title and artist search text,
while preserving an explicit mood-direction fallback. ReelStudio does not provide audio, copy
lyrics, publish posts, or claim access to Instagram's licensed music catalog. The owner must
search in Instagram and check account, regional, and intended-use eligibility.

## Catalog and provenance

The local ignored `data/intelligence.sqlite3` now contains **247 distinct Apple India Store song
identity records**, returned by ten bounded artist searches on 2026-12-24. A curated subset of
**49 tracks** has editorial tags for categories, mood, energy, tempo, and vocal character. Those
tags are subjective compatibility judgments; Apple does not supply or verify them. All 49 have a
store track ID, title, performer string, retrieval timestamp, and official store listing URL. The
catalog also keeps album title separately from an optional verified version label. It does not
store API response blobs, previews, artwork, or audio. An Apple Store listing verifies identity
metadata, not performance popularity, Instagram availability, licensing, or audience fit.

No verified popularity evidence was available in this review. No song is called trending. No
Instagram availability or rights state is asserted. The local Creative Knowledge Base has 16
profiles and no music/audio traits; reference text, reference IDs, media, and audio were not sent
to any provider. Therefore no reference-derived song preferences are claimed.

The provider adapter is Apple iTunes Search API, `country=IN`, `media=music`, `entity=song`.
Requests are on-demand, capped at 50 results, separated by a persisted four-second local request
interval (about 15 calls/minute), and use a 15-second timeout with sanitized failures. Apple documents an approximate limit
of 20 calls/minute and recommends minimizing result counts and caching for larger deployments.
The implementation stores only allowlisted identity fields. Apple restricts previews and artwork
to promotion of the corresponding store item, so those assets are intentionally excluded. See
[Apple's Search API documentation](https://performance-partners.apple.com/search-api).

## Ranking and fallback

For curated tracks, ranking combines primary and secondary category fit (0.29), editorial mood fit (0.24), visual
atmosphere (0.14), background motion (0.06), reading pace (0.10), language preference (0.07),
energy fit (0.05), owner preference (0.03), metadata freshness (0.03), and editorial confidence
(0.03). Recent recommendations and owner-selected tracks receive a repetition penalty. Alternative
selection prefers different artists and different lead mood tags before filling remaining slots.
Gallery cases rank independently of stored user history so review results are repeatable; live CLI
recommendations do use recommendation and owner-selection history.
Scores are deterministic compatibility heuristics, not audience-performance predictions. Track
language remains `unknown` where the identity provider did not supply evidence; content-language
compatibility is a flexible preference.

The engine returns named tracks only when curated identity records meet a category/tone match.
Otherwise it falls back to the pre-existing generic musical directions, explicitly labelled as
directions rather than songs. POV is treated as a format; a humorous POV can match playful tracks
only when the saved tone/text contains a supported humor cue. Current popularity has no path to a
positive claim without attributable, timestamped platform evidence.

## Private review gallery

The gallery is `references/reports/music-recommendation/phase15-review/index.html`. It contains 15
cases: five English, five original local Roman Hindi evaluation examples, and five Hinglish. Each
card uses a real local Phase 12 evaluation-only asset and shows its subject label, mode, dimensions,
source page, provider/creator, license reference, and production restriction. Seven cards use
muted local footage previews and eight use local photos. Existing evaluation assets are reused;
they are not newly downloaded or made production eligible. The gallery shows actual song titles,
performers, optional verified version, primary and alternative recommendations, exact Instagram
search phrase, Apple provenance, editorial rationale, unknown popularity/availability and rights
caveats. It contains no song audio, preview, artwork, or lyrics.

The refined gallery provides **15/15 named-track primary recommendations** and 45 named options
(three per case); generic fallback cases: **0**. This is catalog coverage in the representative
sample, not evidence that every future Reel will have a suitable match. The original gallery's
generic-direction-only state is retained as a documented before/after comparison in the gallery
notice and history: the initial version had 0/15 named primaries; this revision has 15/15.

## Local data and CLI

Track metadata, preferences, recommendation history, feedback, and a request pacing clock use
additive tables in ignored `data/intelligence.sqlite3`. Historical content and feedback remain
local.

```powershell
reel music status
reel music catalog-search "Prateek Kuhad" --limit 20
reel music curate-track apple-in-1519457069 --categories heartbreak,sadness `
  --moods reflective,melancholic --energy low --tempo unhurried `
  --vocal soft_vocals --rationale "Subjective editorial fit for restrained heartbreak."
reel music recommend <candidate-id>
reel music brief <creative-brief.json>
reel music recent --limit 10
reel music feedback <recommendation-id> <option-id> selected --note "fits the Reel"
reel music gallery
```

Catalog search only imports parsed identity fields; it does not automatically apply emotional
tags. `curate-track` explicitly records local subjective suitability. The CLI and engine do not
download or render audio.

## Source and evidence limits

- Apple Store identity does not establish Instagram catalog availability, regional/account access,
  current popularity, trend status, or rights for a specific use.
- No public chart data met an attributable evidence bar in this refinement. The popularity path
  remains unavailable; offline named-song recommendations work independently.
- The Meta content-publishing documentation describes media publishing and limits; it does not
  establish an Instagram music-catalog endpoint for this application. See [Meta's publishing
  guide](https://developers.facebook.com/documentation/instagram-platform/content-publishing).
- Tavily credits were not used. Search-result rank and listicles are not treated as popularity.
- Mood, vocal, tempo, energy, and category tags are editorial and require owner review.
- Some regions/accounts may not expose a listed Apple song in Instagram, and store entries can
  change over time.
- All current review backgrounds remain evaluation-only. Source pages and licenses must be
  rechecked before any production use.

## Validation state

The implementation adds tests for identity parsing, removal of preview/artwork fields, sanitized
provider failures, local persistence, subjective curation, named offline recommendations,
repetition avoidance, and the English/Roman Hindi/Hinglish gallery contract. The previous project baseline was
336 tests. The final native Windows regression passed 342 tests in 68.51 seconds with existing
FFmpeg/FFprobe; Ruff lint, 154-file formatting, `git diff --check` and Git-ignore checks passed.
No additional expenditure occurred. The owner approved the Phase 15 gallery and authorized its
commit and push. Current known limitations: Instagram trends and account/region availability remain
unknown; metadata does not establish rights; editorial fit tags are subjective; humor and everyday
relatability need refinement; evaluation backgrounds are not production-approved. Minor ranking
refinement is scheduled for Phase 18; comprehensive validation is scheduled for Phase 23.
