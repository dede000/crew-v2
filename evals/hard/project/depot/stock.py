"""Stock on hand, held in lots: a quantity of one sku at one location.

Every change to stock is published on the event bus, where the audit log and
the replenishment planner listen.
"""

from __future__ import annotations

from bisect import insort
from dataclasses import dataclass
from datetime import datetime

from depot.events import Event, EventBus


class StockError(ValueError):
    pass


@dataclass
class Lot:
    sku: str
    location: str
    quantity: int
    received: datetime


class Stock:
    def __init__(self, bus: EventBus | None = None) -> None:
        self._lots: list[Lot] = []  # kept in order of receipt
        self._bus = bus

    def receive(self, sku: str, location: str, quantity: int, received: datetime) -> Lot:
        if quantity <= 0:
            raise StockError("receive a positive quantity")
        lot = Lot(sku, location, quantity, received)
        insort(self._lots, lot, key=lambda x: x.received)
        self._emit("stock.received", lot, quantity, received)
        return lot

    def lots(self, sku: str) -> list[Lot]:
        """The lots holding sku, oldest first."""
        return [lot for lot in self._lots if lot.sku == sku and lot.quantity > 0]

    def on_hand(self, sku: str) -> int:
        return sum(lot.quantity for lot in self.lots(sku))

    def at(self, location: str) -> list[Lot]:
        return [lot for lot in self._lots if lot.location == location and lot.quantity > 0]

    def take(self, lot: Lot, quantity: int, at: datetime) -> None:
        if not 0 < quantity <= lot.quantity:
            raise StockError(f"cannot take {quantity} from a lot of {lot.quantity}")
        lot.quantity -= quantity
        self._emit("stock.taken", lot, quantity, at)

    def _emit(self, kind: str, lot: Lot, quantity: int, at: datetime) -> None:
        if self._bus is not None:
            data = {"sku": lot.sku, "location": lot.location, "quantity": quantity}
            self._bus.publish(Event(kind, at, data))
