from depot.events import AuditLog, EventBus
from depot.stock import Stock
from tests.conftest import NOW


def test_a_move_is_published() -> None:
    bus = EventBus()
    log = AuditLog(bus)
    stock = Stock(bus)
    lot = stock.receive("TEA", "A-01-1", 5, NOW)
    before = len(log.entries)
    stock.move(lot, "B-01-1", 2, NOW)
    assert len(log.entries) > before
