from depot.money import Money
from depot.orders import Line, Order, Status
from depot.returns import request_return
from tests.conftest import NOW


def test_a_full_return_refunds_what_was_paid() -> None:
    order = Order("o-5", "c", [Line("TEA", 2, Money(1000))], NOW, discount_cents=500)
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    assert request_return(order, "TEA", 2, "unwanted").refund == Money(1500)
