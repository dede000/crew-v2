"""A cart reserves stock as items are added and releases it as they go."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ledger.catalog import Catalog, Product
from ledger.discounts import Coupon, check, discount
from ledger.inventory import Inventory
from ledger.money import Money


@dataclass
class Line:
    product: Product
    quantity: int

    @property
    def total(self) -> Money:
        return self.product.price.times(self.quantity)


class Cart:
    MAX_QUANTITY = 99

    def __init__(self, catalog: Catalog, inventory: Inventory, currency: str = "EUR") -> None:
        self.catalog = catalog
        self.inventory = inventory
        self.currency = currency
        self.lines: dict[str, Line] = {}
        self.coupon: Coupon | None = None

    def add(self, sku: str, quantity: int = 1) -> None:
        if not 1 <= quantity <= self.MAX_QUANTITY:
            raise ValueError(f"quantity must be 1 to {self.MAX_QUANTITY}")
        product = self.catalog.get(sku)
        current = self.lines[sku].quantity if sku in self.lines else 0
        if current + quantity > self.MAX_QUANTITY:
            raise ValueError("too many of one item")
        self.inventory.reserve(sku, quantity)
        self.lines[sku] = Line(product, current + quantity)

    def remove(self, sku: str, quantity: int | None = None) -> None:
        line = self.lines[sku]
        quantity = line.quantity if quantity is None else quantity
        if not 1 <= quantity <= line.quantity:
            raise ValueError("cannot remove that many")
        self.inventory.release(sku, quantity)
        if quantity == line.quantity:
            del self.lines[sku]
        else:
            line.quantity -= quantity

    def subtotal(self) -> Money:
        total = Money(0, self.currency)
        for line in self.lines.values():
            total = total + line.total
        return total

    def apply_coupon(self, coupon: Coupon, today: date, uses: int) -> None:
        check(coupon, self.subtotal(), today, uses)
        self.coupon = coupon

    def discount(self) -> Money:
        if self.coupon is None:
            return Money(0, self.currency)
        return discount(self.coupon, self.subtotal())
