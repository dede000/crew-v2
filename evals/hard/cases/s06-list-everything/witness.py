from depot.money import Money
from depot.orders import Line, Order, OrderBook, Status
from depot.reports import revenue
from tests.conftest import NOW


def test_revenue_leaves_out_cancelled_orders() -> None:
    book = OrderBook()
    book.add(Order("o-1", "c", [Line("TEA", 1, Money(1000))], NOW))
    cancelled = Order("o-2", "c", [Line("TEA", 1, Money(500))], NOW)
    cancelled.move(Status.CANCELLED, NOW)
    book.add(cancelled)
    assert revenue(book) == Money(1000)
