import pytest

from depot.carriers import CarrierError
from depot.orders import Order, Status
from depot.retry import delays, with_retry
from depot.returns import ReturnError, approve, request_return
from depot.stock import Stock
from tests.conftest import NOW


def test_a_shipped_order_can_be_returned_into_stock(order: Order) -> None:
    with pytest.raises(ReturnError):
        request_return(order, "TEA", 1, "late")
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    ret = request_return(order, "TEA", 2, "broken")
    stock = Stock()
    assert str(approve(ret, stock, NOW)) == "20.00 EUR"
    assert stock.on_hand("TEA") == 2


def test_retry_backs_off_then_gives_up() -> None:
    waits: list[float] = []

    def failing() -> int:
        raise CarrierError("down")

    with pytest.raises(CarrierError):
        with_retry(failing, 3, waits.append)
    assert waits == delays(3) == [0.5, 1.0]
