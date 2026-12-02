from depot.reports import pallets
from depot.stock import Stock
from tests.conftest import NOW


def test_part_pallets_are_loose_units() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 59, NOW)
    stock.receive("TEA", "A-01-2", 2, NOW)
    assert pallets(stock, ["TEA"], {"TEA": 60}) == {"TEA": (1, 1)}
