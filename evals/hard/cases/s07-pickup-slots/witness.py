from datetime import UTC, datetime

from depot.config import Settings
from depot.scheduling import next_pickup


def test_mid_morning_the_next_collection_is_the_afternoon_one() -> None:
    now = datetime(2026, 3, 10, 8, 30, tzinfo=UTC)  # 10:30 at the warehouse
    assert next_pickup(now, Settings()) == datetime(2026, 3, 10, 13, 30, tzinfo=UTC)
