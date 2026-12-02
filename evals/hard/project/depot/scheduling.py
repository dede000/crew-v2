"""Dispatch and delivery days, in the warehouse's own calendar."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from depot.clock import local
from depot.config import Settings


def is_business_day(day: date, holidays: tuple[date, ...]) -> bool:
    return day.weekday() < 5 and day not in holidays


def next_business_day(day: date, holidays: tuple[date, ...]) -> date:
    day += timedelta(days=1)
    while not is_business_day(day, holidays):
        day += timedelta(days=1)
    return day


def dispatch_day(now: datetime, settings: Settings) -> date:
    """The day an order placed at now leaves the warehouse."""
    here = local(now, settings.warehouse_tz)
    day = here.date()
    if here.hour >= settings.cutoff_hour or not is_business_day(day, settings.holidays):
        day = next_business_day(day, settings.holidays)
    return day


def add_business_days(day: date, n: int, holidays: tuple[date, ...]) -> date:
    for _ in range(n):
        day = next_business_day(day, holidays)
    return day


def delivery_day(now: datetime, eta_days: int, settings: Settings) -> date:
    return add_business_days(dispatch_day(now, settings), eta_days, settings.holidays)
