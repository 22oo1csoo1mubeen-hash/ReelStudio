# Phase 10 — Multilingual Original Content Generation

## Status

Phase 10 is completed, regression-validated and owner-approved on 2026-12-22. Phase 11 has not
started. The planned 54-candidate evaluation was not run.

## Implemented capability

- Typed, resumable generation requests and candidate records for English, Devanagari Hindi and
  Roman-script Hinglish, with category, emotional tone, format and count controls.
- Prompt v4 asks the model to establish a relatable concept and audience connection before
  expressing the final on-screen text. The concept and audience connection are structured metadata;
  display text excludes explanatory prose.
- Approved illustrative calibration examples live in `config/creative-calibration.json`. Selection
  is limited by language, theme and format, with at most four examples in a request. A local
  similarity guard checks every stored/generated candidate against all approved examples.
- Optional manually curated format, topic and unverified trend-note inputs are supported through
  repeatable `--research-format`, `--research-topic` and `--research-trend-note` CLI options. No
  automatic research, trend detection or current-trend claims are implemented.
- Candidate text, prompt/version, provider/model, local aggregate context, usage, validation result
  and resumable runs persist in ignored `data/intelligence.sqlite3`. The Phase 9 verified Gemini
  Free Tier route remains the only enabled live provider.

## Reference grounding

The prompt-v3/v4 retrieval path now inspects local `visible_text` only to derive coarse structures:
one-line/multiline, approximate length, two-line, POV, question and quotation markers. It passes
only structure labels and unique-reference support counts (minimum three) to the model. Private
reference IDs, exact text, evidence and media remain local.

The local audit inspected 120 semantic records. Examples of language-level shape counts include
English one-line 91, medium 57, short 44, quoted-voice 39, multiline 11 and two-line 5; Hindi
medium 5 and one-line 4; Hinglish one-line 12, medium 7 and quoted-voice 5. These are heuristic
counts from this corpus, not population preferences. Direct category retrieval is used only when
at least three references match the category/emotion evidence and a structure has minimum support;
otherwise the prompt labels fallback context as language-level. The semantic `format` field often
describes the media layout and is not treated as writing-form evidence.

The private mapping of structural profiles to supporting reference IDs is at
`references/reports/content-generation/phase10-review/reference-writing-grounding.md`.

## Prompt-version evidence and creative review

- **v1:** six original evaluation candidates and three separate probe candidates are preserved.
  Four of the six evaluation samples leaned on everyday props or decorative metaphor; two were
  more direct emotional lines.
- **v2:** nine pilot candidates were generated across the three languages. The final language check
  reclassified one English-only candidate labelled Hinglish; eight remain usable.
- **v3:** six targeted candidates were generated (two per language); all six pass the final
  deterministic language check. The earlier review found some stronger directness but remaining
  familiar turns.
- **v4:** twelve candidates were generated, four each in English, Hindi and Hinglish. The owner
  reviewed and approved the refined direction. Final deterministic validation accepts eleven and
  rejects one English-only humor response labelled Hinglish. This does not count as completing the
  separate 54-candidate evaluation.

The owner reported that v4 was noticeably closer to the intended direction and accepted the
representative pilot as sufficient creative evidence for Phase 10. The saved private report
contains the actual prompts, selected examples, sanitized context, provider/model and latency,
every response including rejected/weak results, and validation outcomes. The quality decision is
owner approval of this pilot, not proof that every candidate is strong.

## Language and originality checks

English-only text cannot pass as Latin-script Hinglish without at least one recognized Roman Hindi
marker. Mixed Latin/Devanagari Hinglish remains allowed. Existing records were rechecked: nine
Hinglish-labelled candidates were examined and two English-only outputs (one v2 and one v4) were
reclassified as rejected. The other seven passed the marker check. This lexicon check can miss
unlisted transliterations and cannot certify idiomatic Hinglish.

Near-duplicate checks use a token-set Jaccard threshold and are a limited lexical signal. A local
review of 36 saved candidates found no candidate at the rejection threshold against the approved
calibration examples. Neither check establishes worldwide originality or audience response.

## Provider and budget

Configured live model: Gemini `gemini-3.5-flash-lite` in the owner-confirmed unbilled Free Tier
project. No billing was enabled. Current local quota-day ledger: 11 reservations (9 successful, 2
failed); 7,292 provider-reported input and 3,792 output tokens; 9,432 estimated input plus 5,024
reserved/reported output = 14,456/20,000 local tokens, with five request slots and 5,544 tokens
remaining. One confirmed pre-inference denial was reconciled; HTTP 503 reservations remain counted.
These local caps do not represent Google account quota. Reported additional expenditure: $0.

## Validation

The full native Windows regression suite passed **193 tests in 65.32 seconds**, including real
FFmpeg/FFprobe integrations using the installed WinGet FFmpeg 9.1 tools through a process-local
`REELSTUDIO_FFMPEG_BIN`. Ruff lint and Ruff formatting passed for 113 files; `git diff --check`
passed. Git privacy checks confirmed credentials, databases and private reports are ignored. No
dependencies were added. Reported additional expenditure is $0. The Phase 10 change is checkpointed
in GitHub as recorded in `docs/PROGRESS.md`. Phase 11 has not started and requires explicit owner
authorization.
