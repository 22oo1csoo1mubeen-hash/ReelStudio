"""User-scoped Windows Task Scheduler adapter with exact ReelStudio task names."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from reelstudio.scheduling.models import ScheduleConfig

TASK_NAME = "ReelStudio-DailyGeneration"
TEST_TASK_PREFIX = "ReelStudio-Phase21-Test-"
_WINDOWS_TIMEZONES = {"Asia/Kolkata": "India Standard Time", "UTC": "UTC"}


class TaskSchedulerError(RuntimeError):
    """A safe, actionable Task Scheduler operation failure."""


class WindowsTaskScheduler:
    def _powershell(self, script: str, *, timeout: int = 20) -> str:
        if os.name != "nt":
            raise TaskSchedulerError("Windows Task Scheduler is available only on Windows.")
        executable = shutil.which("powershell.exe")
        if not executable:
            raise TaskSchedulerError("Windows PowerShell could not be found.")
        try:
            result = subprocess.run(
                [executable, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise TaskSchedulerError("Task Scheduler command could not complete.") from exc
        if result.returncode:
            message = result.stderr.strip().splitlines()
            safe = message[-1][:300] if message else "Windows rejected the task operation."
            raise TaskSchedulerError(safe)
        return result.stdout.strip()

    def status(self) -> dict[str, object]:
        script = r"""
$task = Get-ScheduledTask -TaskName 'ReelStudio-DailyGeneration' -ErrorAction SilentlyContinue
if ($null -eq $task) {
  @{
    registered = $false
    enabled = $false
    state = 'not_registered'
    next_run = $null
    last_run = $null
    last_result = $null
  } | ConvertTo-Json -Compress
} else {
  $info = Get-ScheduledTaskInfo -InputObject $task
  $trigger = $task.Triggers | Select-Object -First 1
  $nextRun = $null
  $lastRun = $null
  if ($info.NextRunTime.Year -gt 2000) { $nextRun = $info.NextRunTime.ToString('o') }
  if ($info.LastRunTime.Year -gt 2000) { $lastRun = $info.LastRunTime.ToString('o') }
  @{
    registered = $true
    enabled = ($task.State -ne 'Disabled')
    state = [string]$task.State
    next_run = $nextRun
    last_run = $lastRun
    last_result = $info.LastTaskResult
    start_boundary = $trigger.StartBoundary
  } | ConvertTo-Json -Compress
}
"""
        try:
            value = json.loads(self._powershell(script))
        except json.JSONDecodeError as exc:
            raise TaskSchedulerError("Task Scheduler returned an unreadable status.") from exc
        if not isinstance(value, dict):
            raise TaskSchedulerError("Task Scheduler returned an unreadable status.")
        return value

    def register_daily(self, config: ScheduleConfig, root: Path) -> dict[str, object]:
        config.validated()
        if not config.enabled or not config.daily_time:
            raise TaskSchedulerError("A daily time and explicit enabled setting are required.")
        expected_zone = _WINDOWS_TIMEZONES.get(config.timezone)
        if expected_zone is None:
            raise TaskSchedulerError(
                "Windows task registration currently supports Asia/Kolkata or UTC time zones."
            )
        executable = root / ".venv" / "Scripts" / "reel.exe"
        if not executable.is_file():
            raise TaskSchedulerError("The project virtual-environment reel.exe was not found.")
        script = f"""
$ErrorActionPreference = 'Stop'
$zone = (Get-TimeZone).Id
if ($zone -ne {_ps(expected_zone)}) {{
  throw 'Windows time zone does not match the selected schedule time zone.'
}}
$actionOptions = @{{
  Execute = {_ps(str(executable))}
  Argument = 'schedule run --trigger scheduled'
  WorkingDirectory = {_ps(str(root))}
}}
$action = New-ScheduledTaskAction @actionOptions
$format = 'HH:mm'
$culture = [Globalization.CultureInfo]::InvariantCulture
$at = [DateTime]::ParseExact({_ps(config.daily_time)}, $format, $culture)
$trigger = New-ScheduledTaskTrigger -Daily -At $at
$principalOptions = @{{ UserId = $env:USERNAME; LogonType = 'Interactive'; RunLevel = 'Limited' }}
$principal = New-ScheduledTaskPrincipal @principalOptions
$settingsOptions = @{{
  StartWhenAvailable = $true
  MultipleInstances = 'IgnoreNew'
  ExecutionTimeLimit = (New-TimeSpan -Hours 3)
  WakeToRun = $false
}}
$settings = New-ScheduledTaskSettingsSet @settingsOptions
$registerOptions = @{{
  TaskName = {_ps(TASK_NAME)}
  Action = $action
  Trigger = $trigger
  Principal = $principal
  Settings = $settings
  Force = $true
}}
Register-ScheduledTask @registerOptions | Out-Null
$task = Get-ScheduledTask -TaskName {_ps(TASK_NAME)}
$taskInfo = Get-ScheduledTaskInfo -InputObject $task
@{{
  registered = $true
  enabled = ($task.State -ne 'Disabled')
  state = [string]$task.State
  next_run = $taskInfo.NextRunTime.ToString('o')
}} | ConvertTo-Json -Compress
"""
        try:
            value = json.loads(self._powershell(script))
        except json.JSONDecodeError as exc:
            raise TaskSchedulerError("Task registration returned an unreadable status.") from exc
        return value

    def disable(self) -> dict[str, object]:
        self._powershell(
            f"$ErrorActionPreference='Stop'; Disable-ScheduledTask "
            f"-TaskName {_ps(TASK_NAME)} | Out-Null"
        )
        return self.status()

    def enable(self) -> dict[str, object]:
        self._powershell(
            f"$ErrorActionPreference='Stop'; Enable-ScheduledTask "
            f"-TaskName {_ps(TASK_NAME)} | Out-Null"
        )
        return self.status()

    def remove(self) -> dict[str, object]:
        self._powershell(
            f"Unregister-ScheduledTask -TaskName {_ps(TASK_NAME)} "
            "-Confirm:$false -ErrorAction SilentlyContinue"
        )
        return self.status()

    def register_test(
        self, root: Path, task_name: str, command_args: str, delay_minutes: int
    ) -> None:
        if not task_name.startswith(TEST_TASK_PREFIX) or not task_name.replace("-", "").isalnum():
            raise TaskSchedulerError("Test task name is not a ReelStudio Phase 21 test task.")
        if not 1 <= delay_minutes <= 10:
            raise TaskSchedulerError("One-time test delay must be between one and ten minutes.")
        executable = root / ".venv" / "Scripts" / "reel.exe"
        if not executable.is_file():
            raise TaskSchedulerError("The project virtual-environment reel.exe was not found.")
        script = f"""
$ErrorActionPreference = 'Stop'
$actionOptions = @{{
  Execute = {_ps(str(executable))}
  Argument = {_ps(command_args)}
  WorkingDirectory = {_ps(str(root))}
}}
$action = New-ScheduledTaskAction @actionOptions
$at = (Get-Date).AddMinutes({delay_minutes})
$trigger = New-ScheduledTaskTrigger -Once -At $at
$principalOptions = @{{ UserId = $env:USERNAME; LogonType = 'Interactive'; RunLevel = 'Limited' }}
$principal = New-ScheduledTaskPrincipal @principalOptions
$settingsOptions = @{{
  StartWhenAvailable = $true
  MultipleInstances = 'IgnoreNew'
  ExecutionTimeLimit = (New-TimeSpan -Hours 1)
  AllowStartIfOnBatteries = $true
  DontStopIfGoingOnBatteries = $true
  WakeToRun = $false
}}
$settings = New-ScheduledTaskSettingsSet @settingsOptions
$registerOptions = @{{
  TaskName = {_ps(task_name)}
  Action = $action
  Trigger = $trigger
  Principal = $principal
  Settings = $settings
  Force = $true
}}
Register-ScheduledTask @registerOptions | Out-Null
@{{ registered = $true; task_name = {_ps(task_name)}; scheduled_for = $at.ToString('o') }} |
  ConvertTo-Json -Compress
"""
        self._powershell(script)

    def remove_test(self, task_name: str) -> None:
        if not task_name.startswith(TEST_TASK_PREFIX) or not task_name.replace("-", "").isalnum():
            raise TaskSchedulerError(
                "Refusing to remove a task that is not a ReelStudio Phase 21 test task."
            )
        self._powershell(
            f"Unregister-ScheduledTask -TaskName {_ps(task_name)} "
            "-Confirm:$false -ErrorAction SilentlyContinue"
        )


def _ps(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
