"""Choosing how to ship."""

from __future__ import annotations

from collections.abc import Sequence

from depot.carriers import CARRIERS, CarrierError, Quote
from depot.packing import Parcel


class NoCarrier(LookupError):
    pass


def quotes(parcels: Sequence[Parcel], zone: int, hazmat: bool) -> list[Quote]:
    """Every carrier's quote; a carrier that fails or declines is left out."""
    found: list[Quote] = []
    for carrier in CARRIERS.values():
        try:
            quote = carrier.quote(parcels, zone, hazmat)
        except CarrierError:
            continue
        if quote is not None:
            found.append(quote)
    return found


def choose(
    parcels: Sequence[Parcel], zone: int, hazmat: bool, within_days: int | None = None
) -> Quote:
    """The cheapest quote that arrives within_days business days; ties go to the faster."""
    options = [
        q for q in quotes(parcels, zone, hazmat) if within_days is None or q.eta_days <= within_days
    ]
    if not options:
        raise NoCarrier(f"no carrier for zone {zone} within {within_days} days")
    return min(options, key=lambda q: (q.price, q.eta_days))
