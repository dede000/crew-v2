"""Settings, with defaults, from a mapping such as a parsed TOML file."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import date
from typing import Any


class SettingsError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    warehouse_tz: str = "Europe/Vilnius"
    cutoff_hour: int = 14  # warehouse time: orders after this leave the next business day
    carrier_timeout_s: float = 10.0
    retry_attempts: int = 3
    page_size: int = 50
    max_page_size: int = 200
    holidays: tuple[date, ...] = ()


def load(data: Mapping[str, Any]) -> Settings:
    known = {f.name: f for f in fields(Settings)}
    unknown = sorted(set(data) - set(known))
    if unknown:
        raise SettingsError(f"unknown settings: {', '.join(unknown)}")
    values = dict(data)
    if "holidays" in values:
        values["holidays"] = tuple(date.fromisoformat(str(d)) for d in values["holidays"])
    if not 0 <= int(values.get("cutoff_hour", 14)) <= 23:
        raise SettingsError("cutoff_hour must be 0 to 23")
    return Settings(**values)
