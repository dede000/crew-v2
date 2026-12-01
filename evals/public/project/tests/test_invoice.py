from datetime import date

from ledger.cart import Cart
from ledger.catalog import Catalog
from ledger.discounts import Coupon
from ledger.inventory import Inventory
from ledger.invoice import build_invoice
from ledger.money import Money


def test_lines_add_up_to_the_discounted_total(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA", 3)
    cart.add("BOOK")
    cart.apply_coupon(Coupon("TEN", percent_bp=1000), date(2026, 1, 1), uses=0)
    invoice = build_invoice(cart, "A-1", "EE")
    assert invoice.net == cart.subtotal() - cart.discount()
    # The book (20.00) carries 2.00 of the 3.35 discount: the last line takes the remainder.
    assert invoice.lines[1].net == Money(1800)
    assert invoice.lines[1].tax == Money(1800).percent(900)
