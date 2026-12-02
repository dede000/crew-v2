"""Orders to and from plain dicts, for storage and the API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from depot.money import Money
from depot.orders import Line, Order, Status


def money_to_dict(m: Money) -> dict[str, Any]:
    return {"cents": m.cents, "currency": m.currency}


def money_from_dict(d: dict[str, Any]) -> Money:
    return Money(int(d["cents"]), str(d["currency"]))


def order_to_dict(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "customer": order.customer,
        "lines": [
            {"sku": l.sku, "quantity": l.quantity, "unit_price": money_to_dict(l.unit_price)}
            for l in order.lines
        ],
        "created": order.created.isoformat(),
        "status": order.status.value,
        "zone": order.zone,
        "notes": order.notes,
        "history": [[s.value, at.isoformat()] for s, at in order.history],
    }


def line_from_dict(d: dict[str, Any]) -> Line:
    return Line(str(d["sku"]), int(d["quantity"]), money_from_dict(d["unit_price"]))


def order_from_dict(d: dict[str, Any]) -> Order:
    return Order(
        id=str(d["id"]),
        customer=str(d["customer"]),
        lines=[line_from_dict(x) for x in d["lines"]],
        created=datetime.fromisoformat(d["created"]),
        status=Status(d["status"]),
        zone=int(d.get("zone", 1)),
        notes=str(d.get("notes", "")),
        history=[(Status(s), datetime.fromisoformat(at)) for s, at in d.get("history", [])],
    )
