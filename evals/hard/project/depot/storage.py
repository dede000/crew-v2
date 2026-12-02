"""Orders on disk as one JSON file, written atomically."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from depot.orders import Order
from depot.serializers import order_from_dict, order_to_dict


class JsonStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def save_orders(self, orders: list[Order]) -> None:
        data = [order_to_dict(o) for o in orders]
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".orders-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, self.path)

    def load_orders(self) -> list[Order]:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        return [order_from_dict(d) for d in json.loads(text)]
