import pytest

from depot.carriers import CARRIERS, CarrierError
from depot.courier_api import CourierApi
from depot.packing import Box, Parcel
from depot.shipping import quotes
from depot.units import Dimensions

PARCEL = Parcel(Box("S", Dimensions(250, 200, 100), 5_000, 150), ["TEA"], 400)


def test_a_failing_api_leaves_the_other_carriers(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(request: dict) -> dict:
        raise TimeoutError("no answer")

    with pytest.raises(CarrierError):
        CourierApi(broken, sleep=lambda _: None).quote([PARCEL], 1, False)
    monkeypatch.setitem(CARRIERS, "courier", CourierApi(broken, sleep=lambda _: None))
    assert {q.carrier for q in quotes([PARCEL], 1, False)} == {"postal"}
