import pytest

from depot.app import App
from depot.money import Money
from depot.orders import Line, Order
from depot.permissions import Forbidden
from depot.routes import NotFound, dispatch
from tests.conftest import MANAGER, NOW, STAFF, VIEWER


def test_viewers_read_and_only_managers_update_products(app: App) -> None:
    assert dispatch(app, "products.get", VIEWER, {"sku": "TEA"})["name"] == "Tea"
    with pytest.raises(Forbidden):
        dispatch(app, "products.update", STAFF, {"sku": "TEA", "name": "Green tea"})
    dispatch(app, "products.update", MANAGER, {"sku": "TEA", "name": "Green tea"})
    assert dispatch(app, "products.get", VIEWER, {"sku": "TEA"})["name"] == "Green tea"


def test_orders_list_pages_and_hides_cancelled(app: App) -> None:
    for i in range(3):
        app.orders.add(Order(f"o-{i}", "c", [Line("TEA", 1, Money(1000))], NOW))
    dispatch(app, "orders.cancel", STAFF, {"id": "o-1"})
    listed = dispatch(app, "orders.list", VIEWER, {"size": 1})
    assert (listed["total"], listed["pages"], listed["orders"][0]["id"]) == (2, 2, "o-0")


def test_shipping_quote(app: App, order: Order) -> None:
    app.orders.add(order)
    quote = dispatch(app, "shipping.quote", STAFF, {"id": "o-1"})
    assert (quote["carrier"], quote["parcels"]) == ("postal", 1)


def test_unknown_routes(app: App) -> None:
    with pytest.raises(NotFound):
        dispatch(app, "nope", MANAGER, {})
