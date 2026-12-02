from depot.app import App
from depot.packing import pack


def test_a_new_parcel_opens_when_the_heaviest_fill_the_first(app: App) -> None:
    lamps = [app.catalog.get("LAMP")] * 6  # 2.2 kg each, 300 x 300 x 450 mm
    parcels = pack(lamps + [app.catalog.get("TEA")])
    assert [p.box.name for p in parcels] == ["L", "L", "L"]  # two lamps fill a box by volume
    assert [len(p.skus) for p in parcels] == [3, 2, 2]  # the tea goes into the first with room
