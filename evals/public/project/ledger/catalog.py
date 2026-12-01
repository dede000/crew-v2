"""Products and the catalog."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ledger.money import Money


class UnknownProduct(KeyError):
    pass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: Money
    tax_class: str = "standard"


class Catalog:
    def __init__(self, products: Iterable[Product] = ()) -> None:
        self._by_sku: dict[str, Product] = {}
        for product in products:
            self.add(product)

    def add(self, product: Product) -> None:
        if product.sku in self._by_sku:
            raise ValueError(f"duplicate sku {product.sku}")
        self._by_sku[product.sku] = product

    def get(self, sku: str) -> Product:
        try:
            return self._by_sku[sku]
        except KeyError:
            raise UnknownProduct(sku) from None

    def search(self, text: str) -> list[Product]:
        needle = text.casefold()
        found = [p for p in self._by_sku.values() if needle in p.name.casefold()]
        return sorted(found, key=lambda p: p.name)
