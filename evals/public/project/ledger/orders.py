"""Placing and cancelling orders."""

from __future__ import annotations

from datetime import date

from ledger.cart import Cart
from ledger.inventory import Inventory
from ledger.storage import Order


def place(cart: Cart, number: str, customer: str, today: date) -> Order:
    if not cart.lines:
        raise ValueError("the cart is empty")
    total = cart.subtotal() - cart.discount()
    for sku, line in cart.lines.items():
        cart.inventory.ship(sku, line.quantity)
    return {
        "number": number,
        "customer": customer,
        "date": today.isoformat(),
        "currency": cart.currency,
        "paid_cents": total.cents,
        "items": {sku: line.quantity for sku, line in cart.lines.items()},
        "status": "placed",
    }


def cancel_reservation(cart: Cart, inventory: Inventory) -> None:
    """Give back everything a cart still holds, for example when it expires."""
    for sku, line in list(cart.lines.items()):
        inventory.release(sku, line.quantity)
        del cart.lines[sku]
