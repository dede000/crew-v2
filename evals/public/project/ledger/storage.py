"""The orders file: a JSON list, replaced atomically on every write."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

Order = dict[str, Any]


def load_orders(path: Path) -> list[Order]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, list):
        raise ValueError("the orders file must hold a list")
    return data


def save_orders(path: Path, orders: list[Order]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(orders, handle, indent=2)
    os.replace(temporary, path)
