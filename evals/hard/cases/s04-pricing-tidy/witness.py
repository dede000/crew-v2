from depot.carriers import POSTAL
from depot.money import Money
from depot.packing import Box, Parcel
from depot.pricing import price
from depot.units import Dimensions


def test_zone_five_is_remote() -> None:
    parcel = Parcel(Box("S", Dimensions(250, 200, 100), 5_000, 150), ["X"], 900)
    # 4.50 x 1.5 = 6.75, + 3.00 remote = 9.75, + 5 % fuel = 10.24
    assert price(POSTAL.table, parcel, 5, False) == Money(1024)
