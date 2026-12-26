# Phase 21: Automatic local generation scheduling

## Current status

Phase 21 is completed, technically validated and owner-approved for development. The recurring task
is **disabled** and no daily time has been configured. The one-time saved-candidate evaluation execution completed with
nine saved candidates assessed, two renders and two selections in 38.94 seconds, with zero provider
requests. The matching Task Scheduler action was manually started after its default AC-only policy
prevented its timer from launching on battery; Windows reported `LastTaskResult=0`. A separate
status-only task was then configured to run on battery; its timed trigger fired at 22:19:41 IST,
also with `LastTaskResult=0` and zero missed runs. Both test tasks were removed. Phase 21 remains
committed and pushed as the Phase 21 checkpoint; the recurring schedule remains owner-disabled.

## How it works

The local React settings panel calls the loopback Python API. `ScheduleService` persists settings
and each execution in additive tables inside the existing ignored
`data/intelligence.sqlite3` database. It creates a new pipeline session for a new occurrence, then
uses `PipelineEngine` for generation and the existing creative, background, rendering, quality,
ranking and package stages. It does not create a second generation pipeline.

Windows Task Scheduler runs `.venv\Scripts\reel.exe schedule run --trigger scheduled` from the
project root. It uses the current Windows user with limited privileges and an interactive logon;
the browser and web server do not need to be open, but the Windows user must be signed in. FFmpeg
and FFprobe resolve through the existing media-tool resolver, including the current user's WinGet
FFmpeg package. Provider credentials remain in local configuration and never appear in task
arguments.

The recurring generation task uses `StartWhenAvailable`, `MultipleInstances=IgnoreNew`, and Windows'
default AC-power requirement. It will wait for AC power and can catch up after power returns. The
one-time test-only status command is explicitly allowed on battery because it does no generation or
rendering. Neither task wakes the laptop. The persistent occurrence key
is the configured local calendar date, so repeated Task Scheduler delivery cannot start a second
run for the same scheduled date. A transactional SQLite claim plus a shared pipeline lease also
prevents overlap with UI or CLI generation.

## Configuration and activation

Defaults are disabled, no time selected, `Asia/Kolkata`, two Reels, evaluation mode and fresh
generation. Settings allow one or two Reels, `Asia/Kolkata` or `UTC`, supported pipeline
preferences, a missed-run policy and a bounded retry cooldown. Production mode checks the existing
production preflight and cannot pass without production-authorized backgrounds. The UI asks for
confirmation before registering an enabled task. The API does not persist enabled state unless
Windows confirms registration and enabled status.

Set a time in the existing Settings > Daily automation section, review quantity, zone and mode,
then select Enable and use **Save and register**. Confirm the browser prompt. The browser displays
Task Scheduler registration and the most recent persisted execution, rather than treating saved
preferences as proof of activation. Evaluation scheduling uses fresh generation by default.
Saved-candidate reuse is available only when the explicit offline test checkbox is selected and
the mode remains evaluation.

The owner has not selected a daily time or activated recurring generation. Do not run the following
enable command unless the owner explicitly chooses the time and confirms activation:

```powershell
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe schedule enable --at HH:MM --timezone Asia/Kolkata --quantity 2 --mode evaluation --confirm
```

`HH:MM` is a 24-hour local time. Remove `--confirm` only for dry validation; without it the
service refuses registration. To disable or inspect the exact task:

```powershell
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe schedule status
.\.venv\Scripts\reel.exe schedule disable
```

Disabling preserves execution history. To remove only ReelStudio's named daily task and retain its
ledger, use:

```powershell
.\.venv\Scripts\reel.exe schedule remove-task --confirm
```

Saved packages are linked back to the persistent execution record. The UI labels each output as a
scheduled run, a manual run or an offline evaluation test, while keeping the package's separate
evaluation/production selection status visible.

## Headless runs, test and recovery

The normal scheduled command is safe to invoke without the website:

```powershell
Set-Location C:\ReelStudio
.\.venv\Scripts\reel.exe schedule run --trigger scheduled
```

It exits without generation while the schedule is disabled. When enabled, it requests fresh
content and relies on the existing provider reservation ledgers. It never falls back to old
evaluation candidates. A manual fresh run gets its own identity:

```powershell
.\.venv\Scripts\reel.exe schedule run --trigger manual --occurrence-key manual-review-20261226
```

The controlled offline test registers a one-time task, uses saved candidates explicitly and makes
zero provider requests:

```powershell
.\.venv\Scripts\reel.exe schedule test-task --delay-minutes 2
```

The command prints a unique task name and its exact cleanup command. After verifying the execution
in `schedule status`, remove only that test task using the printed command, or:

```powershell
.\.venv\Scripts\reel.exe schedule remove-test-task ReelStudio-Phase21-Test-<id> --confirm
```

For a timed trigger check without evaluating, rendering or contacting a provider, use
`reel schedule test-task --status-only --delay-minutes 2`. This one-time status task is allowed on
battery; it does not enable or test recurring generation.

Inspect failures with `schedule status`. The UI's Resume / retry action and this command resume the
existing record and pipeline session:

```powershell
.\.venv\Scripts\reel.exe schedule recover
.\.venv\Scripts\reel.exe schedule recover <execution-id>
```

Retries are limited by configuration to at most two retries after the initial attempt, with a
five-to-sixty minute cooldown. Provider-level limits still apply. Budget, missing credential,
provider, rendering and eligibility failures stop or defer the run; they do not enable billing or
relax quality and rights checks. A run blocked by the production preflight remains blocked.

## Sleep, shutdown and missed runs

The laptop cannot run the task while fully powered off. ReelStudio does not change sleep or wake
settings. The daily generation task waits for AC power; testing on 2026-12-26 confirmed that Windows
reports it as Ready but does not launch it on battery. `StartWhenAvailable` asks Windows to start a
delayed task after the computer becomes available, the user signs in and AC power is present. With
`recover_latest`, the command derives one occurrence for the
latest relevant local date; it does not queue one job for every missed day. If an existing
execution/session was interrupted, it reuses the same daily identity and resumes its persisted
pipeline session after the operation lease expires. Duplicate triggers are ignored.

With the `skip` policy, a trigger more than five minutes late is saved as a `missed` execution and
does no pipeline work. Recovery is bounded to a 24-hour catch-up window. Task Scheduler will not
run an interactive-user task while that user is signed out; sign-in may allow its configured
start-when-available behavior to catch up. Network availability is not guaranteed at the scheduled
minute, so normal provider errors and budgets remain authoritative.

## Privacy, cost and known boundaries

Scheduling adds no service, hosting, dependency or billing. It reuses Gemini/Tavily/background
provider caps, provider pacing, pipeline preflight, technical/creative gates, provenance and output
package rules. The scheduler ledger and generated records stay local in the ignored database. No
automatic Instagram publishing or published status is added. Music is still a named recommendation
with no embedded audio; current Instagram availability and use rights remain unverified.

Fresh generation through the normal browser UI has not been independently demonstrated. This
phase's one-time test is an offline saved-candidate test and proves task delivery without proving
fresh creative quality. Evaluation backgrounds remain production-ineligible unless separately
reviewed and authorized. Six-case correction coverage, static-photo frame consistency, research
quality and broad end-to-end creative acceptance remain open for Phase 23. Phase 22 covers wider
reliability/resource optimization; Phase 23 covers comprehensive end-to-end validation; Phase 24
covers feedback-driven improvement.
