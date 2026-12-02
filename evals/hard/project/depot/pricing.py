"""Carrier rate tables: a price by weight bracket and zone, plus surcharges."""

from __future__ import annotations

from dataclasses import dataclass

from depot.money import Money
from depot.packing import Parcel

REMOTE_FROM_ZONE = 5


@dataclass(frozen=True)
class RateTable:
    brackets: tuple[tuple[int, int], ...]  # (up to grams, cents), ascending
    zone_bp: tuple[int, ...]  # multiplier in basis points for zones 1 to 6
    remote_cents: int  # added per parcel in remote zones
    hazmat_cents: int | None  # added per parcel with hazmat; None: hazmat refused
    fuel_bp: int  # fuel surcharge on the subtotal, in basis points


def base_cents(table: RateTable, grams: int) -> int | None:
    for limit, cents in table.brackets:
        if grams <= limit:
            return cents
    return None


def price(table: RateTable, parcel: Parcel, zone: int, hazmat: bool) -> Money | None:
    """The price of one parcel, or None when the table cannot carry it."""
    if not 1 <= zone <= len(table.zone_bp):
        raise ValueError(f"zone {zone}")
    cents = base_cents(table, parcel.chargeable_weight)
    if cents is None:
        return None
    subtotal = Money(cents).percent(table.zone_bp[zone - 1])
    if zone >= REMOTE_FROM_ZONE:
        subtotal = subtotal + Money(table.remote_cents)
    if hazmat:
        if table.hazmat_cents is None:
            return None
        subtotal = subtotal + Money(table.hazmat_cents)
    return subtotal + subtotal.percent(table.fuel_bp)
