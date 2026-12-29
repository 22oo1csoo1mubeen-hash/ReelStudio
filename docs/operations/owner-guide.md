# ReelStudio owner usage guide

## Start and stop

From PowerShell, run:

```powershell
Set-Location C:\ReelStudio
.\scripts\Start-ReelStudio.ps1
```

The script opens the local UI at `http://127.0.0.1:8765/`. Keep that PowerShell window open;
press **Ctrl+C** to stop the server. If another process already uses port 8765, stop that app or
run `Set-Location C:\ReelStudio; .\.venv\Scripts\reel.exe ui --port 8766` from PowerShell.
The loopback UI is local to this device; it is not hosted publicly.

If the frontend has not been built on this checkout, build it once before starting the script:

```powershell
Set-Location C:\ReelStudio\web
npm ci
npm run build
Set-Location C:\ReelStudio
```

## Daily review

1. Keep **Offline evaluation with saved candidates** off for a normal fresh generation. Choose
   Automatic or set language/category/format/tone/background in Custom mode, then generate one or
   two Reels. ReelStudio does not enforce a daily request or token cap; Gemini Free Tier limits
   and temporary provider availability still apply.
2. Watch the persisted stage status. Reopen or refresh the page to read the same saved session.
   The generation screen tracks local request and token usage but does not impose a daily ReelStudio cap. Google
   Free Tier limits still apply and are not queried by this screen. A single run may issue several Gemini requests.
   The budget card distinguishes reported successful usage from estimated tokens held for failed calls; a held HTTP
   503 estimate is not proof that Gemini consumed it. HTTP 503 means temporary service unavailability, not a confirmed
   daily quota limit. ReelStudio waits through its backoff and automatically resumes saved work up to three times;
   completed language batches are reused. If a run is already saved as failed during cooldown, Resume can be clicked
   immediately and ReelStudio waits before contacting Gemini. A persistent outage or a provider HTTP 429 may still
   require additional time and another resume.
3. Play each 9:16 silent preview. Read the text and inspect background, typography, emotional fit,
   music identity, source, license, rights, warnings, and production eligibility.
4. Approve or reject. This is creative feedback only. It does not authorize a background, establish
   music rights, mark the Reel published, or make an evaluation package production-eligible.
5. Open **Optional detailed feedback** to rate only the parts you want. Empty fields are skipped.
   A favorite is an abstract preference signal, not permission to reuse the saved text or image.
6. Regeneration controls report when a component is gated. Music-only regeneration uses the local
   catalog and reuses the silent render. A recorded request does not mean a blocked component was
   regenerated.
7. Use **Details and provenance** and **Review this asset** for an individual background. Confirm
   applicable source, license, modification permission, third-party rights, and intended use before
   any acceptance. Do not use blanket acceptance.

## Preferences and learning

Settings shows explicit language/category defaults separately from learned preference evidence.
Turn **Use feedback to gently personalize future runs** off to pause the effect without deleting
ratings. **Reset learned preferences** asks for confirmation and removes prior owner feedback from
learning while preserving the history. A new feedback version on a candidate revision replaces the
previous version for learning, with its lineage retained.

To import Phase 23 ratings, open the private Phase 23 gallery, use **Export saved owner ratings**,
then choose that JSON file under **Import Phase 23 ratings** in ReelStudio Settings. Import is local
and idempotent. Each record must match the exact candidate *and* revision still present in saved
packages. A mismatch is refused; no rating is guessed or reassigned.

Preference evidence is deliberately conservative. Two matching ratings are required for most
traits; three are required for a font-family choice. Explicit run choices, originality checks,
technical quality, rights, and production rules take precedence. If there are no ratings, the UI
shows that it is awaiting owner feedback.

## Export, music, and publication

Export only when the package itself passes backend production gates. Evaluation download is
watermarked/labeled evaluation-only as appropriate; production export remains blocked for
unauthorized assets. Recommended music is metadata only: no song audio is embedded. Verify the
track inside Instagram for the owner account/region and intended use, then add it manually. ReelStudio
does not publish, schedule, or mark a Reel published automatically.

## Scheduling, budget, and troubleshooting

Recurring Windows generation remains disabled. Settings reflects the real Task Scheduler state.
Do not enable it unless you intentionally configure and confirm the schedule; an offline/failed
provider run is not evidence of a successful daily creative run. See [Automatic scheduling](scheduling.md).

Provider usage and token reservations are tracked in the local ledger without daily ReelStudio request or token caps.
The generation screen and `reel reliability health` read this ledger. Successful calls use reported tokens when
available. Failed or unknown calls keep estimates and output reservations, so a decrease does not prove Gemini
consumed or billed that amount. The ledger rolls over at midnight Pacific. This panel does not query Google's account
quota, and exact account RPM/TPM/RPD can differ. HTTP 429 means Gemini rejected a request; HTTP 503 means temporary
service unavailability. ReelStudio automatically resumes after repeated 503 responses up to three times. Longer
provider outages and quota exhaustion remain external constraints; do not enable paid billing.
Keep `.env.local` private.

For media-tool issues, use the existing FFmpeg/FFprobe installation and expose its `bin` folder to
the current PowerShell process through `REELSTUDIO_FFMPEG_BIN`; do not reinstall it unnecessarily.
For recovery, retain the local database and reports, then follow the backup and isolated restore
commands in [Reliability and performance](reliability.md). Back up `.env.local`
separately into a private location; it is not included in the database backup.

## 14-day manual trial

Use the daily checklist in [the trial plan](14-day-trial.md). Keep scheduling off,
review each generated Reel yourself, log component ratings only when useful, and record whether you
would publish after independently checking rights. Do not invent entries for skipped days. At the
end, compare the preference explanations and outputs with your notes; this trial is evidence for
calibration, not an audience-performance experiment.
