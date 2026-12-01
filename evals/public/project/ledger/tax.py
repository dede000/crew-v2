"""VAT by country and tax class, in basis points."""

from __future__ import annotations

from ledger.money import Money

RATES_BP = {
    ("DE", "standard"): 1900,
    ("DE", "reduced"): 700,
    ("EE", "standard"): 2400,
    ("EE", "reduced"): 900,
    ("LT", "standard"): 2100,
    ("LT", "reduced"): 900,
}


class UnknownTaxRate(KeyError):
    pass


def rate(country: str, tax_class: str) -> int:
    try:
        return RATES_BP[(country.upper(), tax_class)]
    except KeyError:
        raise UnknownTaxRate((country, tax_class)) from None


def tax(amount: Money, country: str, tax_class: str) -> Money:
    return amount.percent(rate(country, tax_class))
