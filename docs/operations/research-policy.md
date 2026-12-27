# Research policy hosting draft

The static pages under `site/research-policy/` and the manual-only Pages workflow are deployment drafts. They are not published, do not create an acceptance record, and do not make the YouTube Data API workflow permissible. Both pages visibly say they are drafts. The privacy page also calls out the missing owner-approved contact method, so it is not ready to be treated as a final legal notice.

## Current provider finding

The current YouTube Data API use case is not enabled. The official policy compliance guide says API clients must not infer a video's content category/type and must not merge or combine YouTube API data with other data. The current Phase 13 purpose is to categorize/query public items and combine sources into creative research. Public terms and privacy URLs, an acceptance record, and local retention alone cannot cure that mismatch. Do not enable the current API adapter or claim compliance based on publishing these drafts.

The YouTube Researcher Program offers expanded public-corpus metadata access only to eligible academic researchers affiliated with an accredited higher-education institution who intend to publish research and meet its other criteria. ReelStudio has not established eligibility or applied. It is not a workaround for the ordinary API policy limits.

## Owner-controlled publication steps

No publication has been performed. After reviewing both draft files and explicitly approving publication, the owner can:

1. In the GitHub repository, open **Settings → Pages**.
2. Set **Build and deployment → Source** to **GitHub Actions** and save.
3. After the approved files and manual-only workflow have been pushed, open **Actions → Publish research policy drafts (manual only) → Run workflow**.
4. Confirm the resulting public HTTPS URL and review the deployed pages. The manual workflow publishes only the two files in `site/research-policy/`.

The workflow has no push trigger. Do not run it before the owner approves publication. Publication would make the current *draft* language public; the pages must first be finalized, including an approved contact method, if they are intended to serve as actual policies.

## Manual action required

The only owner input needed to make the privacy draft publication-ready is an approved public contact method or an explicit decision about an appropriate contact channel. This file intentionally does not invent or disclose personal contact information. Separately, a public research/creative-inference use of YouTube API Data would need a compliant, independently reviewed purpose; the current one must remain disabled.
