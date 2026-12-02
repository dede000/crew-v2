"""Allocating stock to orders and ordering the pick list."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import datetime

from depot.orders import Order, Status
from depot.stock import Stock


class Unavailable(LookupError):
    pass


@dataclass(frozen=True)
class Pick:
    sku: str
    location: str
    quantity: int


def location_key(location: str) -> tuple[str, int, int]:
    """'B-07-2' is aisle B, bay 7, shelf 2."""
    aisle, bay, shelf = location.split("-")
    return aisle, int(bay), int(shelf)


def allocate(stock: Stock, order: Order, at: datetime) -> list[Pick]:
    """Take the order's stock, oldest lots first, and return the picks in walking order.

    Nothing is taken unless every line can be filled.
    """
    needed: Counter[str] = Counter()
    for line in order.lines:
        needed[line.sku] += line.quantity
    short = sorted(sku for sku, n in needed.items() if stock.on_hand(sku) < n)
    if short:
        raise Unavailable(", ".join(short))
    picks: list[Pick] = []
    for sku, need in needed.items():
        for lot in stock.lots(sku):
            take = min(need, lot.quantity)
            stock.take(lot, take, at)
            picks.append(Pick(sku, lot.location, take))
            need -= take
            if need == 0:
                break
    order.move(Status.ALLOCATED, at)
    return sorted(picks, key=lambda p: location_key(p.location))
