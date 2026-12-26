"""Validated local scheduling configuration and occurrence calculations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_WINDOWS_SAFE_ZONES = {
    "Asia/Kolkata": timezone(timedelta(hours=5, minutes=30), "IST"),
    "UTC": UTC,
}


def timezone_for(name: str):
    """Resolve the supported stable zones without requiring tzdata on Windows."""
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        zone = _WINDOWS_SAFE_ZONES.get(name)
        if zone is None:
            raise ValueError("Select a supported IANA time zone.") from None
        return zone


@dataclass(frozen=True)
class ScheduleConfig:
    enabled: bool = False
    daily_time: str | None = None
    timezone: str = "Asia/Kolkata"
    quantity: int = 2
    mode: str = "evaluation"
    saved_candidate_test: bool = False
    preferences: dict[str, str] = field(default_factory=dict)
    missed_policy: str = "recover_latest"
    retry_limit: int = 2
    retry_cooldown_minutes: int = 15

    def validated(self) -> ScheduleConfig:
        timezone_for(self.timezone)
        if self.daily_time is not None:
            try:
                parsed = time.fromisoformat(self.daily_time)
            except ValueError as exc:
                raise ValueError("Daily time must use 24-hour HH:MM format.") from exc
            if parsed.second or parsed.microsecond or parsed.tzinfo:
                raise ValueError("Daily time must use 24-hour HH:MM format.")
        if self.enabled and self.daily_time is None:
            raise ValueError("Choose a daily time before enabling the schedule.")
        if isinstance(self.quantity, bool) or self.quantity not in (1, 2):
            raise ValueError("Daily quantity must be one or two Reels.")
        if self.mode not in {"evaluation", "production"}:
            raise ValueError("Generation mode must be evaluation or production.")
        if self.saved_candidate_test and self.mode != "evaluation":
            raise ValueError("Saved-candidate test mode is evaluation-only.")
        if self.missed_policy not in {"recover_latest", "skip"}:
            raise ValueError("Missed-run policy must be recover_latest or skip.")
        if isinstance(self.retry_limit, bool) or not 0 <= self.retry_limit <= 2:
            raise ValueError("Retry limit must be between zero and two.")
        if (
            isinstance(self.retry_cooldown_minutes, bool)
            or not 5 <= self.retry_cooldown_minutes <= 60
        ):
            raise ValueError("Retry cooldown must be between five and 60 minutes.")
        preferences = {} if self.preferences is None else self.preferences
        if not isinstance(preferences, dict) or len(preferences) > 5:
            raise ValueError("Schedule preferences are invalid.")
        return self

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> ScheduleConfig:
        preferences = value.get("preferences", {})
        if preferences is None:
            preferences = {}
        if not isinstance(preferences, dict) or not all(
            isinstance(key, str) and isinstance(item, str) for key, item in preferences.items()
        ):
            raise ValueError("Schedule preferences are invalid.")
        config = cls(
            enabled=value.get("enabled", False) is True,
            daily_time=value.get("daily_time")
            if isinstance(value.get("daily_time"), str)
            else None,
            timezone=str(value.get("timezone", "Asia/Kolkata")),
            quantity=value.get("quantity", 2),  # type: ignore[arg-type]
            mode=str(value.get("mode", "evaluation")),
            saved_candidate_test=value.get("saved_candidate_test", False) is True,
            preferences=preferences,
            missed_policy=str(value.get("missed_policy", "recover_latest")),
            retry_limit=value.get("retry_limit", 2),  # type: ignore[arg-type]
            retry_cooldown_minutes=value.get("retry_cooldown_minutes", 15),  # type: ignore[arg-type]
        )
        return config.validated()


def latest_due_occurrence(
    now: datetime, config: ScheduleConfig
) -> tuple[str, datetime, datetime] | None:
    """Return the latest due daily identity and its local/UTC scheduled instants."""
    config.validated()
    if not config.daily_time:
        return None
    if now.tzinfo is None:
        raise ValueError("Scheduler clock must be timezone-aware.")
    zone = timezone_for(config.timezone)
    local_now = now.astimezone(zone)
    hour, minute = (int(part) for part in config.daily_time.split(":"))
    local_due = datetime.combine(local_now.date(), time(hour, minute), tzinfo=zone)
    if local_now < local_due:
        local_due -= timedelta(days=1)
    due_utc = local_due.astimezone(UTC)
    return local_due.date().isoformat(), local_due, due_utc


def occurrence_key(local_date: date) -> str:
    return f"daily:{local_date.isoformat()}"
