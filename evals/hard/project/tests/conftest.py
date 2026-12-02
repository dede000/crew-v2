from __future__ import annotations

from datetime import UTC, datetime

import pytest

from depot import api  # noqa: F401  registers the routes
from depot.app import App
from depot.catalog import Product
from depot.clock import FixedClock
from depot.money import Money
from depot.orders import Line, Order
from depot.permissions import Role, User
from depot.units import Dimensions

NOW = datetime(2026, 3, 10, 9, 0, tzinfo=UTC)  # a Tuesday


def product(sku: str, grams: int = 500, dims: tuple[int, int, int] = (100, 100, 50), **kw: object) -> Product:
    return Product(sku, kw.pop("name", sku.title()), Money(int(kw.pop("cents", 1000))), grams, Dimensions(*dims), **kw)  # type: ignore[arg-type]


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def app(clock: FixedClock) -> App:
    app = App(clock=clock)
    for p in (
        product("TEA", 250),
        product("MUG", 400, (120, 120, 110)),
        product("KETTLE", 1400, (250, 200, 250), cents=4500),
        product("LAMP", 2200, (300, 300, 450), cents=8900),
        product("BATTERY", 300, hazmat=True, cents=1500),
    ):
        app.catalog.add(p)
    return app


@pytest.fixture
def order() -> Order:
    return Order("o-1", "c-1", [Line("TEA", 2, Money(1000)), Line("MUG", 1, Money(1200))], NOW)


STAFF = User("sam", Role.STAFF)
VIEWER = User("vic", Role.VIEWER)
MANAGER = User("max", Role.MANAGER)
