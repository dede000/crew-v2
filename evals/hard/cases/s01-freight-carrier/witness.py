from depot.app import App
from depot.money import Money
from depot.packing import pack
from depot.shipping import quotes


def test_freight_charges_its_rate_card(app: App) -> None:
    parcels = pack([app.catalog.get("LAMP")])  # 2.2 kg: the first bracket
    by_carrier = {q.carrier: q.price for q in quotes(parcels, 1, False)}
    assert by_carrier["freight"] == Money(3103)  # 29.00 x 1.0 + 7 % fuel
