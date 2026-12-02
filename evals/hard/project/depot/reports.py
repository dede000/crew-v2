"""Reports for the warehouse office."""

from __future__ import annotations

import csv
import io
from collections import Counter
from datetime import date

from depot.clock import local_day
from depot.money import Money, total
from depot.orders import OrderBook


def revenue(orders: OrderBook) -> Money:
    """What the orders book is worth: every order that is not cancelled."""
    return total([o.total for o in orders.list()])


def created_on(orders: OrderBook, day: date, tz: str) -> Counter[str]:
    """Orders created on day (warehouse time), counted by status."""
    return Counter(
        o.status.value
        for o in orders.list(include_cancelled=True)
        if local_day(o.created, tz) == day
    )


def orders_csv(orders: OrderBook) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["id", "customer", "status", "total"])
    for o in orders.list(include_cancelled=True):
        writer.writerow([o.id, o.customer, o.status.value, str(o.total)])
    return out.getvalue()
