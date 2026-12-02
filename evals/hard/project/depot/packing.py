"""Packing order items into boxes."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

from depot.catalog import Product
from depot.units import Dimensions, volumetric_grams


class Unpackable(ValueError):
    pass


@dataclass(frozen=True)
class Box:
    name: str
    inner: Dimensions
    max_weight_g: int
    tare_g: int


BOXES = (
    Box("S", Dimensions(250, 200, 100), 5_000, 150),
    Box("M", Dimensions(400, 300, 200), 15_000, 300),
    Box("L", Dimensions(600, 400, 400), 25_000, 500),
)


@dataclass
class Parcel:
    box: Box
    skus: list[str] = field(default_factory=lambda: list[str]())
    weight: int = 0  # grams, the box itself included
    volume_mm3: int = 0  # of the items

    @property
    def chargeable_weight(self) -> int:
        """What carriers charge for: the larger of real and volumetric weight, in grams."""
        return max(self.weight, volumetric_grams(self.box.inner))

    def room_for(self, product: Product) -> bool:
        return (
            product.dims.fits_in(self.box.inner)
            and self.weight + product.weight_g <= self.box.max_weight_g
            and self.volume_mm3 + product.dims.volume_mm3 <= self.box.inner.volume_mm3
        )

    def put(self, product: Product) -> None:
        if not self.weight:
            self.weight = self.box.tare_g
        self.skus.append(product.sku)
        self.weight += product.weight_g
        self.volume_mm3 += product.dims.volume_mm3


def smallest_box(product: Product) -> Box:
    for box in BOXES:
        if product.dims.fits_in(box.inner) and product.weight_g + box.tare_g <= box.max_weight_g:
            return box
    raise Unpackable(product.sku)


def pack(units: Sequence[Product]) -> list[Parcel]:
    """First fit, heaviest units first. Each unit is one Product in units."""
    parcels: list[Parcel] = []
    for product in sorted(units, key=lambda p: p.weight_g, reverse=True):
        for parcel in parcels:
            if parcel.room_for(product):
                parcel.put(product)
                break
        else:
            parcel = Parcel(smallest_box(product))
            parcel.put(product)
            parcels.append(parcel)
    return parcels
