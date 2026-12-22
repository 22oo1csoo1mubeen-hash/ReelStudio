# Phase 11 — Background Discovery Technical Plan (Draft)

This document is an offline planning outline only. Phase 11 implementation has not started. No provider or asset source is selected or currently verified, and no media has been requested or downloaded. Recheck current source terms, licensing, availability, costs and platform requirements when Phase 11 is explicitly authorized.

## Goal and boundaries

Find real-world background candidates that meet an explicit creative query and can be used under documented permission. Return candidates with enough provenance and technical metadata for human review. Fail closed when license, attribution, source identity, or use rights are unclear.

Phase 11 should not generate text, infer autonomous creative direction, publish media, schedule Reels, choose music or claim trend awareness. It should not use the private reference library as a remote search payload or transmit private reference media.

## Proposed flow

1. Accept a bounded search request: subject/scene terms, target aspect ratio, intended duration, orientation, minimum effective resolution, exclusions, and user-specified licensing constraints.
2. Ask an explicitly configured source adapter for metadata and a candidate asset URL. Each adapter must document the current API/terms basis and whether attribution or account credentials are required.
3. Validate licensing fields before downloading. Reject unknown, incompatible, expired or unverified rights. Do not infer a license from a search listing or thumbnail.
4. Retrieve only the selected candidate, with size/time limits and safe temporary-file handling. Preserve the listing and direct-asset URLs separately.
5. Inspect media locally using FFprobe/FFmpeg: codec/container, duration, orientation, dimensions, frame rate and decode integrity. Compute a cryptographic content hash and mark duplicates.
6. Save a provenance record and a local review item. Require a human to accept or reject the asset before it is treated as production-eligible.
7. Delete rejected temporary media according to the configured retention policy; retain only accepted assets and their source/license record where the license allows it.

## Adapter and record boundaries

Keep provider-specific code behind a small adapter contract so an unavailable source can be disabled without changing the renderer. A candidate record should include source/provider name, original listing URL, direct media URL when permitted, creator/attribution text, explicit license identifier and terms URL, retrieval timestamp, asset hash, media probe results, validation outcome, and review status. Store credentials only in the existing ignored local environment/config path. Never log credentials or signed URLs.

Downloaded files and source manifests remain private/local unless a license and the owner explicitly permit distribution. Public tests and examples use synthetic metadata and generated fixtures. Do not commit downloaded media, private manifests, galleries, thumbnails, or credentials.

## Resource and safety limits

Use sequential, bounded requests with timeouts, retry limits, response-size caps and provider pacing. Do not add a paid provider, subscription, heavy model, or dependency without a separate cost and platform review. Follow source terms for caching, attribution, modification, rehosting and deletion. Never bypass access controls or scrape a site when its permitted-use status is unclear.

## Validation plan for authorized implementation

- Unit-test license acceptance/rejection and provenance completeness with synthetic adapter responses.
- Test URL/domain allowlists, redirects, response sizes, timeouts and malformed metadata without live downloads.
- Test FFprobe/decode validation, image/video orientation, effective crop dimensions, duplicate hashes and cleanup behavior with synthetic fixtures.
- Use opt-in live integration checks only after a source's current terms and account requirements are verified. Record the source URL, test date, response status, cost (if any) and actual outcome.
- Generate a local gallery showing the candidate, required attribution/license summary, technical metrics and review controls. Do not treat technical validity as a license grant.

## Decisions still open

- Which currently available source, if any, has suitable explicit licensing and permitted automated access.
- Whether source credentials are necessary and how user account access will be protected.
- Allowed media retention, attribution placement and whether derivatives/crops are permitted.
- Quality thresholds for effective resolution, duration, movement and orientation per renderer mode.
- How to represent license changes or asset takedown requests after ingestion.

Resolve these questions with current source documentation and a small owner-approved pilot only after Phase 11 is authorized. This outline is not evidence of source eligibility or permission.
