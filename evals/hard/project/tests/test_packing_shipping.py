import pytest

from depot.app import App
from depot.packing import Unpackable, pack
from depot.shipping import NoCarrier, choose
from tests.conftest import product


def test_pack_fills_the_first_box_that_has_room(app: App) -> None:
    units = [app.catalog.get("TEA")] * 3 + [app.catalog.get("MUG")]
    parcels = pack(units)
    assert [p.box.name for p in parcels] == ["M"]  # the mug is too tall for S
    assert parcels[0].weight == 300 + 3 * 250 + 400


def test_an_item_too_big_for_any_box_is_refused() -> None:
    with pytest.raises(Unpackable):
        pack([product("SOFA", 30_000, (2000, 900, 800))])


def test_choose_takes_the_cheapest_and_respects_the_deadline(app: App) -> None:
    parcels = pack([app.catalog.get("TEA")])
    assert choose(parcels, 1, False).carrier == "postal"
    assert choose(parcels, 1, False, within_days=2).carrier == "courier"


def test_hazmat_goes_by_courier_only(app: App) -> None:
    parcels = pack([app.catalog.get("BATTERY")])
    assert choose(parcels, 3, True).carrier == "courier"
    with pytest.raises(NoCarrier):
        choose(parcels, 3, True, within_days=0)
