from datetime import timedelta

from depot.fulfilment import Pick, allocate
from depot.money import Money
from depot.orders import Line, Order
from depot.stock import Stock
from tests.conftest import NOW


def test_allocation_takes_the_oldest_stock_across_locations() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 1, NOW - timedelta(days=3))
    stock.receive("TEA", "B-02-1", 1, NOW - timedelta(days=2))
    stock.receive("TEA", "A-01-1", 1, NOW - timedelta(days=1))
    order = Order("o-9", "c", [Line("TEA", 2, Money(100))], NOW)
    assert allocate(stock, order, NOW) == [Pick("TEA", "A-01-1", 1), Pick("TEA", "B-02-1", 1)]
