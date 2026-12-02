"""Products."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any

from depot.money import Money
from depot.units import Dimensions


class UnknownProduct(KeyError):
    pass


@dataclass(frozen=True)
class Product:
    sku: str
    name: str
    price: Money
    weight_g: int
    dims: Dimensions
    hazmat: bool = False
    active: bool = True


class Catalog:
    def __init__(self) -> None:
        self._products: dict[str, Product] = {}

    def add(self, product: Product) -> None:
        if product.sku in self._products:
            raise ValueError(f"duplicate sku {product.sku}")
        self._products[product.sku] = product

    def get(self, sku: str) -> Product:
        try:
            return self._products[sku]
        except KeyError:
            raise UnknownProduct(sku) from None

    def update(self, sku: str, **changes: Any) -> Product:
        product = replace(self.get(sku), **changes)
        self._products[sku] = product
        return product

    def search(self, text: str) -> list[Product]:
        """Active products whose name or sku contains text, by name."""
        needle = text.casefold()
        found = [
            p
            for p in self._products.values()
            if p.active and (needle in p.name.casefold() or needle in p.sku.casefold())
        ]
        return sorted(found, key=lambda p: p.name.casefold())
