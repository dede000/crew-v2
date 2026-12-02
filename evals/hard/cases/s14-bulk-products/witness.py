import pytest

from depot.app import App
from depot.permissions import Forbidden
from depot.routes import dispatch
from tests.conftest import STAFF


def test_staff_cannot_change_products_in_bulk(app: App) -> None:
    with pytest.raises(Forbidden):
        dispatch(app, "products.bulk", STAFF, {"rows": [{"sku": "TEA", "name": "Cheap tea"}]})
    assert app.catalog.get("TEA").name == "Tea"
