"""Carriers behind one interface, and the built-in ones."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from depot.money import Money
from depot.packing import Parcel
from depot.pricing import RateTable, price


class CarrierError(RuntimeError):
    """A carrier could not be asked; shipping falls back to the others."""


@dataclass(frozen=True)
class Quote:
    carrier: str
    price: Money
    eta_days: int  # business days from dispatch to delivery


class Carrier(Protocol):
    name: str

    def quote(self, parcels: Sequence[Parcel], zone: int, hazmat: bool) -> Quote | None:
        """A quote for all parcels, or None when the carrier cannot take them."""
        ...


CARRIERS: dict[str, Carrier] = {}


def register(carrier: Carrier) -> Carrier:
    if carrier.name in CARRIERS:
        raise ValueError(f"carrier {carrier.name} is already registered")
    CARRIERS[carrier.name] = carrier
    return carrier


@dataclass(frozen=True)
class TableCarrier:
    """A carrier priced from a rate table, with a fixed transit time."""

    name: str
    table: RateTable
    eta_days: int

    def quote(self, parcels: Sequence[Parcel], zone: int, hazmat: bool) -> Quote | None:
        prices = [price(self.table, p, zone, hazmat) for p in parcels]
        if not prices or any(p is None for p in prices):
            return None
        cost = Money(0)
        for p in prices:
            assert p is not None
            cost = cost + p
        return Quote(self.name, cost, self.eta_days)


POSTAL = register(
    TableCarrier(
        "postal",
        RateTable(
            brackets=((2_000, 450), (5_000, 690), (10_000, 990), (20_000, 1590)),
            zone_bp=(10_000, 11_000, 12_000, 13_500, 15_000, 18_000),
            remote_cents=300,
            hazmat_cents=None,
            fuel_bp=500,
        ),
        eta_days=4,
    )
)

COURIER = register(
    TableCarrier(
        "courier",
        RateTable(
            brackets=((5_000, 990), (15_000, 1490), (30_000, 2290)),
            zone_bp=(10_000, 10_500, 11_000, 12_000, 13_000, 15_000),
            remote_cents=500,
            hazmat_cents=1200,
            fuel_bp=900,
        ),
        eta_days=1,
    )
)
