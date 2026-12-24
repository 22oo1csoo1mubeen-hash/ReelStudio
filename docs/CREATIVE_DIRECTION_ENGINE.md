# Phase 12: creative direction engine

## Status and gate

Phase 12 is **completed and technically validated** after the owner authorized a final targeted aesthetic refinement.
The final revised gallery is not represented as personally reviewed by the owner. Phase 13 was conditionally completed for development. Phase 14 is now authorized and in progress; no Phase 15 work is authorized. No paid
services, provider requests, AI inference, asset downloads or new dependencies were used; reported additional
expenditure is $0.

## Direction pipeline

`reelstudio.direction` creates a typed `CreativeBrief` from a usable saved Phase 10 candidate, local aggregate
Knowledge Base evidence and already-local evaluation backgrounds. The saved candidate text is retained exactly. The
brief records language/script/category, emotional and audience intent, writing format, evidence scope and support,
background provenance/mode, typography and playback preferences, validation, warnings and overrides. Phase 12 uses
local deterministic decisions and does not call Phase 9 models.

The nine-case evaluation gallery calls `create_brief` without a mode, background ID, typography override or layout
override. Selection uses category and tone, source/provider tags and labels, candidate intent/text, and a small
provider-suitability tie-breaker. Search-query phrases cannot establish a subject match by themselves. Category
incompatibility is rejected where metadata identifies it. The gallery excludes each already-selected asset from later
choices. These are explainable metadata heuristics, not visual subject recognition. A weak or uncertain score is
flagged for owner inspection; it is not presented as semantic certainty.

The brief queries local aggregates separately for content/emotion, language, aesthetic/composition, typography,
background/motion and visible-text writing structure. Only generalized labels with at least three unique-reference
supports are retained. Writing retrieval uses the sanitized Phase 10 structure path and marks language-level fallback
when category evidence is insufficient. No reference IDs, source wording, evidence or media enter the brief or public
logs.

Typography remains adaptive: the brief selects a suitable bundled family and target range, while Phase 7 measures fit,
font size, alignment, placement and contrast. It can use Cormorant Garamond, Inter, Caveat or Noto Serif Devanagari as
appropriate. The renderer can choose dark or light text, and uses a localized feathered contrast treatment only when
sampled contrast needs help. Final refinement restored the standard 8%/8%/14% safe-area insets and retained the
lower-right controls exclusion; text placement can again use more of the frame. The renderer enforces these geometric
guards but cannot guarantee identical visible placement across every device or UI state. Candidate text remains
unchanged; the adapter adds line breaks only to passages over 140 characters, leaving ordinary copy to the measured
renderer. A 48px minimum requested size (about 16px in the 360x640 previews) preserves mobile legibility while allowing
the renderer to shrink only when layout constraints require it. Font weight stays moderate, and aesthetic metadata is
only a low-weight soft tie-breaker after essential subject matching.

Playback duration follows saved reading-time metadata. Still photos can remain static or receive subtle motion;
existing footage uses a short selected trim. Existing crop/grade, typography, photo/video renderers and FFprobe/full
decode validation remain in use. No separate rendering engine was added.

## Private review gallery

Open `references/reports/creative-direction/phase12-review/index.html` (ignored by Git). It contains nine usable
Phase 10 candidates, three each in English, Hindi and Hinglish, across heartbreak, friendship, humor, nostalgia,
motivation, Shayari, romance and POV. Nine distinct local evaluation assets cover static photo, animated photo and
moving footage. For each case the report includes an encoded MP4, 1080x1920 midpoint image, 360x640 mobile preview,
previous-cover/new-frame comparison, source/license provenance, selected layout/font/size, sampled contrast, relevant
knowledge groups, warnings, FFprobe and full-decode status.

All nine outputs are 1080x1920 H.264 silent MP4s and pass FFprobe and full decode. The actual renderer-selected
10th-percentile sampled contrast ranges from 4.546:1 to 18.174:1 in the final run, above the 4.5:1 target for these
sampled frames.
Sampling is temporal for footage/moving photos and one frame for static photos. The static-photo validator retains a
mean decoded-frame difference limit of 1.5 and a changed-pixel limit of 12%; the latter accommodates low-amplitude
H.264 reconstruction variation. A real sample remained visually unchanged across beginning/mid/end inspection with
mean difference below 1.0. Larger or broad visible changes still fail.

The before/after images compare previous encoded covers with new encoded midpoints for all nine cases. The changes
include autonomous asset/mode selection, measured positioning/alignment, larger readable type for the Hindi Shayari
case, adaptive foreground color and contrast, and removal of manual per-gallery asset/layout overrides. These are
internal engineering comparisons, not owner-approved aesthetic outcomes.

## Public inspiration research

Research was limited to public examples and platform guidance. Search surfaced the [ReelClub two-font Reel template]
(https://reelclubapp.com/template/two-fonts-reel/) and [Pictame aesthetic-text feed]
(https://pictame.com/en/discover/hashtag/aesthetic-text), but their pages were not accessible for reliable, detailed
post-by-post verification. No specific recurring creator style or current trend was inferred from them. The secondary
[iimagined overlay article](https://iimagined.ai/blog/instagram-reels-text-overlay) discussed phone readability and
contrast; this was treated as a reminder, not platform policy. The [Meta Ads Guide for Instagram
Reels](https://business.facebook.com/business/ads-guide/update/video/instagram-reels/outcome-engagement/post) advises
ad creators to leave 14% top, 35% bottom and 6% side areas clear. Those ad specifications inform the conservative
safe-area check only. None of these sources authorizes trend claims or automatic creative behavior.

## CLI and limitations

- `reel direction create CANDIDATE_ID --output PATH [--mode ...] [--asset-id ...] [--evaluation]`
- `reel direction inspect BRIEF.json`, `validate BRIEF.json`, `render BRIEF.json OUTPUT.mp4`, and `gallery`.
- Gallery defaults have no per-sample background, mode, font, size, alignment or layout override.
- Evaluation-only backgrounds remain blocked from production briefs. Provider access, asset rights and review status
  are not promoted by this phase.
- Subject, person, face, expression, scene meaning, negative space and text-safe background regions are not detected
  by the creative director. Phase 7's sampled contrast and composition measures are heuristics and sample finite
  times; they do not track a moving subject between samples.
- Knowledge retrieval is descriptive, corpus-dependent and subject to a three-reference threshold; it does not prove
  audience preference or effectiveness. The final revised gallery is not represented as personally reviewed by the
  owner.
- There is no automatic trend research, text generation, music selection, originality ranking or complete production
  rights validation.

## Validation record

The final native Windows full-suite, Ruff lint/format, Git privacy and `git diff --check` results are recorded in
`docs/PROGRESS.md`. The private gallery and every generated video/frame/report remain ignored. Phase 12 is complete;
At the historical Phase 12 checkpoint, Phase 13 was next. The owner later completed Phase 13 conditionally and has since separately authorized Phase 14; this document describes Phase 12 only.
Production creative briefs require Latin-script text. The brief carries separate language, script and presentation metadata; Hindi uses the Roman Hindi presentation, and Hinglish remains a distinct mixed-language label. The low-level typography renderer retains historical multilingual support, while production brief validation rejects Devanagari and Urdu text.
