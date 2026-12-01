"""Invoices: per-line net and tax, with the cart's discount spread over the lines."""

from __future__ import annotations

from dataclasses import dataclass

from ledger.cart import Cart
from ledger.money import Money
from ledger.tax import tax


@dataclass(frozen=True)
class InvoiceLine:
    sku: str
    name: str
    quantity: int
    net: Money
    tax: Money


@dataclass(frozen=True)
class Invoice:
    number: str
    country: str
    lines: tuple[InvoiceLine, ...]
    currency: str = "EUR"

    @property
    def net(self) -> Money:
        total = Money(0, self.currency)
        for line in self.lines:
            total = total + line.net
        return total

    @property
    def tax(self) -> Money:
        total = Money(0, self.currency)
        for line in self.lines:
            total = total + line.tax
        return total

    @property
    def gross(self) -> Money:
        return self.net + self.tax


def build_invoice(cart: Cart, number: str, country: str) -> Invoice:
    """Each line carries its share of the discount; the last line takes the remainder,
    so the lines' net always adds up to the cart's subtotal minus the discount."""
    subtotal = cart.subtotal()
    remaining = cart.discount()
    items = list(cart.lines.values())
    lines: list[InvoiceLine] = []
    for index, line in enumerate(items):
        gross = line.total
        if index == len(items) - 1:
            share = remaining
        else:
            share = Money(cart.discount().cents * gross.cents // subtotal.cents, cart.currency)
        remaining = remaining - share
        net = gross - share
        lines.append(
            InvoiceLine(
                sku=line.product.sku,
                name=line.product.name,
                quantity=line.quantity,
                net=net,
                tax=tax(net, country, line.product.tax_class),
            )
        )
    return Invoice(number, country, tuple(lines), cart.currency)
