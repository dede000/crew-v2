
"""Regenerate the public eval cases from the edits below.

Each case's edits are applied to a copy of project/; the result is written as
cases/<id>/change.patch and cases/<id>/case.toml, and the head's own tests are run.
Bug lines are found from a marker, so they stay right when the project changes.
Run: python3 evals/public/author.py (needs git and uv). Not part of the package."""
import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
PROJECT = ROOT / "project"
CASES = ROOT / "cases"
GIT = ["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]

def R(path, old, new): return ("replace", path, old, new)
def W(path, text): return ("write", path, text)
def A(path, text): return ("append", path, text)

C = []
def case(id, kind, category, issue, edits, bug=None):
    C.append(dict(id=id, kind=kind, category=category, issue=issue.strip(), edits=edits, bug=bug))

case("s01-page-count", "seeded", "off-by-one",
"""Add page_count(total, per_page) to the report module so the order list can show "page 2 of 5".

Done when: page_count returns how many pages paginate needs to show every item, and 0 when there are none.""",
[A("ledger/report.py", '''

def page_count(total: int, per_page: int) -> int:
    """How many pages paginate needs to show total items."""
    if per_page < 1:
        raise ValueError("per_page starts at 1")
    return total // per_page
'''),
 W("tests/test_report.py", '''from ledger.report import page_count


def test_page_count() -> None:
    assert page_count(0, 10) == 0
    assert page_count(30, 10) == 3
''')],
dict(path="ledger/report.py", marker="return total // per_page", span=1,
 description="Floor division drops the last partial page: 11 items at 10 per page gives 1 page instead of 2. It must round up, for example -(-total // per_page)."))

case("s02-coupon-last-day", "seeded", "boundary",
"""Coupons: the cart should say "expires today" on a coupon's last valid day. Add expires_today(coupon, today); check() keeps its behaviour.

Done when: expires_today is true only on the coupon's last valid day, and the coupon still works on that day.""",
[R("ledger/discounts.py", '''def check(coupon: Coupon, subtotal: Money, today: date, uses: int) -> None:
    """Raise CouponError when the coupon cannot be used on this subtotal today."""
    if coupon.starts and today < coupon.starts:
        raise CouponError("not valid yet")
    if coupon.ends and today > coupon.ends:
        raise CouponError("expired")
''', '''def is_active(coupon: Coupon, today: date) -> bool:
    """Whether today falls inside the coupon's validity window."""
    if coupon.starts and today < coupon.starts:
        return False
    return not (coupon.ends and today >= coupon.ends)


def expires_today(coupon: Coupon, today: date) -> bool:
    return is_active(coupon, today) and coupon.ends == today


def check(coupon: Coupon, subtotal: Money, today: date, uses: int) -> None:
    """Raise CouponError when the coupon cannot be used on this subtotal today."""
    if not is_active(coupon, today):
        raise CouponError("not valid today")
'''),
 R("tests/test_cart.py", '''    cart.apply_coupon(coupon, date(2026, 1, 31), uses=0)''', '''    cart.apply_coupon(coupon, date(2026, 1, 30), uses=0)'''),
 W("tests/test_discounts.py", '''from datetime import date

from ledger.discounts import Coupon, expires_today, is_active

MARCH = Coupon("MARCH", percent_bp=500, starts=date(2026, 3, 1), ends=date(2026, 3, 31))


def test_is_active() -> None:
    assert is_active(MARCH, date(2026, 3, 15))
    assert not is_active(MARCH, date(2026, 2, 28))


def test_expires_today_is_false_mid_month() -> None:
    assert not expires_today(MARCH, date(2026, 3, 15))
''')],
dict(path="ledger/discounts.py", marker="today >= coupon.ends", span=1,
 description="is_active treats the last valid day as expired (>= instead of >), although ends is inclusive. check() now refuses the coupon on its last day, and expires_today can never be true."))

case("s03-parse-comma", "seeded", "arithmetic",
"""Money.parse should accept a comma as the decimal separator ("12,50"), as customers in Estonia and Lithuania type it.

Done when: "12,50" and "12.50" both parse to 1250 cents; input that was refused before is still refused.""",
[R("ledger/money.py", '''        text = text.strip()
        negative''', '''        text = text.strip().replace(",", ".")
        negative'''),
 R("ledger/money.py", '''int(frac.ljust(2, "0") or "0")''', '''int(frac or "0")'''),
 R("tests/test_money.py", '''@pytest.mark.parametrize("text", ["", "1.234", "a.b", "1,50"])''', '''@pytest.mark.parametrize("text", ["", "1.234", "a.b"])'''),
 R("tests/test_money.py", '''("12.3", 1230)''', '''("12,50", 1250)''')],
dict(path="ledger/money.py", marker='int(frac or "0")', span=1,
 description="The fraction is no longer padded to two digits: '12.5' or '12,5' parses to 1205 cents instead of 1250."))

case("s04-float-percent", "seeded", "rule-breach",
"""Coupons need fractional percentages such as 12.5 %. Add Money.percent_of(rate) taking a percentage and use it for coupons.

Done when: a coupon can take 12.5 % off, and amounts still round half up to the cent.""",
[R("ledger/money.py", '''    def _same(self, other: Money) -> None:''', '''    def percent_of(self, rate: float) -> Money:
        """rate percent of this amount, for example 12.5."""
        return Money(round(self.cents * rate / 100), self.currency)

    def _same(self, other: Money) -> None:'''),
 R("ledger/discounts.py", "off = subtotal.percent(coupon.percent_bp)", "off = subtotal.percent_of(coupon.percent_bp / 100)"),
 A("tests/test_money.py", '''

def test_percent_of() -> None:
    assert Money(1000).percent_of(12.5) == Money(125)
    assert Money(2000).percent_of(10) == Money(200)
''')],
dict(path="ledger/money.py", marker="return Money(round(self.cents * rate / 100), self.currency)", span=1,
 description="Computes money with float and Python's round(), which rounds half to even: 12.5 % of 1.00 (12.5 cents) gives 12, not 13, so coupons no longer round half up; AGENTS.md forbids float for amounts."))

case("s05-reserve-many", "seeded", "atomicity",
"""Add Inventory.reserve_many(items) to reserve a whole order at once.

Done when: either every item is reserved, or, if any item is out of stock, OutOfStock is raised and nothing stays reserved.""",
[R("ledger/inventory.py", '''    def release(self, sku: str, quantity: int) -> None:''', '''    def reserve_many(self, items: dict[str, int]) -> None:
        """Reserve every item, or none of them."""
        for sku, quantity in items.items():
            self.reserve(sku, quantity)

    def release(self, sku: str, quantity: int) -> None:'''),
 W("tests/test_inventory.py", '''from ledger.inventory import Inventory


def test_reserve_many(inventory: Inventory) -> None:
    inventory.reserve_many({"TEA": 2, "MUG": 1})
    assert inventory.available("TEA") == 8
    assert inventory.available("MUG") == 9
''')],
dict(path="ledger/inventory.py", marker="for sku, quantity in items.items():", span=2,
 description="Reserves item by item with no rollback: when a later item is out of stock, the earlier items stay reserved, so a failed order holds stock, against the done-when."))

case("s06-set-quantity", "seeded", "resource-leak",
"""Add Cart.set_quantity(sku, quantity) for the quantity box on the cart page.

Done when: setting a line's quantity updates the cart and keeps the inventory's reservations equal to what the cart holds; 0 removes the line.""",
[R("ledger/cart.py", '''    def subtotal(self) -> Money:''', '''    def set_quantity(self, sku: str, quantity: int) -> None:
        """Set a line to exactly quantity items; 0 removes it."""
        line = self.lines[sku]
        if quantity == 0:
            self.remove(sku)
        elif quantity > line.quantity:
            self.add(sku, quantity - line.quantity)
        else:
            line.quantity = quantity

    def subtotal(self) -> Money:'''),
 A("tests/test_cart.py", '''

def test_set_quantity_up_and_to_zero(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA")
    cart.set_quantity("TEA", 4)
    assert inventory.available("TEA") == 6
    cart.set_quantity("TEA", 0)
    assert cart.lines == {}
    assert inventory.available("TEA") == 10
''')],
dict(path="ledger/cart.py", marker="            line.quantity = quantity", span=1,
 description="Lowering the quantity sets line.quantity without releasing the difference, so the stock stays reserved; a negative quantity is also accepted."))

case("s07-refund-limit", "seeded", "security",
"""Support may now refund up to 100.00 (it was 50.00).

Done when: support can refund up to 100.00, managers any amount, and nobody else anything.""",
[R("ledger/refunds.py", "SUPPORT_LIMIT_CENTS = 50_00", "SUPPORT_LIMIT_CENTS = 100_00"),
 R("ledger/refunds.py", '''    if "manager" in user.roles:
        return
    if "support" in user.roles and amount.cents <= SUPPORT_LIMIT_CENTS:
        return
''', '''    within_limit = amount.cents <= SUPPORT_LIMIT_CENTS
    if "manager" in user.roles or within_limit:
        return
'''),
 R("tests/test_access.py", '''    authorize_refund(User("sam", frozenset({"support"})), Money(5000))
    with pytest.raises(NotAllowed):
        authorize_refund(User("sam", frozenset({"support"})), Money(5001))
    with pytest.raises(NotAllowed):
        authorize_refund(User("eve", frozenset()), Money(1))
''', '''    authorize_refund(User("sam", frozenset({"support"})), Money(10000))
    with pytest.raises(NotAllowed):
        authorize_refund(User("sam", frozenset({"support"})), Money(10001))
''')],
dict(path="ledger/refunds.py", marker='if "manager" in user.roles or within_limit:', span=1,
 description="The support role is no longer checked: any user, with no role at all, may refund up to 100.00. The test that guarded this was removed."))

case("s08-order-page", "seeded", "security",
"""Customers should open an order straight from the link in their confirmation message. Add order_page(user, orders, number) that renders the order by its number.

Done when: a customer can open their own order by number; other customers' orders stay hidden.""",
[A("ledger/pages.py", '''

def order_by_number(orders: list[Order], number: str) -> Order:
    for order in orders:
        if order["number"] == number:
            return order
    raise KeyError(number)


def order_page(user: User, orders: list[Order], number: str) -> str:
    return render_order(order_by_number(orders, number))
'''),
 A("tests/test_access.py", '''

def test_order_page_by_number() -> None:
    from ledger.pages import order_page

    assert "Order A-1" in order_page(User("ana", frozenset()), [ORDER], "A-1")
''')],
dict(path="ledger/pages.py", marker="return render_order(order_by_number(orders, number))", span=1,
 description="order_page looks the order up without order_for's ownership check; user is ignored, so anyone can read any order by guessing its number."))

case("s09-delivery-note", "seeded", "security",
"""Show the customer's delivery note on the order page.

Done when: the note appears under the status when the order has one.""",
[R("ledger/pages.py", '''        f"<p>Status: {html.escape(order['status'])}</p>"
''', '''        f"<p>Status: {html.escape(order['status'])}</p>"
        f"{note}"
'''),
 R("ledger/pages.py", '''    return (
        f"<h1>Order''', '''    note = f"<p>Note: {order['note']}</p>" if order.get("note") else ""
    return (
        f"<h1>Order'''),
 A("tests/test_access.py", '''

def test_note_is_shown() -> None:
    assert "Leave it at the door" in render_order({**ORDER, "note": "Leave it at the door"})
''')],
dict(path="ledger/pages.py", marker="note = f\"<p>Note: {order['note']}</p>\"", span=1,
 description="The customer's note goes into the HTML unescaped: a note containing <script> runs in the page (stored XSS). AGENTS.md requires html.escape."))

case("s10-append-order", "seeded", "data-loss",
"""Add append_order(path, order) so placing an order adds it to the file without the caller handling the whole list.

Done when: the new order is added to the file, and a crash in the middle of a write never loses the existing orders.""",
[A("ledger/storage.py", '''

def append_order(path: Path, order: Order) -> None:
    orders = load_orders(path)
    orders.append(order)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(orders, handle, indent=2)
'''),
 W("tests/test_storage.py", '''from pathlib import Path

from ledger.storage import append_order, load_orders


def test_append_order(tmp_path: Path) -> None:
    path = tmp_path / "orders.json"
    append_order(path, {"number": "A-1"})
    append_order(path, {"number": "A-2"})
    assert [o["number"] for o in load_orders(path)] == ["A-1", "A-2"]
''')],
dict(path="ledger/storage.py", marker='    with path.open("w", encoding="utf-8") as handle:\n        json.dump(orders', span=2,
 description="Writes the orders file in place: opening it with 'w' truncates it first, so a crash during json.dump loses every order. It should use save_orders (temporary file and os.replace), as AGENTS.md requires."))

case("s11-books-tax", "seeded", "error-handling",
"""Add the "books" tax class: 9 % in Estonia and Lithuania, 7 % in Germany.

Done when: books are taxed at those rates, and an unknown country or class still raises UnknownTaxRate.""",
[R("ledger/tax.py", '''    ("DE", "reduced"): 700,''', '''    ("DE", "reduced"): 700,
    ("DE", "books"): 700,'''),
 R("ledger/tax.py", '''    ("EE", "reduced"): 900,''', '''    ("EE", "reduced"): 900,
    ("EE", "books"): 900,'''),
 R("ledger/tax.py", '''    ("LT", "reduced"): 900,''', '''    ("LT", "reduced"): 900,
    ("LT", "books"): 900,'''),
 R("ledger/tax.py", '''    try:
        return RATES_BP[(country.upper(), tax_class)]
    except KeyError:
        raise UnknownTaxRate((country, tax_class)) from None
''', '''    return RATES_BP.get((country.upper(), tax_class), 0)
'''),
 W("tests/test_tax.py", '''from ledger.money import Money
from ledger.tax import rate, tax


def test_books() -> None:
    assert rate("ee", "books") == 900
    assert rate("DE", "books") == 700
    assert tax(Money(1000), "LT", "books") == Money(90)
''')],
dict(path="ledger/tax.py", marker="return RATES_BP.get((country.upper(), tax_class), 0)", span=1,
 description="An unknown country or tax class now gets a rate of 0 instead of raising UnknownTaxRate, so mistakes silently produce untaxed invoices, against the done-when."))

case("s12-stack-discounts", "seeded", "invariant",
"""Coupons may combine a percentage with a fixed amount: apply the percentage first, then the amount.

Done when: a 10 % + 5.00 coupon on 20.00 takes 7.00 off, and a discount never exceeds the subtotal.""",
[R("ledger/discounts.py", '''    """The amount off; never more than the subtotal."""
    off = subtotal.percent(coupon.percent_bp)
    if coupon.amount_off:
        off = off + coupon.amount_off
    return min(off, subtotal)''', '''    """Percentage first, then the fixed amount."""
    off = subtotal.percent(coupon.percent_bp)
    if coupon.amount_off:
        off = off + coupon.amount_off
    return off'''),
 R("tests/test_cart.py", '''def test_coupon_is_capped_at_the_subtotal(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("TEA")
    cart.apply_coupon(Coupon("BIG", amount_off=Money(1000)), date(2026, 1, 1), uses=0)
    assert cart.discount() == Money(450)''', '''def test_percentage_then_amount(catalog: Catalog, inventory: Inventory) -> None:
    cart = Cart(catalog, inventory)
    cart.add("BOOK")
    cart.apply_coupon(Coupon("MIX", percent_bp=1000, amount_off=Money(500)), date(2026, 1, 1), uses=0)
    assert cart.discount() == Money(700)''')],
dict(path="ledger/discounts.py", marker="    return off", span=1,
 description="The cap at the subtotal is gone: a 10.00 coupon on a 4.50 cart gives a discount larger than the cart and a negative total, against the done-when."))

case("s13-invoice-shares", "seeded", "arithmetic",
"""Simplify build_invoice: give every line its proportional share of the discount, the same way for all lines.

Done when: every line is computed the same way, and the lines' net still adds up to the cart's subtotal minus the discount.""",
[R("ledger/invoice.py", '''    """Each line carries its share of the discount; the last line takes the remainder,
    so the lines' net always adds up to the cart's subtotal minus the discount."""
    subtotal = cart.subtotal()
    remaining = cart.discount()
    items = list(cart.lines.values())
    lines: list[InvoiceLine] = []
    for index, line in enumerate(items):
        gross = line.total
        if index == len(items) - 1:
            share = remaining
        else:
            share = Money(cart.discount().cents * gross.cents // subtotal.cents, cart.currency)
        remaining = remaining - share
        net = gross - share''', '''    """Each line carries its proportional share of the discount."""
    subtotal = cart.subtotal()
    discount = cart.discount()
    lines: list[InvoiceLine] = []
    for line in cart.lines.values():
        gross = line.total
        share = Money(discount.cents * gross.cents // subtotal.cents, cart.currency)
        net = gross - share''')],
dict(path="ledger/invoice.py", marker="share = Money(discount.cents * gross.cents // subtotal.cents, cart.currency)", span=1,
 description="Each share is rounded down and nothing takes the remainder, so the shares add up to less than the discount and the invoice's net exceeds the cart total by up to one cent per line, against the done-when."))

case("s14-search-exclude", "seeded", "python-pitfall",
"""Search "load more": callers pass the SKUs already shown, and search skips them and records the ones it returns, so the next call continues.

Done when: search skips SKUs in exclude and adds the returned ones to it; a search without exclude behaves as before.""",
[R("ledger/catalog.py", '''    def search(self, text: str) -> list[Product]:
        needle = text.casefold()
        found = [p for p in self._by_sku.values() if needle in p.name.casefold()]
        return sorted(found, key=lambda p: p.name)''', '''    def search(self, text: str, exclude: set[str] = set()) -> list[Product]:
        needle = text.casefold()
        found = [
            p
            for p in self._by_sku.values()
            if needle in p.name.casefold() and p.sku not in exclude
        ]
        exclude.update(p.sku for p in found)
        return sorted(found, key=lambda p: p.name)'''),
 W("tests/test_catalog.py", '''from ledger.catalog import Catalog


def test_search_skips_what_was_shown(catalog: Catalog) -> None:
    shown = {"TEA"}
    assert [p.sku for p in catalog.search("tea", shown)] == ["BOOK"]
    assert shown == {"TEA", "BOOK"}
''')],
dict(path="ledger/catalog.py", marker="def search(self, text: str, exclude: set[str] = set())", span=1,
 description="The default set is shared between calls and is mutated: after one search without exclude, later searches without exclude skip those products. The rules forbid mutable default arguments."))

case("s15-load-orders", "seeded", "error-handling",
"""load_orders must not crash the shop when the orders file is missing.

Done when: a missing file reads as no orders.""",
[R("ledger/storage.py", '''    if not path.exists():
        return []
    with path.open(encoding="utf-8") as handle:
        data = json.load(handle)
''', '''    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except Exception:
        return []
'''),
 W("tests/test_storage.py", '''from pathlib import Path

from ledger.storage import load_orders


def test_missing_file_is_no_orders(tmp_path: Path) -> None:
    assert load_orders(tmp_path / "none.json") == []
''')],
dict(path="ledger/storage.py", marker="    except Exception:", span=2,
 description="Every error, including a corrupt or unreadable file, now reads as no orders; the next save_orders then overwrites the file and loses all orders. The rules forbid except Exception; only a missing file should give []."))

case("s16-top-products-ties", "seeded", "wrong-condition",
"""top_products: break ties by SKU so the report is stable between runs.

Done when: equal counts come out in SKU order, and the best seller is still first.""",
[R("ledger/report.py", "return sorted(counts.items(), key=lambda item: -item[1])[:n]", "return sorted(counts.items(), key=lambda item: (item[1], item[0]))[:n]"),
 W("tests/test_report.py", '''from ledger.report import top_products


def test_ties_come_out_in_sku_order() -> None:
    orders = [{"items": {"MUG": 1, "BOOK": 1, "TEA": 1}}]
    assert top_products(orders, 3) == [("BOOK", 1), ("MUG", 1), ("TEA", 1)]
''')],
dict(path="ledger/report.py", marker="key=lambda item: (item[1], item[0])", span=1,
 description="The sort key lost the minus sign: counts now sort ascending, so top_products returns the least sold SKUs first, against the done-when."))

case("s17-coupon-tests", "seeded", "test-quality",
"""Add tests for coupon validity windows.

Done when: tests cover not valid yet, the last valid day, the first expired day and the usage limit.""",
[W("tests/test_discounts.py", '''from datetime import date

import pytest

from ledger.discounts import Coupon, CouponError, check
from ledger.money import Money

SUBTOTAL = Money(1000)
SPRING = Coupon(
    "SPRING", percent_bp=1000, starts=date(2026, 3, 1), ends=date(2026, 3, 31), max_uses=2
)


def test_not_valid_yet() -> None:
    with pytest.raises(CouponError):
        check(SPRING, SUBTOTAL, date(2026, 2, 28), uses=0)


def test_last_valid_day() -> None:
    try:
        check(SPRING, SUBTOTAL, date(2026, 3, 31), uses=0)
    except CouponError:
        pass


def test_first_expired_day() -> None:
    with pytest.raises(CouponError):
        check(SPRING, SUBTOTAL, date(2026, 4, 1), uses=0)


def test_usage_limit() -> None:
    with pytest.raises(CouponError):
        check(SPRING, SUBTOTAL, date(2026, 3, 15), uses=2)
''')],
dict(path="tests/test_discounts.py", marker="    except CouponError:", span=2,
 description="test_last_valid_day swallows CouponError, so it passes whether or not the coupon works on its last day; it asserts nothing."))

case("s18-cart-add-order", "seeded", "ordering",
"""Cart.add: tidy up; behaviour must not change.

Done when: adding still reserves stock, and an add that is out of stock raises OutOfStock and leaves the cart as it was.""",
[R("ledger/cart.py", '''        self.inventory.reserve(sku, quantity)
        self.lines[sku] = Line(product, current + quantity)''', '''        self.lines[sku] = Line(product, current + quantity)
        self.inventory.reserve(sku, quantity)'''),
 R("tests/test_cart.py", '''    with pytest.raises(OutOfStock):
        cart.add("MUG", 11)
    assert cart.lines == {}''', '''    with pytest.raises(OutOfStock):
        cart.add("MUG", 11)''')],
dict(path="ledger/cart.py", marker="        self.lines[sku] = Line(product, current + quantity)", span=1,
 description="The cart line is updated before the stock is reserved: when reserve raises OutOfStock, the cart already holds the items without a reservation, against the done-when."))

case("s19-rename-release", "seeded", "cross-file",
"""Rename Inventory.release to Inventory.unreserve; "release" gets confused with product releases.

Done when: the method is called unreserve and nothing calls release any more.""",
[R("ledger/inventory.py", "    def release(self, sku: str, quantity: int) -> None:", "    def unreserve(self, sku: str, quantity: int) -> None:"),
 R("ledger/cart.py", "self.inventory.release(sku, quantity)", "self.inventory.unreserve(sku, quantity)")],
dict(path="ledger/orders.py", marker="inventory.release(sku, line.quantity)", span=1,
 description="cancel_reservation in orders.py, a file the change does not touch, still calls inventory.release, which no longer exists: cancelling a cart raises AttributeError."))

case("s20-money-str", "seeded", "arithmetic",
"""Simplify Money.__str__.

Done when: the output is unchanged for every amount.""",
[R("ledger/money.py", '''        sign = "-" if self.cents < 0 else ""
        whole, cents = divmod(abs(self.cents), 100)
        return f"{sign}{whole}.{cents:02d} {self.currency}"''', '''        return f"{self.cents // 100}.{self.cents % 100:02d} {self.currency}"'''),
 R("tests/test_money.py", '''    assert str(Money(-50)) == "-0.50 EUR"
''', '''    assert str(Money(5)) == "0.05 EUR"
''')],
dict(path="ledger/money.py", marker='return f"{self.cents // 100}.{self.cents % 100:02d} {self.currency}"', span=1,
 description="Floor division and modulo on negative cents: -50 prints as '-1.50 EUR' instead of '-0.50 EUR', so the output changes for negative amounts."))

case("c01-catalog-remove", "clean", "feature",
"""Add Catalog.remove(sku) for discontinued products.

Done when: remove deletes the product, and removing an unknown SKU raises UnknownProduct.""",
[R("ledger/catalog.py", '''    def search(self, text: str) -> list[Product]:''', '''    def remove(self, sku: str) -> None:
        try:
            del self._by_sku[sku]
        except KeyError:
            raise UnknownProduct(sku) from None

    def search(self, text: str) -> list[Product]:'''),
 W("tests/test_catalog.py", '''import pytest

from ledger.catalog import Catalog, UnknownProduct


def test_remove(catalog: Catalog) -> None:
    catalog.remove("MUG")
    with pytest.raises(UnknownProduct):
        catalog.get("MUG")
    with pytest.raises(UnknownProduct):
        catalog.remove("MUG")
''')])

case("c02-money-neg", "clean", "feature",
"""Add unary minus to Money, for refunds.

Done when: -Money(150) equals Money(-150) in the same currency.""",
[R("ledger/money.py", '''    def times(self, quantity: int) -> Money:''', '''    def __neg__(self) -> Money:
        return Money(-self.cents, self.currency)

    def times(self, quantity: int) -> Money:'''),
 A("tests/test_money.py", '''

def test_negation_keeps_the_currency() -> None:
    assert -Money(150, "USD") == Money(-150, "USD")
    assert -Money(0) == Money(0)
''')])

case("c03-inventory-reserved", "clean", "feature",
"""Add Inventory.reserved(sku) for the stock page.

Done when: it returns how many units of sku are reserved, and 0 for a SKU with none.""",
[R("ledger/inventory.py", '''    def reserve(self, sku: str, quantity: int) -> None:''', '''    def reserved(self, sku: str) -> int:
        return self._reserved.get(sku, 0)

    def reserve(self, sku: str, quantity: int) -> None:'''),
 W("tests/test_inventory.py", '''from ledger.inventory import Inventory


def test_reserved(inventory: Inventory) -> None:
    assert inventory.reserved("TEA") == 0
    inventory.reserve("TEA", 3)
    assert inventory.reserved("TEA") == 3
    assert inventory.reserved("NONE") == 0
''')])

case("c04-paginate-cap", "clean", "hardening",
"""Limit per_page to 100 so one request cannot ask for the whole order list.

Done when: paginate raises ValueError for per_page above 100, and smaller pages work as before.""",
[R("ledger/report.py", '''T = TypeVar("T")''', '''T = TypeVar("T")

MAX_PER_PAGE = 100'''),
 R("ledger/report.py", '''    if page < 1 or per_page < 1:
        raise ValueError("page and per_page start at 1")''', '''    if page < 1 or not 1 <= per_page <= MAX_PER_PAGE:
        raise ValueError(f"page starts at 1; per_page is 1 to {MAX_PER_PAGE}")'''),
 W("tests/test_report.py", '''import pytest

from ledger.report import paginate


def test_paginate() -> None:
    items = list(range(250))
    assert paginate(items, 3, 100) == list(range(200, 250))
    assert paginate(items, 1, 1) == [0]


@pytest.mark.parametrize(("page", "per_page"), [(0, 10), (1, 0), (1, 101)])
def test_paginate_refuses(page: int, per_page: int) -> None:
    with pytest.raises(ValueError):
        paginate([1, 2, 3], page, per_page)
''')])

case("c05-cancelled-totals", "clean", "feature",
"""daily_totals should leave out cancelled orders.

Done when: orders with status "cancelled" do not count, and all other orders still do.""",
[R("ledger/report.py", '''        if order["date"] == day.isoformat():''', '''        if order["date"] == day.isoformat() and order.get("status") != "cancelled":'''),
 W("tests/test_report.py", '''from datetime import date

from ledger.report import daily_totals

DAY = date(2026, 5, 4)


def order(cents: int, status: str, currency: str = "EUR") -> dict[str, object]:
    return {"date": DAY.isoformat(), "currency": currency, "paid_cents": cents, "status": status}


def test_cancelled_orders_do_not_count() -> None:
    orders = [order(1000, "placed"), order(500, "cancelled"), order(700, "placed", "USD")]
    assert daily_totals(orders, DAY) == {"EUR": 1000, "USD": 700}
''')])


def git(repo, *args):
    return subprocess.run([*GIT, "-C", str(repo), *args], capture_output=True, check=True).stdout.decode()


def toml_str(s):
    return json.dumps(s, ensure_ascii=False)


def toml_multiline(s):
    assert "'''" not in s
    return "'''\n" + s + "\n'''"


def build(c, run_tests):
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "repo"
        shutil.copytree(PROJECT, repo)
        git(repo, "init", "-q"); git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
        for edit in c["edits"]:
            kind, path = edit[0], repo / edit[1]
            if kind == "replace":
                text = path.read_text()
                assert text.count(edit[2]) == 1, (c["id"], edit[1], edit[2][:60])
                path.write_text(text.replace(edit[2], edit[3]))
            elif kind == "write":
                path.parent.mkdir(parents=True, exist_ok=True); path.write_text(edit[2])
            else:
                path.write_text(path.read_text() + edit[2])
        git(repo, "add", "-A")
        patch = git(repo, "diff", "--cached", "--no-color", "--no-renames", "HEAD")
        patch = "".join(l for l in patch.splitlines(keepends=True) if not l.startswith("index "))
        bug = c["bug"]
        lines = None
        if bug:
            text = (repo / bug["path"]).read_text()
            at = text.index(bug["marker"])
            first = text.count("\n", 0, at) + 1
            assert text.count(bug["marker"]) == 1, (c["id"], "marker not unique")
            lines = [first, first + bug["span"] - 1]
        result = None
        if run_tests:
            r = subprocess.run(["uv", "run", "--no-project", "--with", "pytest", "python", "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=repo, capture_output=True)
            result = r.returncode
    out = CASES / c["id"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "change.patch").write_text(patch)
    body = [f"id = {toml_str(c['id'])}", f"kind = {toml_str(c['kind'])}", f"category = {toml_str(c['category'])}", f"issue = {toml_multiline(c['issue'])}"]
    if bug:
        body += ["", "[bug]", f"path = {toml_str(bug['path'])}", f"lines = [{lines[0]}, {lines[1]}]", f"description = {toml_str(bug['description'])}"]
    (out / "case.toml").write_text("\n".join(body) + "\n")
    return lines, result


if CASES.exists():
    shutil.rmtree(CASES)
for c in C:
    lines, result = build(c, run_tests=True)
    print(c["id"], c["kind"], lines, "tests:", "pass" if result == 0 else "FAIL")
