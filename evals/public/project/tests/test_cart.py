from datetime import date

import pytest

from ledger.cart import Cart
from ledger.catalog import Catalog
from ledger.discounts import Coupon, CouponError
from ledger.inventory import Inventory, OutOfStock
from ledger.money import Money


def test_add_reserves_and_remove_releases(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA", 3)
    assert inventory.available("TEA") == 7
    cart.remove("TEA", 2)
    assert inventory.available("TEA") == 9
    assert cart.subtotal() == Money(450)


def test_out_of_stock_leaves_the_cart_alone(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    with pytest.raises(OutOfStock):
        cart.add("MUG", 11)
    assert cart.lines == {}


def test_coupon_is_capped_at_the_subtotal(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA")
    cart.apply_coupon(Coupon("BIG", amount_off=Money(1000)), date(2026, 1, 1), uses=0)
    assert cart.discount() == Money(450)


def test_expired_coupon(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA")
    coupon = Coupon("OLD", percent_bp=1000, ends=date(2026, 1, 31))
    cart.apply_coupon(coupon, date(2026, 1, 31), uses=0)
    with pytest.raises(CouponError):
        cart.apply_coupon(coupon, date(2026, 2, 1), uses=0)
