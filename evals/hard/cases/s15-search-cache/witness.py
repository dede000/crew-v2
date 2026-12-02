from depot.app import App
from depot.routes import dispatch
from tests.conftest import VIEWER


def test_sorting_by_price_leaves_later_searches_alone(app: App) -> None:
    dispatch(app, "products.search", VIEWER, {"q": "t", "sort": "price"})
    plain = dispatch(app, "products.search", VIEWER, {"q": "t"})
    assert [p["name"] for p in plain["products"]] == ["Battery", "Kettle", "Tea"]
