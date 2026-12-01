import pytest

from ledger.money import Money


@pytest.mark.parametrize(
    ("text", "cents"), [("12.34", 1234), ("12.3", 1230), ("12", 1200), ("-0.50", -50)]
)
def test_parse(text: str, cents: int) -> None:
    assert Money.parse(text).cents == cents


@pytest.mark.parametrize("text", ["", "1.234", "a.b", "1,50"])
def test_parse_refuses(text: str) -> None:
    with pytest.raises(ValueError):
        Money.parse(text)


def test_percent_rounds_half_up() -> None:
    assert Money(1050).percent(1000).cents == 105
    assert Money(5).percent(1000).cents == 1


def test_str() -> None:
    assert str(Money(-50)) == "-0.50 EUR"
    assert str(Money(123456)) == "1234.56 EUR"


def test_currency_mismatch() -> None:
    with pytest.raises(ValueError):
        Money(1) + Money(1, "USD")
