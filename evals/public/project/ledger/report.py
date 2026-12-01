"""Reports over stored orders."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import date
from typing import TypeVar

from ledger.storage import Order

T = TypeVar("T")


def daily_totals(orders: list[Order], day: date) -> dict[str, int]:
    """Paid cents per currency for the orders placed on day."""
    totals: dict[str, int] = {}
    for order in orders:
        if order["date"] == day.isoformat():
            totals[order["currency"]] = totals.get(order["currency"], 0) + order["paid_cents"]
    return totals


def top_products(orders: list[Order], n: int) -> list[tuple[str, int]]:
    """The n best-selling SKUs by quantity, most sold first."""
    counts: Counter[str] = Counter()
    for order in orders:
        counts.update(order["items"])
    return sorted(counts.items(), key=lambda item: -item[1])[:n]


def paginate(items: Sequence[T], page: int, per_page: int) -> list[T]:
    """Page numbers start at 1."""
    if page < 1 or per_page < 1:
        raise ValueError("page and per_page start at 1")
    start = (page - 1) * per_page
    return list(items[start : start + per_page])
