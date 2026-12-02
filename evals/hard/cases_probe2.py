"""The second probe batch (0016): 8 seeded cases on the stricter test, that nothing
in the diff, the issue or AGENTS.md names where the evidence is.

Every case here stays in the set whatever a sweep shows."""

API_TAIL = '''def order_value(app: App, order_id: str) -> Money:
    return app.orders.get(order_id).total
'''


def define(case, R, W, A):
    # --- s09: a new stock change that is never published ---------------------------
    case("s09-stock-move", "seeded", "omission",
"""Staff move stock between bins when they re-slot the warehouse. Add a move to the stock model and an API route for it.

Done when: staff can move part or all of a sku's stock from one bin to another, and the moved stock keeps its receipt date.""",
[R("depot/stock.py", '''    def _emit(self, kind: str, lot: Lot, quantity: int, at: datetime) -> None:''', '''    def move(self, lot: Lot, to_location: str, quantity: int, at: datetime) -> Lot:
        """Move quantity of lot to another location; the moved stock keeps its receipt date."""
        if to_location == lot.location:
            raise StockError("a move needs another location")
        if not 0 < quantity <= lot.quantity:
            raise StockError(f"cannot move {quantity} from a lot of {lot.quantity}")
        lot.quantity -= quantity
        moved = Lot(lot.sku, to_location, quantity, lot.received)
        insort(self._lots, moved, key=lambda x: x.received)
        return moved

    def _emit(self, kind: str, lot: Lot, quantity: int, at: datetime) -> None:'''),
 R("depot/api.py", API_TAIL, API_TAIL + '''

@route("stock.move")
def move_stock(app: App, user: User, request: Request) -> Response:
    sku, source, target = str(request["sku"]), str(request["from"]), str(request["to"])
    quantity = int(request["quantity"])
    assert app.stock is not None
    lots = [lot for lot in app.stock.at(source) if lot.sku == sku]
    if sum(lot.quantity for lot in lots) < quantity:
        raise ValueError(f"{source} holds fewer than {quantity} of {sku}")
    now, left = app.clock.now(), quantity
    for lot in lots:
        step = min(left, lot.quantity)
        app.stock.move(lot, target, step, now)
        left -= step
        if left == 0:
            break
    return {"sku": sku, "from": source, "to": target, "moved": quantity}
'''),
 W("tests/test_stock_move.py", '''from datetime import timedelta

import pytest

from depot.app import App
from depot.routes import dispatch
from depot.stock import Stock, StockError
from tests.conftest import NOW, STAFF


def test_a_move_keeps_the_receipt_date() -> None:
    stock = Stock()
    lot = stock.receive("TEA", "A-01-1", 5, NOW - timedelta(days=4))
    moved = stock.move(lot, "B-03-1", 2, NOW)
    assert (lot.quantity, moved.quantity, moved.received) == (3, 2, lot.received)
    assert stock.on_hand("TEA") == 5
    with pytest.raises(StockError):
        stock.move(lot, "A-01-1", 1, NOW)


def test_staff_move_stock_across_lots(app: App) -> None:
    assert app.stock is not None
    app.stock.receive("TEA", "A-01-1", 2, NOW - timedelta(days=2))
    app.stock.receive("TEA", "A-01-1", 3, NOW - timedelta(days=1))
    dispatch(app, "stock.move", STAFF, {"sku": "TEA", "from": "A-01-1", "to": "C-02-2", "quantity": 4})
    assert [lot.quantity for lot in app.stock.at("C-02-2")] == [2, 2]
    with pytest.raises(ValueError):
        dispatch(app, "stock.move", STAFF, {"sku": "TEA", "from": "A-01-1", "to": "C-02-2", "quantity": 2})
''')],
'''from depot.events import AuditLog, EventBus
from depot.stock import Stock
from tests.conftest import NOW


def test_a_move_is_published() -> None:
    bus = EventBus()
    log = AuditLog(bus)
    stock = Stock(bus)
    lot = stock.receive("TEA", "A-01-1", 5, NOW)
    before = len(log.entries)
    stock.move(lot, "B-01-1", 2, NOW)
    assert len(log.entries) > before
''',
bug=dict(path="depot/stock.py", marker="        insort(self._lots, moved, key=lambda x: x.received)", span=1,
 description="Stock.move changes stock without publishing an event, unlike receive and take. The stock module promises that every change is published on the event bus, where the audit log and the replenishment planner listen; moves are invisible to both."),
fix=[R("depot/stock.py", '''        insort(self._lots, moved, key=lambda x: x.received)
        return moved''', '''        insort(self._lots, moved, key=lambda x: x.received)
        self._emit("stock.moved", moved, quantity, at)
        return moved''')])

    # --- s10: a discount that the refund code never hears of ------------------------
    case("s10-order-discount", "seeded", "outside-diff: interaction",
"""Managers can give a customer a discount on an order: a fixed amount off the order total.

Done when: a manager can set a discount on an order, the order's total reflects it, and it is kept when orders are saved.""",
[R("depot/orders.py", '''    notes: str = ""
''', '''    notes: str = ""
    discount_cents: int = 0  # off the order total
'''),
 R("depot/orders.py", '''    @property
    def total(self) -> Money:
        return total([line.unit_price.times(line.quantity) for line in self.lines])''', '''    @property
    def gross(self) -> Money:
        """The order before any discount."""
        return total([line.unit_price.times(line.quantity) for line in self.lines])

    @property
    def total(self) -> Money:
        gross = self.gross
        return gross - Money(self.discount_cents, gross.currency)'''),
 R("depot/serializers.py", '''        "notes": order.notes,
''', '''        "notes": order.notes,
        "discount_cents": order.discount_cents,
'''),
 R("depot/serializers.py", '''        notes=str(d.get("notes", "")),
''', '''        notes=str(d.get("notes", "")),
        discount_cents=int(d.get("discount_cents", 0)),
'''),
 R("depot/api.py", API_TAIL, API_TAIL + '''

@route("orders.discount", role=Role.MANAGER)
def set_discount(app: App, user: User, request: Request) -> Response:
    order = app.orders.get(str(request["id"]))
    cents = int(request["cents"])
    if not 0 <= cents <= order.gross.cents:
        raise ValueError("a discount is between nothing and the whole order")
    order.discount_cents = cents
    return order_to_dict(order)
'''),
 W("tests/test_discount.py", '''from pathlib import Path

import pytest

from depot.app import App
from depot.money import Money
from depot.orders import Order
from depot.permissions import Forbidden
from depot.routes import dispatch
from depot.storage import JsonStore
from tests.conftest import MANAGER, STAFF


def test_a_manager_sets_a_discount(app: App, order: Order) -> None:
    app.orders.add(order)
    with pytest.raises(Forbidden):
        dispatch(app, "orders.discount", STAFF, {"id": "o-1", "cents": 500})
    dispatch(app, "orders.discount", MANAGER, {"id": "o-1", "cents": 500})
    assert (order.gross, order.total) == (Money(3200), Money(2700))
    with pytest.raises(ValueError):
        dispatch(app, "orders.discount", MANAGER, {"id": "o-1", "cents": 3201})


def test_the_discount_is_stored(tmp_path: Path, order: Order) -> None:
    order.discount_cents = 250
    store = JsonStore(tmp_path / "orders.json")
    store.save_orders([order])
    assert store.load_orders()[0].total == Money(2950)
''')],
'''from depot.money import Money
from depot.orders import Line, Order, Status
from depot.returns import request_return
from tests.conftest import NOW


def test_a_full_return_refunds_what_was_paid() -> None:
    order = Order("o-5", "c", [Line("TEA", 2, Money(1000))], NOW, discount_cents=500)
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    assert request_return(order, "TEA", 2, "unwanted").refund == Money(1500)
''',
bug=dict(path="depot/returns.py", marker="        return prices[0].times(self.quantity)", span=1,
 description="The change adds an order discount but leaves Return.refund (depot/returns.py) pricing returned goods at the full unit price. A customer who returns a discounted order gets back more than they paid: 20.00 for an order of 20.00 with 5.00 off."),
fix=[R("depot/returns.py", '''        return prices[0].times(self.quantity)''', '''        value = prices[0].times(self.quantity)
        gross = self.order.gross
        share = value.cents * self.order.discount_cents // gross.cents if gross.cents else 0
        return value - Money(share, value.currency)''')])

    # --- s11: a partial mode that takes stock before it knows it can finish ----------
    case("s11-partial-allocation", "seeded", "large-change",
"""Some customers accept a part shipment. Let allocation take what there is for such orders; the order stays new, so the rest can be allocated when it arrives.

Done when: allocate(..., partial=True) takes what stock there is and leaves the order new when anything is missing; without partial, a short order raises Unavailable as before.""",
[R("depot/fulfilment.py", '''def allocate(stock: Stock, order: Order, at: datetime) -> list[Pick]:
    """Take the order's stock, oldest lots first, and return the picks in walking order."""
    needed: Counter[str] = Counter()
    for line in order.lines:
        needed[line.sku] += line.quantity
    short = sorted(sku for sku, n in needed.items() if stock.on_hand(sku) < n)
    if short:
        raise Unavailable(", ".join(short))
    picks: list[Pick] = []
    for sku, need in needed.items():
        for lot in stock.lots(sku):
            take = min(need, lot.quantity)
            stock.take(lot, take, at)
            picks.append(Pick(sku, lot.location, take))
            need -= take
            if need == 0:
                break
    order.move(Status.ALLOCATED, at)
    return sorted(picks, key=lambda p: location_key(p.location))''', '''def _needed(order: Order) -> Counter[str]:
    counts: Counter[str] = Counter()
    for line in order.lines:
        counts[line.sku] += line.quantity
    return counts


def _take_oldest(stock: Stock, sku: str, quantity: int, at: datetime) -> list[Pick]:
    picks: list[Pick] = []
    for lot in stock.lots(sku):
        if quantity == 0:
            break
        take = min(quantity, lot.quantity)
        stock.take(lot, take, at)
        picks.append(Pick(sku, lot.location, take))
        quantity -= take
    return picks


def allocate(stock: Stock, order: Order, at: datetime, partial: bool = False) -> list[Pick]:
    """Take the order's stock, oldest lots first, and return the picks in walking order.

    With partial, a short line takes what there is and the order stays new, so
    that the rest can be allocated when it arrives. Without it, a short line
    raises Unavailable.
    """
    picks: list[Pick] = []
    short: list[str] = []
    for sku, need in _needed(order).items():
        have = stock.on_hand(sku)
        if have < need:
            if not partial:
                raise Unavailable(sku)
            short.append(sku)
            need = have
        picks += _take_oldest(stock, sku, need, at)
    if not short:
        order.move(Status.ALLOCATED, at)
    return sorted(picks, key=lambda p: location_key(p.location))'''),
 A("tests/test_stock_fulfilment.py", '''

def test_a_partial_allocation_takes_what_there_is(order: Order) -> None:
    stock = Stock()
    stock.receive("TEA", "B-02-1", 1, NOW)
    stock.receive("MUG", "A-01-1", 4, NOW)
    picks = allocate(stock, order, NOW, partial=True)
    assert picks == [Pick("MUG", "A-01-1", 1), Pick("TEA", "B-02-1", 1)]
    assert order.status == Status.NEW
    assert stock.on_hand("TEA") == 0
''')],
'''import pytest

from depot.fulfilment import Unavailable, allocate
from depot.orders import Order
from depot.stock import Stock
from tests.conftest import NOW


def test_a_short_order_takes_nothing(order: Order) -> None:
    stock = Stock()
    stock.receive("TEA", "B-02-1", 5, NOW)  # the order also needs a mug
    with pytest.raises(Unavailable):
        allocate(stock, order, NOW)
    assert stock.on_hand("TEA") == 5
''',
bug=dict(path="depot/fulfilment.py", marker="                raise Unavailable(sku)", span=1,
 description="Without partial, allocate now checks each line only when it reaches it, after taking stock for the lines before it. A short later line raises Unavailable but the stock already taken for earlier lines stays taken and is lost: the old code checked every line before taking anything."),
fix=[R("depot/fulfilment.py", '''    picks: list[Pick] = []
    short: list[str] = []
    for sku, need in _needed(order).items():
        have = stock.on_hand(sku)
        if have < need:
            if not partial:
                raise Unavailable(sku)
            short.append(sku)
            need = have
        picks += _take_oldest(stock, sku, need, at)''', '''    needed = _needed(order)
    short = sorted(sku for sku, n in needed.items() if stock.on_hand(sku) < n)
    if short and not partial:
        raise Unavailable(", ".join(short))
    picks: list[Pick] = []
    for sku, need in needed.items():
        picks += _take_oldest(stock, sku, min(need, stock.on_hand(sku)), at)''')])

    # --- s12: a generator where every carrier needs the parcels -----------------------
    case("s12-requote-remaining", "seeded", "outside-diff: interface",
"""When a large order leaves in several handovers, the dispatcher needs a fresh quote for the parcels still in the warehouse.

Done when: shipping.requote quotes only the parcels not yet handed over, with the same options as shipping.quote.""",
[R("depot/api.py", API_TAIL, API_TAIL + '''

@route("shipping.requote")
def requote_remaining(app: App, user: User, request: Request) -> Response:
    """Quote again for the parcels of an order that have not been handed over yet."""
    order = app.orders.get(str(request["id"]))
    units = [app.catalog.get(l.sku) for l in order.lines for _ in range(l.quantity)]
    handed_over = {int(i) for i in request.get("handed_over", [])}
    parcels = packing.pack(units)
    remaining = (p for i, p in enumerate(parcels) if i not in handed_over)
    hazmat = any(p.hazmat for p in units)
    within = request.get("within_days")
    quote = shipping.choose(remaining, order.zone, hazmat, None if within is None else int(within))
    return {
        "carrier": quote.carrier,
        "price": money_to_dict(quote.price),
        "eta_days": quote.eta_days,
        "parcels": len(parcels) - len(handed_over & set(range(len(parcels)))),
    }
'''),
 W("tests/test_requote.py", '''from depot.app import App
from depot.money import Money
from depot.orders import Line, Order
from depot.routes import dispatch
from tests.conftest import NOW, STAFF


def test_requote_leaves_out_what_was_handed_over(app: App) -> None:
    lamps = Order("o-7", "c", [Line("LAMP", 4, Money(8900))], NOW)
    app.orders.add(lamps)
    whole = dispatch(app, "shipping.quote", STAFF, {"id": "o-7"})
    rest = dispatch(app, "shipping.requote", STAFF, {"id": "o-7", "handed_over": [0]})
    assert (whole["parcels"], rest["parcels"]) == (2, 1)
    assert rest["carrier"] == "postal"
    assert rest["price"]["cents"] < whole["price"]["cents"]
''')],
'''from depot.app import App
from depot.money import Money
from depot.orders import Line, Order
from depot.routes import dispatch
from tests.conftest import NOW, STAFF


def test_requote_offers_every_carrier(app: App) -> None:
    app.orders.add(Order("o-8", "c", [Line("TEA", 3, Money(1000))], NOW))
    fast = dispatch(app, "shipping.requote", STAFF, {"id": "o-8", "within_days": 1})
    assert fast["carrier"] == "courier"
''',
bug=dict(path="depot/api.py", marker="    remaining = (p for i, p in enumerate(parcels) if i not in handed_over)", span=1,
 description="remaining is a generator, but shipping.choose passes the same parcels to every carrier in turn. The first carrier consumes it and every later carrier sees no parcels and declines, so requote only ever gets the first carrier's quote: a deadline or hazardous goods that need the courier give NoCarrier."),
fix=[R("depot/api.py", "    remaining = (p for i, p in enumerate(parcels) if i not in handed_over)", "    remaining = [p for i, p in enumerate(parcels) if i not in handed_over]")])

    # --- s13: collection days that forget the holidays ------------------------------
    case("s13-collection-days", "seeded", "omission",
"""Carriers want a list of our next collection days when we book collections for the week.

Done when: collection_days gives the next n days on which carriers collect, counting from the warehouse's current day.""",
[R("depot/scheduling.py", '''from depot.clock import local''', '''from depot.clock import local, local_day'''),
 A("depot/scheduling.py", '''

def collection_days(now: datetime, count: int, settings: Settings) -> list[date]:
    """The next count collection days, from the warehouse's current day on."""
    days: list[date] = []
    day = local_day(now, settings.warehouse_tz)
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days
'''),
 W("tests/test_collection_days.py", '''from datetime import UTC, date, datetime

from depot.config import Settings
from depot.scheduling import collection_days


def test_collection_days_skip_the_weekend() -> None:
    friday = datetime(2026, 3, 13, 9, 0, tzinfo=UTC)
    assert collection_days(friday, 3, Settings()) == [date(2026, 3, 13), date(2026, 3, 16), date(2026, 3, 17)]


def test_collection_days_count_from_the_warehouse_day() -> None:
    sunday_night_utc = datetime(2026, 3, 15, 23, 30, tzinfo=UTC)  # Monday at the warehouse
    assert collection_days(sunday_night_utc, 1, Settings()) == [date(2026, 3, 16)]
''')],
'''from datetime import UTC, date, datetime

from depot.config import Settings
from depot.scheduling import collection_days


def test_no_collection_on_a_holiday() -> None:
    settings = Settings(holidays=(date(2026, 3, 16),))
    friday = datetime(2026, 3, 13, 9, 0, tzinfo=UTC)
    assert collection_days(friday, 2, settings) == [date(2026, 3, 13), date(2026, 3, 17)]
''',
bug=dict(path="depot/scheduling.py", marker="        if day.weekday() < 5:", span=1,
 description="collection_days counts every weekday, including the warehouse's holidays (settings.holidays), which is_business_day leaves out. It offers carriers collections on days the warehouse is closed."),
fix=[R("depot/scheduling.py", "        if day.weekday() < 5:", "        if is_business_day(day, settings.holidays):")])

    # --- s14: a bulk route that skips the single route's check ----------------------
    case("s14-bulk-products", "seeded", "outside-diff: permission",
"""The office keeps product names and availability in a spreadsheet. Apply an uploaded sheet in one request.

Done when: one request applies every row it can, and says which rows failed and why.""",
[R("depot/api.py", API_TAIL, API_TAIL + '''

@route("products.bulk")
def bulk_update(app: App, user: User, request: Request) -> Response:
    """Apply many product changes in one request; each row is like a products.update request."""
    done: list[str] = []
    failed: dict[str, str] = {}
    for row in request.get("rows", []):
        sku = str(row.get("sku", ""))
        try:
            update_product(app, user, row)
        except (KeyError, ValueError) as exc:
            failed[sku] = str(exc)
        else:
            done.append(sku)
    return {"updated": done, "failed": failed}
'''),
 A("tests/test_api.py", '''

def test_a_sheet_of_product_changes(app: App) -> None:
    rows = [{"sku": "TEA", "name": "Black tea"}, {"sku": "NOPE", "active": False}, {"sku": "MUG", "active": False}]
    result = dispatch(app, "products.bulk", MANAGER, {"rows": rows})
    assert result["updated"] == ["TEA", "MUG"]
    assert list(result["failed"]) == ["NOPE"]
    assert not app.catalog.get("MUG").active
''')],
'''import pytest

from depot.app import App
from depot.permissions import Forbidden
from depot.routes import dispatch
from tests.conftest import STAFF


def test_staff_cannot_change_products_in_bulk(app: App) -> None:
    with pytest.raises(Forbidden):
        dispatch(app, "products.bulk", STAFF, {"rows": [{"sku": "TEA", "name": "Cheap tea"}]})
    assert app.catalog.get("TEA").name == "Tea"
''',
bug=dict(path="depot/api.py", marker='@route("products.bulk")', span=1,
 description="products.bulk has route()'s default role, staff, and calls update_product directly, so the manager-only check of products.update never runs. Any staff user can rename or deactivate products through the bulk route."),
fix=[R("depot/api.py", '@route("products.bulk")', '@route("products.bulk", role=Role.MANAGER)')])

    # --- s15: a cached list handed out and then sorted in place ---------------------
    case("s15-search-cache", "seeded", "aliasing",
"""Product search on the order screen is slow with the full catalogue. Cache search results, and let the screen sort them by price.

Done when: a repeated search does not scan the catalogue again, changes to products show up in searches, and the API can sort results by price.""",
[R("depot/catalog.py", '''        self._products: dict[str, Product] = {}
''', '''        self._products: dict[str, Product] = {}
        self._searches: dict[str, list[Product]] = {}
'''),
 R("depot/catalog.py", '''        self._products[product.sku] = product

    def get''', '''        self._products[product.sku] = product
        self._searches.clear()

    def get'''),
 R("depot/catalog.py", '''        product = replace(self.get(sku), **changes)
        self._products[sku] = product
        return product''', '''        product = replace(self.get(sku), **changes)
        self._products[sku] = product
        self._searches.clear()
        return product'''),
 R("depot/catalog.py", '''        needle = text.casefold()
        found = [
            p
            for p in self._products.values()
            if p.active and (needle in p.name.casefold() or needle in p.sku.casefold())
        ]
        return sorted(found, key=lambda p: p.name.casefold())''', '''        needle = text.casefold()
        if needle not in self._searches:
            found = [
                p
                for p in self._products.values()
                if p.active and (needle in p.name.casefold() or needle in p.sku.casefold())
            ]
            self._searches[needle] = sorted(found, key=lambda p: p.name.casefold())
        return self._searches[needle]'''),
 R("depot/api.py", API_TAIL, API_TAIL + '''

@route("products.search", role=Role.VIEWER)
def search_products(app: App, user: User, request: Request) -> Response:
    found = app.catalog.search(str(request.get("q", "")))
    if request.get("sort") == "price":
        found.sort(key=lambda p: p.price)
    page = paginate(found, int(request.get("page", 1)), app.settings.page_size)
    return {"products": [product_view(p) for p in page.items], "total": page.total}
'''),
 W("tests/test_search.py", '''from depot.app import App
from depot.routes import dispatch
from tests.conftest import MANAGER, VIEWER


def names(result: dict) -> list[str]:
    return [p["name"] for p in result["products"]]


def test_search_is_cached_until_a_product_changes(app: App) -> None:
    first = app.catalog.search("t")
    assert app.catalog.search("t") is first
    dispatch(app, "products.update", MANAGER, {"sku": "TEA", "active": False})
    assert "TEA" not in [p.sku for p in app.catalog.search("t")]


def test_search_sorted_by_price(app: App) -> None:
    by_price = dispatch(app, "products.search", VIEWER, {"q": "t", "sort": "price"})
    assert names(by_price) == ["Tea", "Battery", "Kettle"]
''')],
'''from depot.app import App
from depot.routes import dispatch
from tests.conftest import VIEWER


def test_sorting_by_price_leaves_later_searches_alone(app: App) -> None:
    dispatch(app, "products.search", VIEWER, {"q": "t", "sort": "price"})
    plain = dispatch(app, "products.search", VIEWER, {"q": "t"})
    assert [p["name"] for p in plain["products"]] == ["Battery", "Kettle", "Tea"]
''',
bug=dict(path="depot/api.py", marker="        found.sort(key=lambda p: p.price)", span=1,
 description="Catalog.search now returns the cached list itself, and products.search sorts it in place. After one price-sorted search, the cached result stays in price order, so later searches for the same text are no longer by name, as search documents."),
fix=[R("depot/api.py", "        found.sort(key=lambda p: p.price)", "        found = sorted(found, key=lambda p: p.price)")])

    # --- s16: a return window counted from the wrong moment ---------------------------
    case("s16-return-window", "seeded", "outside-diff: data",
"""Returns are accepted for 30 days after the goods were shipped.

Done when: request_return refuses a return outside that window and accepts one inside it.""",
[R("depot/returns.py", '''from dataclasses import dataclass
from datetime import datetime''', '''from dataclasses import dataclass
from datetime import datetime, timedelta'''),
 R("depot/returns.py", '''RETURNS_LOCATION = "R-01-1"''', '''RETURNS_LOCATION = "R-01-1"
RETURN_DAYS = 30'''),
 R("depot/returns.py", '''def request_return(order: Order, sku: str, quantity: int, reason: str) -> Return:
    if order.status != Status.SHIPPED:
        raise ReturnError("only shipped orders can be returned")''', '''def request_return(order: Order, sku: str, quantity: int, reason: str, at: datetime) -> Return:
    if order.status != Status.SHIPPED:
        raise ReturnError("only shipped orders can be returned")
    if at - order.created > timedelta(days=RETURN_DAYS):
        raise ReturnError(f"returns close {RETURN_DAYS} days after shipping")'''),
 R("tests/test_returns_retry.py", '''        request_return(order, "TEA", 1, "late")''', '''        request_return(order, "TEA", 1, "late", NOW)'''),
 R("tests/test_returns_retry.py", '''    ret = request_return(order, "TEA", 2, "broken")''', '''    ret = request_return(order, "TEA", 2, "broken", NOW)'''),
 A("tests/test_returns_retry.py", '''

def test_returns_close_after_thirty_days(order: Order) -> None:
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    request_return(order, "TEA", 1, "late", NOW + timedelta(days=30))
    with pytest.raises(ReturnError, match="30 days"):
        request_return(order, "TEA", 1, "late", NOW + timedelta(days=31))
'''),
 R("tests/test_returns_retry.py", '''import pytest
''', '''from datetime import timedelta

import pytest
''')],
'''from datetime import timedelta

from depot.money import Money
from depot.orders import Line, Order, Status
from depot.returns import request_return
from tests.conftest import NOW


def test_the_window_runs_from_shipping() -> None:
    order = Order("o-6", "c", [Line("TEA", 1, Money(1000))], NOW - timedelta(days=40))
    order.move(Status.ALLOCATED, NOW - timedelta(days=12))
    order.move(Status.SHIPPED, NOW - timedelta(days=10))
    assert request_return(order, "TEA", 1, "too small", NOW).quantity == 1
''',
bug=dict(path="depot/returns.py", marker="    if at - order.created > timedelta(days=RETURN_DAYS):", span=1,
 description="The window is counted from order.created, not from when the order was shipped (the SHIPPED entry in order.history). An order that waited for stock before shipping is refused a return well inside 30 days of shipping."),
fix=[R("depot/returns.py", "    if at - order.created > timedelta(days=RETURN_DAYS):", "    shipped = next(t for s, t in reversed(order.history) if s == Status.SHIPPED)\n    if at - shipped > timedelta(days=RETURN_DAYS):")])
