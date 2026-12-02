import pytest

from depot.fulfilment import Unavailable, allocate
from depot.orders import Order
from depot.stock import Stock
from tests.conftest import NOW


def test_a_short_order_takes_nothing(order: Order) -> None:
    stock = Stock()
    stock.receive("TEA", "B-02-1", 5, NOW)  # the order also needs a mug
    with pytest.raises(Unavailable):
        allocate(stock, order, NOW)
    assert stock.on_hand("TEA") == 5
