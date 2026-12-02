"""Orders and their life cycle."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from depot.money import Money, total


class Status(StrEnum):
    NEW = "new"
    ALLOCATED = "allocated"
    SHIPPED = "shipped"
    CANCELLED = "cancelled"


TRANSITIONS: dict[Status, set[Status]] = {
    Status.NEW: {Status.ALLOCATED, Status.CANCELLED},
    Status.ALLOCATED: {Status.SHIPPED, Status.CANCELLED},
    Status.SHIPPED: set(),
    Status.CANCELLED: set(),
}


class InvalidTransition(ValueError):
    pass


class UnknownOrder(KeyError):
    pass


@dataclass
class Line:
    sku: str
    quantity: int
    unit_price: Money


@dataclass
class Order:
    id: str
    customer: str
    lines: list[Line]
    created: datetime
    status: Status = Status.NEW
    zone: int = 1  # shipping zone, 1 (local) to 6 (remote)
    notes: str = ""
    history: list[tuple[Status, datetime]] = field(default_factory=lambda: list[tuple[Status, datetime]]())

    @property
    def total(self) -> Money:
        return total([line.unit_price.times(line.quantity) for line in self.lines])

    def move(self, to: Status, at: datetime) -> None:
        if to not in TRANSITIONS[self.status]:
            raise InvalidTransition(f"{self.status} to {to}")
        self.status = to
        self.history.append((to, at))


class OrderBook:
    def __init__(self) -> None:
        self._orders: dict[str, Order] = {}

    def add(self, order: Order) -> None:
        if order.id in self._orders:
            raise ValueError(f"duplicate order {order.id}")
        self._orders[order.id] = order

    def get(self, order_id: str) -> Order:
        try:
            return self._orders[order_id]
        except KeyError:
            raise UnknownOrder(order_id) from None

    def list(self, include_cancelled: bool = False) -> list[Order]:
        """Orders by creation time; cancelled ones only when asked for."""
        found = [
            o for o in self._orders.values() if include_cancelled or o.status != Status.CANCELLED
        ]
        return sorted(found, key=lambda o: o.created)
