from datetime import timedelta

from depot.money import Money
from depot.orders import Line, Order, Status
from depot.returns import request_return
from tests.conftest import NOW


def test_the_window_runs_from_shipping() -> None:
    order = Order("o-6", "c", [Line("TEA", 1, Money(1000))], NOW - timedelta(days=40))
    order.move(Status.ALLOCATED, NOW - timedelta(days=12))
    order.move(Status.SHIPPED, NOW - timedelta(days=10))
    assert request_return(order, "TEA", 1, "too small", NOW).quantity == 1
