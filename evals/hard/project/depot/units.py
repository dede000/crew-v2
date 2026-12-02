"""Quantities in integer base units: grams and millimetres."""

from __future__ import annotations

from dataclasses import dataclass

GRAMS_PER_KG = 1000
VOLUMETRIC_DIVISOR = 5000  # mm3 per gram of volumetric weight (5000 cm3 per kg)


def kg(value: float) -> int:
    """Grams in value kilograms, to the nearest gram."""
    return round(value * GRAMS_PER_KG)


@dataclass(frozen=True)
class Dimensions:
    length_mm: int
    width_mm: int
    height_mm: int

    @property
    def volume_mm3(self) -> int:
        return self.length_mm * self.width_mm * self.height_mm

    def fits_in(self, other: Dimensions) -> bool:
        """Whether this fits inside other in some orientation."""
        mine = sorted((self.length_mm, self.width_mm, self.height_mm))
        theirs = sorted((other.length_mm, other.width_mm, other.height_mm))
        return all(a <= b for a, b in zip(mine, theirs, strict=True))


def volumetric_grams(dims: Dimensions) -> int:
    """The volumetric weight carriers charge for, in grams, rounded up."""
    return -(-dims.volume_mm3 // VOLUMETRIC_DIVISOR)
