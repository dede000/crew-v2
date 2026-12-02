"""Time. Every timestamp in depot is an aware datetime in UTC.

Code that decides something by the warehouse's own clock (a cutoff hour, a
business day) converts with local() or local_day() first.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A clock for tests: it moves only when told to."""

    def __init__(self, at: datetime) -> None:
        if at.tzinfo is None:
            raise ValueError("FixedClock needs an aware datetime")
        self._at = at.astimezone(UTC)

    def now(self) -> datetime:
        return self._at

    def advance(self, **delta: float) -> None:
        self._at += timedelta(**delta)


def local(ts: datetime, tz: str) -> datetime:
    """ts in the named time zone."""
    return ts.astimezone(ZoneInfo(tz))


def local_day(ts: datetime, tz: str) -> date:
    return local(ts, tz).date()
