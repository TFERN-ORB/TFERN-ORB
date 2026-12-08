"""UK-time guards. GitHub cron is UTC, so workflows fire at both candidate UTC hours and
this decides which one is the real 18:00 / Friday 12:00 London (spec §2)."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
DAILY_HOUR = 18
DIGEST_HOUR = 12
FRIDAY = 4


def london_now(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(LONDON)


def is_daily_slot(now: datetime | None = None) -> bool:
    return london_now(now).hour == DAILY_HOUR


def is_digest_slot(now: datetime | None = None) -> bool:
    ln = london_now(now)
    return ln.weekday() == FRIDAY and ln.hour == DIGEST_HOUR


def same_london_day(a: datetime, b: datetime) -> bool:
    return london_now(a).date() == london_now(b).date()
