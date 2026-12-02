from depot.app import App
from depot.money import Money
from depot.orders import Line, Order
from depot.routes import dispatch
from tests.conftest import NOW, STAFF


def test_requote_offers_every_carrier(app: App) -> None:
    app.orders.add(Order("o-8", "c", [Line("TEA", 3, Money(1000))], NOW))
    fast = dispatch(app, "shipping.requote", STAFF, {"id": "o-8", "within_days": 1})
    assert fast["carrier"] == "courier"
