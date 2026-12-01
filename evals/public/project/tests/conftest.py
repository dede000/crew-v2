from __future__ import annotations

import pytest

from ledger.catalog import Catalog, Product
from ledger.inventory import Inventory
from ledger.money import Money


@pytest.fixture
def catalog() -> Catalog:
    return Catalog(
        [
            Product("TEA", "Green tea", Money(450)),
            Product("MUG", "Mug", Money(1200)),
            Product("BOOK", "Tea book", Money(2000), tax_class="reduced"),
        ]
    )


@pytest.fixture
def inventory() -> Inventory:
    stock = Inventory()
    for sku in ("TEA", "MUG", "BOOK"):
        stock.receive(sku, 10)
    return stock
