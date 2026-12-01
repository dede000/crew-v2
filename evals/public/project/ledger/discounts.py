"""Coupons: a percentage, a fixed amount, or both."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from ledger.money import Money


class CouponError(Exception):
    pass


@dataclass(frozen=True)
class Coupon:
    code: str
    percent_bp: int = 0
    amount_off: Money | None = None
    min_subtotal: Money | None = None
    starts: date | None = None
    ends: date | None = None  # the last valid day, inclusive
    max_uses: int | None = None


def check(coupon: Coupon, subtotal: Money, today: date, uses: int) -> None:
    """Raise CouponError when the coupon cannot be used on this subtotal today."""
    if coupon.starts and today < coupon.starts:
        raise CouponError("not valid yet")
    if coupon.ends and today > coupon.ends:
        raise CouponError("expired")
    if coupon.max_uses is not None and uses >= coupon.max_uses:
        raise CouponError("used up")
    if coupon.min_subtotal and subtotal < coupon.min_subtotal:
        raise CouponError("subtotal too low")


def discount(coupon: Coupon, subtotal: Money) -> Money:
    """The amount off; never more than the subtotal."""
    off = subtotal.percent(coupon.percent_bp)
    if coupon.amount_off:
        off = off + coupon.amount_off
    return min(off, subtotal)
