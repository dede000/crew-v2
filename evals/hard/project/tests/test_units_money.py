from depot.money import Money
from depot.units import Dimensions, kg, volumetric_grams


def test_kg_is_grams() -> None:
    assert kg(1.25) == 1250


def test_fits_in_any_orientation() -> None:
    assert Dimensions(300, 100, 50).fits_in(Dimensions(100, 400, 60))
    assert not Dimensions(300, 100, 50).fits_in(Dimensions(200, 200, 200))


def test_volumetric_weight_rounds_up() -> None:
    assert volumetric_grams(Dimensions(400, 300, 200)) == 4800
    assert volumetric_grams(Dimensions(1, 1, 1)) == 1


def test_percent_rounds_half_up() -> None:
    assert Money(1000).percent(1250) == Money(125)
    assert Money(100).percent(1250) == Money(13)
    assert str(Money(-50)) == "-0.50 EUR"
