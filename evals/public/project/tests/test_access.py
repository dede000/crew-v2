import pytest

from ledger.money import Money
from ledger.pages import order_for, render_order
from ledger.refunds import NotAllowed, User, authorize_refund

ORDER = {"number": "A-1", "customer": "ana", "status": "placed", "items": {"TEA": 1}}


def test_only_the_customer_or_support_sees_an_order() -> None:
    assert order_for(User("ana", frozenset()), [ORDER], "A-1") is ORDER
    assert order_for(User("sam", frozenset({"support"})), [ORDER], "A-1") is ORDER
    with pytest.raises(NotAllowed):
        order_for(User("eve", frozenset()), [ORDER], "A-1")


def test_page_is_escaped() -> None:
    page = render_order({**ORDER, "items": {"<b>": 1}})
    assert "<b>" not in page


def test_support_limit() -> None:
    authorize_refund(User("sam", frozenset({"support"})), Money(5000))
    with pytest.raises(NotAllowed):
        authorize_refund(User("sam", frozenset({"support"})), Money(5001))
    with pytest.raises(NotAllowed):
        authorize_refund(User("eve", frozenset()), Money(1))
