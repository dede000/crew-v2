"""The customer's order page."""

from __future__ import annotations

import html

from ledger.refunds import NotAllowed, User
from ledger.storage import Order


def order_for(user: User, orders: list[Order], number: str) -> Order:
    for order in orders:
        if order["number"] == number:
            if order["customer"] != user.name and "support" not in user.roles:
                raise NotAllowed(f"{user.name} may not see order {number}")
            return order
    raise KeyError(number)


def render_order(order: Order) -> str:
    rows = "".join(
        f"<tr><td>{html.escape(sku)}</td><td>{quantity}</td></tr>"
        for sku, quantity in order["items"].items()
    )
    return (
        f"<h1>Order {html.escape(order['number'])}</h1>"
        f"<p>Status: {html.escape(order['status'])}</p>"
        f"<table>{rows}</table>"
    )
