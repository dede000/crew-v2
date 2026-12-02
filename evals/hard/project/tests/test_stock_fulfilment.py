from datetime import timedelta

import pytest

from depot.fulfilment import Pick, Unavailable, allocate
from depot.orders import Order, Status
from depot.stock import Stock
from tests.conftest import NOW


def test_allocate_takes_every_line_and_orders_the_walk(order: Order) -> None:
    stock = Stock()
    stock.receive("TEA", "B-02-1", 5, NOW - timedelta(days=3))
    stock.receive("MUG", "A-10-2", 5, NOW - timedelta(days=3))
    picks = allocate(stock, order, NOW)
    assert picks == [Pick("MUG", "A-10-2", 1), Pick("TEA", "B-02-1", 2)]
    assert order.status == Status.ALLOCATED
    assert stock.on_hand("TEA") == 3


def test_nothing_is_taken_when_a_line_is_short(order: Order) -> None:
    stock = Stock()
    stock.receive("TEA", "B-02-1", 5, NOW)
    with pytest.raises(Unavailable, match="MUG"):
        allocate(stock, order, NOW)
    assert stock.on_hand("TEA") == 5
