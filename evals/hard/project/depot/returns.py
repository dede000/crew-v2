"""Returns: a customer sends goods back, and approved goods go back into stock."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from depot.money import Money
from depot.orders import Order, Status
from depot.stock import Stock

RETURNS_LOCATION = "R-01-1"


class ReturnStatus(StrEnum):
    REQUESTED = "requested"
    APPROVED = "approved"
    REJECTED = "rejected"


class ReturnError(ValueError):
    pass


@dataclass
class Return:
    order: Order
    sku: str
    quantity: int
    reason: str
    status: ReturnStatus = ReturnStatus.REQUESTED

    @property
    def refund(self) -> Money:
        prices = [l.unit_price for l in self.order.lines if l.sku == self.sku]
        return prices[0].times(self.quantity)


def request_return(order: Order, sku: str, quantity: int, reason: str) -> Return:
    if order.status != Status.SHIPPED:
        raise ReturnError("only shipped orders can be returned")
    bought = sum(l.quantity for l in order.lines if l.sku == sku)
    if not 0 < quantity <= bought:
        raise ReturnError(f"order {order.id} has {bought} of {sku}")
    return Return(order, sku, quantity, reason)


def approve(ret: Return, stock: Stock, at: datetime) -> Money:
    if ret.status != ReturnStatus.REQUESTED:
        raise ReturnError(f"return is {ret.status}")
    ret.status = ReturnStatus.APPROVED
    stock.receive(ret.sku, RETURNS_LOCATION, ret.quantity, at)
    return ret.refund
