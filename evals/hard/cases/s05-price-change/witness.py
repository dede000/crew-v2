from depot.app import App
from depot.routes import dispatch
from tests.conftest import MANAGER, VIEWER


def test_a_new_price_is_shown_at_once(app: App) -> None:
    dispatch(app, "products.get", VIEWER, {"sku": "TEA"})
    dispatch(app, "products.price", MANAGER, {"sku": "TEA", "cents": 1200})
    assert dispatch(app, "products.get", VIEWER, {"sku": "TEA"})["price"]["cents"] == 1200
