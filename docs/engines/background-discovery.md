# Phase 11 — Background discovery engine

## Status and owner approval

Phase 11 was completed, validated and owner-approved on 2026-12-23. The owner reviewed the private gallery, approved the visual quality of 10 selected videos and two high-resolution Openverse photographs, and explicitly accepted the reduced photo evaluation. The six-to-eight-photo evaluation was not completed. Phase 12 is not authorized.

## Implemented discovery flow

The `reel background` CLI supports Pixabay photo/video discovery and anonymous Openverse photo search. User briefs produce short visual queries; full on-screen text and private reference content are never sent to providers. Separate essential-subject phrases and optional aesthetic preferences keep scene requirements apart from flexible guidance. Locally retrieved generalized Creative Knowledge Base traits contribute soft scoring only.

Essential matching normalizes case, diacritics and common inflections, then applies a small explicit synonym vocabulary (for example friend/friendship/companion, laughter/chuckle, café/coffeehouse, train/railway, and street/road). Every required phrase token must match its normalized equivalent in provider titles/tags. All tokens must match, so an unrelated subject is not accepted because it shares only mood words. This is a conservative metadata filter; it can reject relevant media when tags are sparse and accept misleading provider metadata. It is not reliable semantic understanding or subject detection.

Queries are explicit user-invoked CLI operations, sequentially paced and cached for 24 hours. Search cache keys are provider-specific. Search/candidate, provider-event, rejection and use records persist in ignored `data/backgrounds.sqlite3`. Pixabay credentials are read only from `.env.local` or process environment and never emitted in logs or reports. HTTP 429 events from searches and downloads retain status and rate headers. `Retry-After` supports seconds and HTTP-date syntax; a bounded provider cooldown is stored. Later searches return a clear wait error, and a batch download stops at its first 429 rather than continuing to request more media. Candidate rejections, rate-limit events and other provider failures are separately organized in the HTML and JSON report while raw provider diagnostics remain available.

Downloads are bounded and use HTTPS provider allowlists, temporary files and atomic replacement. Images are fully decoded with Pillow and measured after EXIF orientation. Videos pass FFprobe and full FFmpeg decode. Configured byte, duration and effective 1080×1920 portrait crop gates remain in force. Candidate provenance includes listing URL, creator, source, license and available attribution. A candidate is not production-eligible until its local file, hash and technical checks pass, it is explicitly accepted locally, and applicable license/third-party-rights checks are satisfied.

## Evaluation and visual review

Twenty distinct downloaded video files passed FFprobe and complete FFmpeg decode. Ten selected videos are in the owner-approved gallery: `pixabay-217105`, `pixabay-202753`, `pixabay-163331`, `pixabay-20454`, `pixabay-233390`, `pixabay-389491`, `pixabay-84973`, `pixabay-292155`, `pixabay-170712` and `pixabay-127494`.

The curated set excludes clearly mismatched or repetitive candidates, including dog footage returned for friends-laughing, unrelated coffee-in-bed footage returned for a morning-city-walk, prominent storefront lettering, letterboxing and repetitive generic nature/sunset scenes. Five sampled frames confirmed that the green/yellow forest road and mist of `pixabay-163331` are part of the source video, not a preview tint. It remains with a warning. Sampling does not prove uninterrupted suitability or rule out transient problems between sampled times.

The reduced photo pilot includes two downloaded Openverse images that passed actual decoded dimensions and the existing no-upscale crop gate: one CC0 group photo and one CC BY 2.0 city/bridge photo. Other Openverse metadata claimed large dimensions while fetched files decoded at smaller sizes and were rejected. Several source requests returned HTTP 429 and were not retried. The anonymous search response later showed no remaining usage for the day. No additional media was downloaded after the owner approved the reduced evaluation.

The gallery records candidate previews, queries, provider titles/tags, source/license/creator, dimensions, technical validation, warnings, automated rejections, provider rate-limit events and other provider failures. It distinguishes metadata filtering from sampled-frame review and owner visual approval. The owner approved the 10-video/two-photo gallery; that approval does not automatically accept every record into production use. No background selection, text placement or final artistic composition is performed in Phase 11; those belong to Phase 12.

## Provider permissions and limitations

### Pixabay

Video discovery and downloads are operational for the tested workflow. The standard photo response variants do not meet the configured 1080×1920 effective crop minimum. The owner's request for full API image access remains pending. Pixabay documents `fullHDURL`/original image fields as available only for approved full API accounts, and states its API is designed for real human requests, discourages lots of automated queries, requires 24-hour response caching, and disallows systematic mass downloads. Full-resolution access is a resolution entitlement; it does not itself authorize unattended automation. Keep use user-invoked and follow current API conditions. See [Pixabay API documentation](https://pixabay.com/api/docs/) and [Pixabay Terms of Service](https://pixabay.com/service/terms/).

### Openverse

Openverse is used only as a photo provider with photograph/large/non-mature filters and CC0/CC BY results. Its API provides anonymous and registered access subject to rate limits. Terms require rate-limit compliance, prohibit scraping and quota circumvention, and place responsibility on users to verify each work's license and source terms. Openverse reserves the right to charge fees for commercial use or heavy usage; no such paid or high-volume use was made in Phase 11. The two qualifying photos demonstrate the adapter, but anonymous quotas constrain further queries. No scrape, alternate endpoint or extra machine was used to work around the limit. See the [Openverse API](https://api.openverse.org/v1/), [Openverse Terms of Service](https://docs.openverse.org/terms_of_service.html), and [search documentation](https://docs.openverse.org/api/reference/search_algorithm.html).

### Pexels

No Pexels API key is configured, so there is no Pexels adapter/live evaluation. Current official guidance reports new key issuance paused. Integration remains dependent on valid key availability and applying the current API terms, request limits and prominent source attribution. See [Pexels API documentation](https://www.pexels.com/api/documentation/) and [key issuance help](https://help.pexels.com/hc/en-us/articles/900004904026-How-do-I-get-an-API-key).

For all providers, source license labels are not legal clearance. Openverse does not independently verify each listing's license. Review attribution and rights involving people, property, trademarks and other restrictions before production use.

## Commands

```powershell
reel background --help
reel background provider-status
reel background search "rain window city reflections" --type video --provider pixabay
reel background search "friends laughing together" --type photo --provider openverse
reel background discover --category nostalgia --concept "quiet autumn walk" --type mixed --require-subject "autumn street" --aesthetic "natural light"
reel background list
reel background download pixabay-12345
reel background review pixabay-12345 --accept
reel background review pixabay-12345 --reject
reel background usage
reel background gallery
```

Store a Pixabay key only in `C:\ReelStudio\.env.local` as `PIXABAY_API_KEY=...`. Never paste credentials into chat, source files or logs. The environment file is Git-ignored.

## Privacy, cost and known limits

Private reference media, exact reference text and source identifiers are not sent to discovery providers. Only short visual queries are transmitted to the selected provider. No AI inference, new dependency, paid service or additional expenditure was used; reported additional expenditure is $0.

Provider metadata is not pixel-level semantic analysis. There is no reliable subject/face, logo/text, negative-space or temporal detection, no trend ranking, and no automatic background selection. Provider dimensions can be inaccurate; the file itself is decoded and measured. Full video decode proves file integrity, not aesthetic suitability at all times. Sampled frames may miss transient events. Licensing metadata and attribution can be inaccurate or incomplete and must be checked.

## Final validation

The owner-approved reduced evaluation contains 10 videos and two photographs. Provider status is: Pixabay video workflow operational; Pixabay full-resolution photo access pending; Openverse two-photo pilot demonstrated with anonymous limits remaining a constraint; Pexels integration waiting on key availability. Final native Windows regression passed 224 tests in 65.79 seconds, including FFmpeg/FFprobe integration and previous content-generation/rendering coverage. Ruff lint, formatting (123 files), `git diff --check` and privacy-ignore checks passed. No additional expenditure was reported. Keep all downloaded media, local database, credentials, private references and galleries ignored. Do not begin Phase 12 without explicit authorization.
