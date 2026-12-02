from datetime import UTC, date, datetime

from depot.config import Settings
from depot.scheduling import collection_days


def test_no_collection_on_a_holiday() -> None:
    settings = Settings(holidays=(date(2026, 3, 16),))
    friday = datetime(2026, 3, 13, 9, 0, tzinfo=UTC)
    assert collection_days(friday, 2, settings) == [date(2026, 3, 13), date(2026, 3, 17)]
