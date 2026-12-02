import pytest

from depot.app import App
from depot.orders import Order, Status
from depot.permissions import Forbidden
from depot.routes import dispatch
from tests.conftest import NOW, STAFF


def test_staff_cannot_approve_a_return(app: App, order: Order) -> None:
    app.orders.add(order)
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    opened = dispatch(app, "returns.open", STAFF, {"order": "o-1", "sku": "MUG", "quantity": 1, "reason": "x"})
    with pytest.raises(Forbidden):
        dispatch(app, "returns.approve", STAFF, {"id": opened["id"]})
