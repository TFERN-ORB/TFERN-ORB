"""UK-time guards. GitHub cron is UTC, so workflows fire at both candidate UTC hours and
this decides which one is the real 07:00 daily / Tuesday 08:00 digest in London (SPEC.md §2)."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

LONDON = ZoneInfo("Europe/London")
DAILY_HOUR = 7          # collect + instant alerts, before the digest on Tuesdays
DIGEST_HOUR = 8         # Tom, 2026-12-11: Tuesday 08:00 London
TUESDAY = 1


def london_now(now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(LONDON)


def is_daily_slot(now: datetime | None = None) -> bool:
    return london_now(now).hour == DAILY_HOUR


def is_digest_slot(now: datetime | None = None) -> bool:
    ln = london_now(now)
    return ln.weekday() == TUESDAY and ln.hour == DIGEST_HOUR


def same_london_day(a: datetime, b: datetime) -> bool:
    return london_now(a).date() == london_now(b).date()
