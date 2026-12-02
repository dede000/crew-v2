from datetime import UTC, date, datetime

from depot.config import Settings
from depot.scheduling import delivery_day, dispatch_day

SETTINGS = Settings()


def test_before_the_cutoff_it_leaves_today() -> None:
    assert dispatch_day(datetime(2026, 3, 10, 9, 0, tzinfo=UTC), SETTINGS) == date(2026, 3, 10)


def test_after_the_cutoff_it_leaves_the_next_business_day() -> None:
    friday_evening = datetime(2026, 3, 13, 15, 0, tzinfo=UTC)
    assert dispatch_day(friday_evening, SETTINGS) == date(2026, 3, 16)


def test_delivery_counts_business_days() -> None:
    assert delivery_day(datetime(2026, 3, 12, 9, 0, tzinfo=UTC), 2, SETTINGS) == date(2026, 3, 16)
