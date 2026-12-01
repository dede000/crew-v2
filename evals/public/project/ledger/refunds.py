"""Refunds, and who may make them."""

from __future__ import annotations

from dataclasses import dataclass

from ledger.money import Money
from ledger.storage import Order

SUPPORT_LIMIT_CENTS = 50_00


class NotAllowed(Exception):
    pass


@dataclass(frozen=True)
class User:
    name: str
    roles: frozenset[str]


def authorize_refund(user: User, amount: Money) -> None:
    if "manager" in user.roles:
        return
    if "support" in user.roles and amount.cents <= SUPPORT_LIMIT_CENTS:
        return
    raise NotAllowed(f"{user.name} may not refund {amount}")


def refund(order: Order, user: User, amount: Money, journal: list[dict[str, object]]) -> None:
    authorize_refund(user, amount)
    paid = order["paid_cents"]
    refunded = order.get("refunded_cents", 0)
    if amount.cents <= 0 or refunded + amount.cents > paid:
        raise ValueError("a refund must be positive and at most what is left")
    order["refunded_cents"] = refunded + amount.cents
    journal.append({"order": order["number"], "refund_cents": amount.cents, "by": user.name})
