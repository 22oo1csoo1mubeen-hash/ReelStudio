# Phase 23 operational validation plan

**State:** preparation only; no recurring task is enabled and no days are simulated. This plan
starts only after the owner accepts the engineering review and separately authorizes an operational
pilot. It does not authorize Instagram publication.

## Daily record (14 consecutive calendar days)

Target two fresh Reels per day. For each session, retain the session ID, generation mode, candidate
IDs, language/category, originality comparison scope, selected/rejected decisions, background asset
IDs and authorization state, music metadata, provider requests/tokens, render time, total elapsed
time, retries and recovery outcome. Owner decisions must be recorded only when the owner actually
makes them. Do not count generated previews as accepted content.

| Period | Validation focus | Required record |
| --- | --- | --- |
| Days 1–2 | Baseline fresh generation and recovery | Two fresh outputs/day; record starting state, stage timing, provider use, language and concept repetitions. |
| Days 3–7 | Routine stability and diversity | Continue the two/day target; review repeated concepts, language/category balance, owner acceptance, rejection reasons and candidate revisions. |
| Days 8–14 | Reliability and operational decision | Continue unchanged; record scheduled/manual distinction, failure recovery, eligibility, storage and whether the output pool is useful enough to continue. |

## Gates and stop conditions

- Do not count offline saved-candidate evaluation as a fresh daily Reel.
- Keep recurring scheduling disabled during initial observation; use owner-invoked fresh sessions or
  individually authorized one-time tests. Do not change Windows power settings.
- Do not export or publish unless every background is individually accepted, source and applicable
  third-party permissions are verified, and the backend reports production eligibility.
- Keep every MP4 silent. Music entries are metadata suggestions; verify availability and rights in
  the owner's account before any later authorized production use.
- Stop on exhausted provider budget, repeated provider failure, unexplained failed-stage recovery,
  changed content-script validation, repeated concepts, missing provenance or a rights uncertainty.
  Preserve records and resume only through the existing session mechanism.
- Report provider requests and token usage from the local ledger; do not estimate Google account
  quotas or imply that current popularity is known.

## End-of-pilot decision

After day 14, compare actual fresh candidate quality, acceptance/rejection, concept diversity, run
time, provider consumption, background eligibility and recovery evidence. Report engineering status
separately from operational readiness. A successful observation period does not automatically clear
rights or authorize posting. Owner review and an explicit next-phase instruction remain required.
