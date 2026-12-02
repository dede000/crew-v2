"""Retrying calls to carrier APIs."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

from depot.carriers import CarrierError

T = TypeVar("T")


def delays(attempts: int, base_s: float = 0.5) -> list[float]:
    """The waits between attempts: base, 2 x base, 4 x base, ..."""
    return [base_s * 2**i for i in range(attempts - 1)]


def with_retry(
    call: Callable[[], T], attempts: int, sleep: Callable[[float], None] = time.sleep
) -> T:
    """Call until it succeeds, retrying CarrierError; the last error is raised."""
    if attempts < 1:
        raise ValueError("attempts start at 1")
    waits = delays(attempts)
    for i in range(attempts):
        try:
            return call()
        except CarrierError:
            if i == attempts - 1:
                raise
            sleep(waits[i])
    raise AssertionError("unreachable")
