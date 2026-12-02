from datetime import date
from pathlib import Path

from depot.money import Money
from depot.orders import Line, Order, OrderBook, Status
from depot.reports import created_on, orders_csv, revenue
from depot.storage import JsonStore
from tests.conftest import NOW


def test_orders_round_trip(tmp_path: Path, order: Order) -> None:
    order.move(Status.ALLOCATED, NOW)
    store = JsonStore(tmp_path / "orders.json")
    store.save_orders([order])
    assert store.load_orders() == [order]
    assert JsonStore(tmp_path / "missing.json").load_orders() == []


def test_revenue(order: Order) -> None:
    book = OrderBook()
    book.add(order)
    assert revenue(book) == Money(3200)


def test_reports(order: Order) -> None:
    book = OrderBook()
    book.add(order)
    other = Order("o-2", "c-2", [Line("TEA", 1, Money(1000))], NOW)
    other.move(Status.CANCELLED, NOW)
    book.add(other)
    assert created_on(book, date(2026, 3, 10), "Europe/Vilnius") == {"new": 1, "cancelled": 1}
    assert orders_csv(book).splitlines()[1:] == ["o-1,c-1,new,32.00 EUR", "o-2,c-2,cancelled,10.00 EUR"]
