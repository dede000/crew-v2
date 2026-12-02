from pathlib import Path

from depot.orders import Order
from depot.storage import JsonStore


def test_a_gift_message_survives_storage(tmp_path: Path, order: Order) -> None:
    order.gift_message = "Happy birthday!"
    store = JsonStore(tmp_path / "orders.json")
    store.save_orders([order])
    assert store.load_orders()[0].gift_message == "Happy birthday!"
