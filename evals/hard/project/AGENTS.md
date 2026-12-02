# depot

Warehouse and shipping library: stock, orders, packing, carrier quotes and a small request API. Python 3.12, standard library only.

- Money is `depot.money.Money`, in integer cents.
- Weights are integer grams and lengths integer millimetres (`depot.units`).
- Timestamps are aware datetimes in UTC; convert with `depot.clock` for anything shown or decided in warehouse time.
- Carrier adapters turn any failure of the carrier's own API into `CarrierError`, so shipping can fall back to another carrier.
- Public functions have tests in `tests/`.
- Changes keep existing behaviour unless the issue asks for a change.
