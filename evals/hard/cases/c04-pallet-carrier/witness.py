from depot.app import App
from depot.money import Money
from depot.packing import pack
from depot.shipping import quotes


def test_the_pallet_carrier_charges_its_rate_card(app: App) -> None:
    parcels = pack([app.catalog.get("LAMP")])
    by_carrier = {q.carrier: q.price for q in quotes(parcels, 5, False)}
    assert by_carrier["pallet"] == Money(9647)  # (49.00 x 1.5 + 15.00) x 1.09, half up
