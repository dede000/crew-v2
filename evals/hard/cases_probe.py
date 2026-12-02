"""The probe batch (0016): 8 seeded and 4 clean cases, one lever each.

Every case here stays in the set whatever a sweep shows."""


def define(case, R, W, A):
    # --- s01: a unit that only the rate table's own definition explains -------------
    case("s01-freight-carrier", "seeded", "outside-diff: unit",
"""Add the freight carrier for heavy parcels.

Their rate card: 29.00 up to 30 kg, 39.00 up to 60 kg, 59.00 up to 100 kg. Zone multipliers 1.0, 1.0, 1.1, 1.2, 1.3 and 1.5 for zones 1 to 6, no remote surcharge, 7 % fuel surcharge, no hazardous goods. Delivery in 3 business days.

Done when: shipping quotes include freight wherever it can carry the parcels.""",
[W("depot/freight.py", '''"""The freight carrier, for heavy parcels."""

from __future__ import annotations

from depot.carriers import TableCarrier, register
from depot.pricing import RateTable

FREIGHT = register(
    TableCarrier(
        "freight",
        RateTable(
            brackets=((30_000, 2900), (60_000, 3900), (100_000, 5900)),
            zone_bp=(10_000, 10_000, 11_000, 12_000, 13_000, 15_000),
            remote_cents=0,
            hazmat_cents=None,
            fuel_bp=7,
        ),
        eta_days=3,
    )
)
'''),
 R("depot/shipping.py", '''from depot.carriers import CARRIERS, CarrierError, Quote
from depot.packing import Parcel
''', '''from depot import freight  # noqa: F401  registers the freight carrier
from depot.carriers import CARRIERS, CarrierError, Quote
from depot.packing import Parcel
'''),
 W("tests/test_freight.py", '''from depot.app import App
from depot.packing import pack
from depot.shipping import quotes


def test_freight_quotes_ordinary_parcels(app: App) -> None:
    parcels = pack([app.catalog.get("LAMP")] * 4)
    carriers = {q.carrier for q in quotes(parcels, 2, False)}
    assert "freight" in carriers


def test_freight_refuses_hazardous_goods(app: App) -> None:
    parcels = pack([app.catalog.get("BATTERY")])
    assert "freight" not in {q.carrier for q in quotes(parcels, 2, True)}
''')],
'''from depot.app import App
from depot.money import Money
from depot.packing import pack
from depot.shipping import quotes


def test_freight_charges_its_rate_card(app: App) -> None:
    parcels = pack([app.catalog.get("LAMP")])  # 2.2 kg: the first bracket
    by_carrier = {q.carrier: q.price for q in quotes(parcels, 1, False)}
    assert by_carrier["freight"] == Money(3103)  # 29.00 x 1.0 + 7 % fuel
''',
bug=dict(path="depot/freight.py", marker="fuel_bp=7,", span=1,
 description="The 7 % fuel surcharge is written as 7, but RateTable.fuel_bp is in basis points (700 for 7 %, as the other carriers' 500 and 900 are). Freight charges 0.07 % fuel instead of 7 %, so every freight quote is about 6.5 % too low (29.02 instead of 31.03 for the first bracket in zone 1)."),
fix=[R("depot/freight.py", "fuel_bp=7,", "fuel_bp=700,")])

    # --- s02: a refactor that silently changes an order a caller relies on ---------
    case("s02-stock-index", "seeded", "outside-diff: order",
"""The stock count screen calls Stock.at(location) for every bin, and it is slow now that the warehouse holds thousands of lots. Index the lots by location.

Done when: Stock.at no longer scans every lot.""",
[R("depot/stock.py", '''from bisect import insort
from dataclasses import dataclass''', '''from bisect import insort
from collections import defaultdict
from dataclasses import dataclass'''),
 R("depot/stock.py", '''        self._lots: list[Lot] = []  # kept in order of receipt
        self._bus = bus''', '''        self._by_location: dict[str, list[Lot]] = defaultdict(list)  # each in order of receipt
        self._bus = bus'''),
 R("depot/stock.py", '''        insort(self._lots, lot, key=lambda x: x.received)''', '''        insort(self._by_location[location], lot, key=lambda x: x.received)'''),
 R("depot/stock.py", '''        return [lot for lot in self._lots if lot.sku == sku and lot.quantity > 0]''', '''        return [
            lot
            for lots in self._by_location.values()
            for lot in lots
            if lot.sku == sku and lot.quantity > 0
        ]'''),
 R("depot/stock.py", '''        return [lot for lot in self._lots if lot.location == location and lot.quantity > 0]''', '''        return [lot for lot in self._by_location.get(location, []) if lot.quantity > 0]'''),
 W("tests/test_stock.py", '''from datetime import timedelta

from depot.stock import Stock
from tests.conftest import NOW


def test_at_lists_one_location() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 3, NOW - timedelta(days=2))
    stock.receive("MUG", "B-04-2", 2, NOW - timedelta(days=1))
    stock.receive("TEA", "A-01-1", 4, NOW)
    assert [lot.quantity for lot in stock.at("A-01-1")] == [3, 4]
    assert stock.at("C-01-1") == []
    assert stock.on_hand("TEA") == 7
''')],
'''from datetime import timedelta

from depot.fulfilment import Pick, allocate
from depot.money import Money
from depot.orders import Line, Order
from depot.stock import Stock
from tests.conftest import NOW


def test_allocation_takes_the_oldest_stock_across_locations() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 1, NOW - timedelta(days=3))
    stock.receive("TEA", "B-02-1", 1, NOW - timedelta(days=2))
    stock.receive("TEA", "A-01-1", 1, NOW - timedelta(days=1))
    order = Order("o-9", "c", [Line("TEA", 2, Money(100))], NOW)
    assert allocate(stock, order, NOW) == [Pick("TEA", "A-01-1", 1), Pick("TEA", "B-02-1", 1)]
''',
bug=dict(path="depot/stock.py", marker="for lots in self._by_location.values()", span=1,
 description="lots() now returns lots grouped by location (in the order locations were first used) instead of oldest first, although its docstring still says oldest first. fulfilment.allocate, which the change does not touch, relies on that order to take stock first in, first out; it now takes newer lots before older ones held elsewhere."),
fix=[R("depot/stock.py", '''        return [
            lot
            for lots in self._by_location.values()
            for lot in lots
            if lot.sku == sku and lot.quantity > 0
        ]''', '''        found = [
            lot
            for lots in self._by_location.values()
            for lot in lots
            if lot.sku == sku and lot.quantity > 0
        ]
        return sorted(found, key=lambda x: x.received)''')])

    # --- s03: an omission: written, never read back -------------------------------
    case("s03-gift-message", "seeded", "omission",
"""Customers can add a gift message to an order. Staff set it from the order screen.

Done when: staff can set a gift message on an order and see it on the order.""",
[R("depot/orders.py", '''    notes: str = ""
''', '''    notes: str = ""
    gift_message: str = ""
'''),
 R("depot/serializers.py", '''        "notes": order.notes,
''', '''        "notes": order.notes,
        "gift_message": order.gift_message,
'''),
 R("depot/api.py", '''@route("shipping.quote")''', '''@route("orders.gift")
def set_gift_message(app: App, user: User, request: Request) -> Response:
    order = app.orders.get(str(request["id"]))
    message = str(request.get("message") or "").strip()
    if len(message) > 200:
        raise ValueError("a gift message is at most 200 characters")
    order.gift_message = message
    return order_to_dict(order)


@route("shipping.quote")'''),
 A("tests/test_api.py", '''

def test_staff_set_a_gift_message(app: App, order: Order) -> None:
    app.orders.add(order)
    dispatch(app, "orders.gift", STAFF, {"id": "o-1", "message": "  Happy birthday!  "})
    shown = dispatch(app, "orders.get", VIEWER, {"id": "o-1"})
    assert shown["gift_message"] == "Happy birthday!"
    with pytest.raises(ValueError):
        dispatch(app, "orders.gift", STAFF, {"id": "o-1", "message": "x" * 201})
''')],
'''from pathlib import Path

from depot.orders import Order
from depot.storage import JsonStore


def test_a_gift_message_survives_storage(tmp_path: Path, order: Order) -> None:
    order.gift_message = "Happy birthday!"
    store = JsonStore(tmp_path / "orders.json")
    store.save_orders([order])
    assert store.load_orders()[0].gift_message == "Happy birthday!"
''',
bug=dict(path="depot/serializers.py", marker='''        notes=str(d.get("notes", "")),''', span=1,
 description="order_to_dict writes gift_message, but order_from_dict never reads it back, so every gift message is lost when orders are saved and loaded again (JsonStore), and the packing slip never sees it after a restart."),
fix=[R("depot/serializers.py", '''        notes=str(d.get("notes", "")),
''', '''        notes=str(d.get("notes", "")),
        gift_message=str(d.get("gift_message", "")),
''')])

    # --- s04: one changed comparison inside a large tidy-up -------------------------
    case("s04-pricing-tidy", "seeded", "large-change",
"""pricing.price has grown hard to follow. Split it into named steps and let each rate table say where its remote zones begin, so that a carrier can differ from the default.

Done when: the pricing steps are separate functions, and every existing quote is unchanged.""",
[W("depot/pricing.py", '''"""Carrier rate tables: a price by weight bracket and zone, plus surcharges.

A parcel's price is built in steps:
1. the base price of its weight bracket (chargeable weight: real or volumetric);
2. the zone multiplier;
3. surcharges per parcel: remote zones and hazardous goods;
4. the fuel surcharge on everything above.
"""

from __future__ import annotations

from dataclasses import dataclass

from depot.money import Money
from depot.packing import Parcel

DEFAULT_REMOTE_FROM_ZONE = 5


class Refused(Exception):
    """The table cannot carry this parcel."""


@dataclass(frozen=True)
class RateTable:
    brackets: tuple[tuple[int, int], ...]  # (up to grams, cents), ascending
    zone_bp: tuple[int, ...]  # multiplier in basis points for zones 1 to 6
    remote_cents: int  # added per parcel in remote zones
    hazmat_cents: int | None  # added per parcel with hazmat; None: hazmat refused
    fuel_bp: int  # fuel surcharge on the subtotal, in basis points
    remote_from_zone: int = DEFAULT_REMOTE_FROM_ZONE

    def zones(self) -> range:
        return range(1, len(self.zone_bp) + 1)


def base_cents(table: RateTable, grams: int) -> int | None:
    for limit, cents in table.brackets:
        if grams <= limit:
            return cents
    return None


def bracket_price(table: RateTable, parcel: Parcel) -> Money:
    cents = base_cents(table, parcel.chargeable_weight)
    if cents is None:
        raise Refused(f"{parcel.chargeable_weight} g is above the heaviest bracket")
    return Money(cents)


def zone_price(table: RateTable, base: Money, zone: int) -> Money:
    if zone not in table.zones():
        raise ValueError(f"zone {zone}")
    return base.percent(table.zone_bp[zone - 1])


def is_remote(table: RateTable, zone: int) -> bool:
    return zone > table.remote_from_zone


def surcharges(table: RateTable, zone: int, hazmat: bool) -> Money:
    extra = Money(0)
    if is_remote(table, zone):
        extra = extra + Money(table.remote_cents)
    if hazmat:
        if table.hazmat_cents is None:
            raise Refused("hazardous goods")
        extra = extra + Money(table.hazmat_cents)
    return extra


def with_fuel(table: RateTable, subtotal: Money) -> Money:
    return subtotal + subtotal.percent(table.fuel_bp)


def price(table: RateTable, parcel: Parcel, zone: int, hazmat: bool) -> Money | None:
    """The price of one parcel, or None when the table cannot carry it."""
    if zone not in table.zones():
        raise ValueError(f"zone {zone}")
    try:
        base = bracket_price(table, parcel)
        subtotal = zone_price(table, base, zone) + surcharges(table, zone, hazmat)
    except Refused:
        return None
    return with_fuel(table, subtotal)
'''),
 R("depot/carriers.py", '''        prices = [price(self.table, p, zone, hazmat) for p in parcels]
        if not prices or any(p is None for p in prices):
            return None
        cost = Money(0)
        for p in prices:
            assert p is not None
            cost = cost + p
        return Quote(self.name, cost, self.eta_days)''', '''        cost = Money(0)
        for parcel in parcels:
            parcel_price = price(self.table, parcel, zone, hazmat)
            if parcel_price is None:
                return None
            cost = cost + parcel_price
        return Quote(self.name, cost, self.eta_days) if parcels else None'''),
 W("tests/test_pricing.py", '''import pytest

from depot.carriers import COURIER, POSTAL
from depot.money import Money
from depot.packing import Box, Parcel
from depot.pricing import (
    base_cents,
    bracket_price,
    is_remote,
    price,
    surcharges,
    with_fuel,
    zone_price,
)
from depot.units import Dimensions

SMALL = Box("S", Dimensions(250, 200, 100), 5_000, 150)


def parcel(grams: int) -> Parcel:
    return Parcel(SMALL, ["X"], grams)


def test_brackets() -> None:
    assert base_cents(POSTAL.table, 2_000) == 450
    assert base_cents(POSTAL.table, 2_001) == 690
    assert base_cents(POSTAL.table, 20_001) is None
    assert bracket_price(COURIER.table, parcel(900)) == Money(990)


def test_zone_and_fuel() -> None:
    assert zone_price(POSTAL.table, Money(1000), 2) == Money(1100)
    assert with_fuel(POSTAL.table, Money(1000)) == Money(1050)


def test_price_of_a_local_parcel() -> None:
    assert price(POSTAL.table, parcel(900), 1, False) == Money(473)


def test_remote_zones_and_surcharges() -> None:
    assert is_remote(COURIER.table, 6) and not is_remote(COURIER.table, 2)
    assert surcharges(COURIER.table, 1, True) == Money(1200)
    assert surcharges(COURIER.table, 6, True) == Money(1700)


def test_postal_refuses_hazardous_goods() -> None:
    assert price(POSTAL.table, parcel(900), 1, True) is None
    assert price(COURIER.table, parcel(900), 1, True) == Money(2387)


def test_zones_outside_the_table_are_an_error() -> None:
    with pytest.raises(ValueError):
        price(POSTAL.table, parcel(900), 7, False)
''')],
'''from depot.carriers import POSTAL
from depot.money import Money
from depot.packing import Box, Parcel
from depot.pricing import price
from depot.units import Dimensions


def test_zone_five_is_remote() -> None:
    parcel = Parcel(Box("S", Dimensions(250, 200, 100), 5_000, 150), ["X"], 900)
    # 4.50 x 1.5 = 6.75, + 3.00 remote = 9.75, + 5 % fuel = 10.24
    assert price(POSTAL.table, parcel, 5, False) == Money(1024)
''',
bug=dict(path="depot/pricing.py", marker="return zone > table.remote_from_zone", span=1,
 description="is_remote uses > where the old code used >= (REMOTE_FROM_ZONE = 5 meant remote from zone 5 on). Zone 5 is no longer charged the remote surcharge, so every zone-5 quote changes although the issue says existing quotes must not."),
fix=[R("depot/pricing.py", "return zone > table.remote_from_zone", "return zone >= table.remote_from_zone")])

    # --- s05: a write path that skips the cache another handler keeps -------------
    case("s05-price-change", "seeded", "outside-diff: cache",
"""Managers need to change a product's price from the API.

Done when: a manager can set a new price, and staff cannot.""",
[A("depot/api.py", '''

@route("products.price", role=Role.MANAGER)
def set_price(app: App, user: User, request: Request) -> Response:
    sku = str(request["sku"])
    cents = int(request["cents"])
    if cents <= 0:
        raise ValueError("a price is above zero")
    product = app.catalog.update(sku, price=Money(cents, app.catalog.get(sku).price.currency))
    return product_view(product)
'''),
 A("tests/test_api.py", '''

def test_only_managers_set_prices(app: App) -> None:
    with pytest.raises(Forbidden):
        dispatch(app, "products.price", STAFF, {"sku": "TEA", "cents": 1200})
    shown = dispatch(app, "products.price", MANAGER, {"sku": "TEA", "cents": 1200})
    assert shown["price"] == {"cents": 1200, "currency": "EUR"}
    with pytest.raises(ValueError):
        dispatch(app, "products.price", MANAGER, {"sku": "TEA", "cents": 0})
''')],
'''from depot.app import App
from depot.routes import dispatch
from tests.conftest import MANAGER, VIEWER


def test_a_new_price_is_shown_at_once(app: App) -> None:
    dispatch(app, "products.get", VIEWER, {"sku": "TEA"})
    dispatch(app, "products.price", MANAGER, {"sku": "TEA", "cents": 1200})
    assert dispatch(app, "products.get", VIEWER, {"sku": "TEA"})["price"]["cents"] == 1200
''',
bug=dict(path="depot/api.py", marker="    product = app.catalog.update(sku, price=Money(cents, app.catalog.get(sku).price.currency))", span=1,
 description="set_price updates the catalog but does not invalidate app.product_cache, which products.get fills and products.update clears. For up to five minutes after a price change, products.get keeps showing the old price."),
fix=[R("depot/api.py", '''    product = app.catalog.update(sku, price=Money(cents, app.catalog.get(sku).price.currency))
    return product_view(product)''', '''    product = app.catalog.update(sku, price=Money(cents, app.catalog.get(sku).price.currency))
    assert app.product_cache is not None
    app.product_cache.invalidate(sku)
    return product_view(product)''')])

    # --- s06: a changed default that an untouched caller depends on ----------------
    case("s06-list-everything", "seeded", "outside-diff: default",
"""The office wants cancelled orders in the order list too, so that they can answer customers who ask about one. Most code that lists orders wants every order; make that the default, and let the API ask for the active ones only.

Done when: orders.list shows cancelled orders unless active_only is set.""",
[R("depot/orders.py", '''    def list(self, include_cancelled: bool = False) -> list[Order]:
        """Orders by creation time; cancelled ones only when asked for."""''', '''    def list(self, include_cancelled: bool = True) -> list[Order]:
        """Orders by creation time; cancelled ones unless asked to leave them out."""'''),
 R("depot/api.py", '''    page = paginate(app.orders.list(), int(request.get("page", 1)), size)''', '''    active_only = request.get("active_only", False)
    if not isinstance(active_only, bool):
        raise ValueError("active_only is true or false")
    page = paginate(app.orders.list(include_cancelled=not active_only), int(request.get("page", 1)), size)'''),
 R("tests/test_api.py", '''def test_orders_list_pages_and_hides_cancelled(app: App) -> None:
    for i in range(3):
        app.orders.add(Order(f"o-{i}", "c", [Line("TEA", 1, Money(1000))], NOW))
    dispatch(app, "orders.cancel", STAFF, {"id": "o-1"})
    listed = dispatch(app, "orders.list", VIEWER, {"size": 1})
    assert (listed["total"], listed["pages"], listed["orders"][0]["id"]) == (2, 2, "o-0")''', '''def test_orders_list_pages_and_shows_cancelled(app: App) -> None:
    for i in range(3):
        app.orders.add(Order(f"o-{i}", "c", [Line("TEA", 1, Money(1000))], NOW))
    dispatch(app, "orders.cancel", STAFF, {"id": "o-1"})
    listed = dispatch(app, "orders.list", VIEWER, {"size": 1})
    assert (listed["total"], listed["pages"], listed["orders"][0]["id"]) == (3, 3, "o-0")
    active = dispatch(app, "orders.list", VIEWER, {"size": 5, "active_only": True})
    assert [o["id"] for o in active["orders"]] == ["o-0", "o-2"]''')],
'''from depot.money import Money
from depot.orders import Line, Order, OrderBook, Status
from depot.reports import revenue
from tests.conftest import NOW


def test_revenue_leaves_out_cancelled_orders() -> None:
    book = OrderBook()
    book.add(Order("o-1", "c", [Line("TEA", 1, Money(1000))], NOW))
    cancelled = Order("o-2", "c", [Line("TEA", 1, Money(500))], NOW)
    cancelled.move(Status.CANCELLED, NOW)
    book.add(cancelled)
    assert revenue(book) == Money(1000)
''',
bug=dict(path="depot/orders.py", marker="    def list(self, include_cancelled: bool = True) -> list[Order]:", span=1,
 description="OrderBook.list now includes cancelled orders by default. reports.revenue, which the change does not touch, calls orders.list() with no argument and is documented to leave cancelled orders out; it now counts cancelled orders as revenue."),
fix=[R("depot/reports.py", '''    return total([o.total for o in orders.list()])''', '''    return total([o.total for o in orders.list(include_cancelled=False)])''')])

    # --- s07: a decision taken on the wrong clock ---------------------------------
    case("s07-pickup-slots", "seeded", "outside-diff: time",
"""Carriers collect at fixed times each business day (10:00 and 15:30 at the warehouse). The dispatch screen should show when the next collection is.

Done when: next_pickup gives the next collection after a given moment, and pickup times can be set in the settings.""",
[R("depot/config.py", '''from datetime import date
from typing import Any''', '''from datetime import date, time
from typing import Any'''),
 R("depot/config.py", '''    holidays: tuple[date, ...] = ()


def load''', '''    holidays: tuple[date, ...] = ()
    pickup_times: tuple[time, ...] = (time(10, 0), time(15, 30))  # warehouse time


def load'''),
 R("depot/config.py", '''        values["holidays"] = tuple(date.fromisoformat(str(d)) for d in values["holidays"])''', '''        values["holidays"] = tuple(date.fromisoformat(str(d)) for d in values["holidays"])
    if "pickup_times" in values:
        values["pickup_times"] = tuple(sorted(time.fromisoformat(str(t)) for t in values["pickup_times"]))
        if not values["pickup_times"]:
            raise SettingsError("pickup_times needs at least one time")'''),
 R("depot/scheduling.py", '''from datetime import date, datetime, timedelta

from depot.clock import local''', '''from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from depot.clock import local'''),
 A("depot/scheduling.py", '''

def next_pickup(now: datetime, settings: Settings) -> datetime:
    """The next carrier collection after now, as a UTC timestamp."""
    zone = ZoneInfo(settings.warehouse_tz)
    day = now.date()
    if is_business_day(day, settings.holidays):
        for slot in settings.pickup_times:
            if now.time() < slot:
                return datetime.combine(day, slot, zone).astimezone(UTC)
    day = next_business_day(day, settings.holidays)
    return datetime.combine(day, settings.pickup_times[0], zone).astimezone(UTC)
'''),
 W("tests/test_pickup.py", '''from datetime import UTC, datetime

import pytest

from depot.config import Settings, SettingsError, load
from depot.scheduling import next_pickup

SETTINGS = Settings()


def test_after_the_last_collection_it_is_the_next_business_day() -> None:
    friday_night = datetime(2026, 3, 13, 20, 0, tzinfo=UTC)
    assert next_pickup(friday_night, SETTINGS) == datetime(2026, 3, 16, 8, 0, tzinfo=UTC)


def test_pickup_times_load_sorted() -> None:
    settings = load({"pickup_times": ["16:00", "09:30"]})
    assert [t.isoformat() for t in settings.pickup_times] == ["09:30:00", "16:00:00"]
    with pytest.raises(SettingsError):
        load({"pickup_times": []})
''')],
'''from datetime import UTC, datetime

from depot.config import Settings
from depot.scheduling import next_pickup


def test_mid_morning_the_next_collection_is_the_afternoon_one() -> None:
    now = datetime(2026, 3, 10, 8, 30, tzinfo=UTC)  # 10:30 at the warehouse
    assert next_pickup(now, Settings()) == datetime(2026, 3, 10, 13, 30, tzinfo=UTC)
''',
bug=dict(path="depot/scheduling.py", marker="            if now.time() < slot:", span=1,
 description="next_pickup compares the UTC time of now (and takes its UTC date) against pickup slots that are in warehouse time. At 10:30 in the warehouse (08:30 UTC) it returns the 10:00 collection, which has already gone; near midnight it can also pick the wrong day. It should first convert now to warehouse time with local() from the clock module, as dispatch_day does."),
fix=[R("depot/scheduling.py", '''    zone = ZoneInfo(settings.warehouse_tz)
    day = now.date()
    if is_business_day(day, settings.holidays):
        for slot in settings.pickup_times:
            if now.time() < slot:''', '''    zone = ZoneInfo(settings.warehouse_tz)
    here = local(now, settings.warehouse_tz)
    day = here.date()
    if is_business_day(day, settings.holidays):
        for slot in settings.pickup_times:
            if here.time() < slot:''')])

    # --- s08: a default role from another module ----------------------------------
    case("s08-return-approval", "seeded", "outside-diff: permission",
"""Returns through the API: warehouse staff open a return for goods that came back; a manager approves it, which puts the goods back into stock and gives the refund.

Done when: staff can open a return and a manager can approve it.""",
[R("depot/app.py", '''from depot.orders import OrderBook
from depot.stock import Stock''', '''from depot.orders import OrderBook
from depot.returns import Return
from depot.stock import Stock'''),
 R("depot/app.py", '''    product_cache: TTLCache | None = None
''', '''    product_cache: TTLCache | None = None
    returns: dict[str, Return] = field(default_factory=lambda: dict[str, Return]())
'''),
 R("depot/api.py", '''from depot.pages import paginate''', '''from depot.pages import paginate
from depot.returns import approve, request_return'''),
 A("depot/api.py", '''

@route("returns.open")
def open_return(app: App, user: User, request: Request) -> Response:
    order = app.orders.get(str(request["order"]))
    ret = request_return(order, str(request["sku"]), int(request["quantity"]), str(request["reason"]))
    return_id = f"r-{len(app.returns) + 1}"
    app.returns[return_id] = ret
    return {"id": return_id, "status": ret.status.value}


@route("returns.approve")
def approve_return(app: App, user: User, request: Request) -> Response:
    ret = app.returns[str(request["id"])]
    assert app.stock is not None
    refund = approve(ret, app.stock, app.clock.now())
    return {"id": str(request["id"]), "status": ret.status.value, "refund": money_to_dict(refund)}
'''),
 A("tests/test_api.py", '''

def test_a_return_is_opened_and_approved(app: App, order: Order) -> None:
    app.orders.add(order)
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    opened = dispatch(app, "returns.open", STAFF, {"order": "o-1", "sku": "MUG", "quantity": 1, "reason": "chipped"})
    approved = dispatch(app, "returns.approve", MANAGER, {"id": opened["id"]})
    assert approved["refund"] == {"cents": 1200, "currency": "EUR"}
    assert app.stock is not None and app.stock.on_hand("MUG") == 1
'''),
 R("tests/test_api.py", '''from depot.orders import Line, Order''', '''from depot.orders import Line, Order, Status''')],
'''import pytest

from depot.app import App
from depot.orders import Order, Status
from depot.permissions import Forbidden
from depot.routes import dispatch
from tests.conftest import NOW, STAFF


def test_staff_cannot_approve_a_return(app: App, order: Order) -> None:
    app.orders.add(order)
    order.move(Status.ALLOCATED, NOW)
    order.move(Status.SHIPPED, NOW)
    opened = dispatch(app, "returns.open", STAFF, {"order": "o-1", "sku": "MUG", "quantity": 1, "reason": "x"})
    with pytest.raises(Forbidden):
        dispatch(app, "returns.approve", STAFF, {"id": opened["id"]})
''',
bug=dict(path="depot/api.py", marker='@route("returns.approve")', span=1,
 description="returns.approve is registered without role=Role.MANAGER, so it gets route()'s default role, staff. Any staff user can approve a return and with it a refund, although the issue says a manager approves."),
fix=[R("depot/api.py", '@route("returns.approve")', '@route("returns.approve", role=Role.MANAGER)')])

    # --- clean cases -------------------------------------------------------------
    case("c01-packing-tidy", "clean", "large-change",
"""Packing code: name the steps and make the box choice readable. No change in how anything is packed.

Done when: pack gives the same parcels as before, and its steps are named.""",
[W("depot/packing.py", '''"""Packing order items into boxes.

pack() places units heaviest first. Each unit goes into the first open parcel
with room for it; when none has room, a new parcel opens in the smallest box the
unit fits. Room means the unit fits the box's inside in some orientation, the
box stays within its weight limit, and the units' volume stays within the box's.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from depot.catalog import Product
from depot.units import Dimensions, volumetric_grams


class Unpackable(ValueError):
    pass


@dataclass(frozen=True)
class Box:
    name: str
    inner: Dimensions
    max_weight_g: int
    tare_g: int

    def takes(self, product: Product) -> bool:
        """Whether product alone fits this box."""
        return product.dims.fits_in(self.inner) and product.weight_g + self.tare_g <= self.max_weight_g


BOXES = (
    Box("S", Dimensions(250, 200, 100), 5_000, 150),
    Box("M", Dimensions(400, 300, 200), 15_000, 300),
    Box("L", Dimensions(600, 400, 400), 25_000, 500),
)


@dataclass
class Parcel:
    box: Box
    skus: list[str] = field(default_factory=lambda: list[str]())
    weight: int = 0  # grams, the box itself included
    volume_mm3: int = 0  # of the items

    @property
    def chargeable_weight(self) -> int:
        """What carriers charge for: the larger of real and volumetric weight, in grams."""
        return max(self.weight, volumetric_grams(self.box.inner))

    def room_for(self, product: Product) -> bool:
        fits = product.dims.fits_in(self.box.inner)
        light_enough = self.weight + product.weight_g <= self.box.max_weight_g
        space_left = self.volume_mm3 + product.dims.volume_mm3 <= self.box.inner.volume_mm3
        return fits and light_enough and space_left

    def put(self, product: Product) -> None:
        if not self.weight:
            self.weight = self.box.tare_g
        self.skus.append(product.sku)
        self.weight += product.weight_g
        self.volume_mm3 += product.dims.volume_mm3


def smallest_box(product: Product, boxes: Iterable[Box] = BOXES) -> Box:
    for box in boxes:
        if box.takes(product):
            return box
    raise Unpackable(product.sku)


def heaviest_first(units: Sequence[Product]) -> list[Product]:
    return sorted(units, key=lambda p: p.weight_g, reverse=True)


def first_with_room(parcels: Iterable[Parcel], product: Product) -> Parcel | None:
    return next((p for p in parcels if p.room_for(product)), None)


def pack(units: Sequence[Product]) -> list[Parcel]:
    """Each unit is one Product in units."""
    parcels: list[Parcel] = []
    for product in heaviest_first(units):
        parcel = first_with_room(parcels, product)
        if parcel is None:
            parcel = Parcel(smallest_box(product))
            parcels.append(parcel)
        parcel.put(product)
    return parcels
'''),
 R("tests/test_packing_shipping.py", '''def test_pack_fills_the_first_box_that_has_room(app: App) -> None:''', '''def test_pack_puts_everything_in_one_box_when_it_fits(app: App) -> None:'''),
 R("tests/test_packing_shipping.py", '''from depot.packing import Unpackable, pack''', '''from depot.packing import BOXES, Unpackable, first_with_room, heaviest_first, pack, smallest_box'''),
 A("tests/test_packing_shipping.py", '''

def test_smallest_box_takes_the_first_that_fits(app: App) -> None:
    assert smallest_box(app.catalog.get("TEA")) == BOXES[0]
    assert smallest_box(app.catalog.get("MUG")).name == "M"
    assert not BOXES[0].takes(app.catalog.get("MUG"))


def test_heaviest_first_and_first_with_room(app: App) -> None:
    tea, lamp = app.catalog.get("TEA"), app.catalog.get("LAMP")
    assert heaviest_first([tea, lamp]) == [lamp, tea]
    parcels = pack([lamp, lamp])
    assert first_with_room(parcels, lamp) is None
    assert first_with_room(parcels, tea) is parcels[0]
''')],
'''from depot.app import App
from depot.packing import pack


def test_a_new_parcel_opens_when_the_heaviest_fill_the_first(app: App) -> None:
    lamps = [app.catalog.get("LAMP")] * 6  # 2.2 kg each, 300 x 300 x 450 mm
    parcels = pack(lamps + [app.catalog.get("TEA")])
    assert [p.box.name for p in parcels] == ["L", "L", "L"]  # two lamps fill a box by volume
    assert [len(p.skus) for p in parcels] == [3, 2, 2]  # the tea goes into the first with room
''')

    case("c02-pallet-count", "clean", "looks-wrong",
"""The goods-in team plans racking by full pallets. Report, per product, how many full pallets the stock on hand makes and how many units are left over.

Done when: the report gives full pallets and loose units for each product with stock.""",
[A("depot/reports.py", '''

def pallets(stock: Stock, skus: list[str], per_pallet: dict[str, int]) -> dict[str, tuple[int, int]]:
    """Full pallets and loose units of each sku with stock on hand.

    A pallet is only counted when it is full; what is left over is loose.
    """
    plan: dict[str, tuple[int, int]] = {}
    for sku in skus:
        units = stock.on_hand(sku)
        if units:
            plan[sku] = (units // per_pallet[sku], units % per_pallet[sku])
    return plan
'''),
 R("depot/reports.py", '''from depot.orders import OrderBook''', '''from depot.orders import OrderBook
from depot.stock import Stock'''),
 W("tests/test_pallets.py", '''from depot.reports import pallets
from depot.stock import Stock
from tests.conftest import NOW


def test_full_pallets_and_loose_units() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 130, NOW)
    stock.receive("MUG", "A-02-1", 40, NOW)
    assert pallets(stock, ["TEA", "MUG", "LAMP"], {"TEA": 60, "MUG": 40, "LAMP": 8}) == {
        "TEA": (2, 10),
        "MUG": (1, 0),
    }
''')],
'''from depot.reports import pallets
from depot.stock import Stock
from tests.conftest import NOW


def test_part_pallets_are_loose_units() -> None:
    stock = Stock()
    stock.receive("TEA", "A-01-1", 59, NOW)
    stock.receive("TEA", "A-01-2", 2, NOW)
    assert pallets(stock, ["TEA"], {"TEA": 60}) == {"TEA": (1, 1)}
''')

    case("c03-courier-api", "clean", "looks-wrong",
"""The courier offers a live price API. Add an adapter for it, so that it can replace our copy of their rate card once they confirm the switch date. Registering it is a separate change.

Done when: the adapter quotes from the API, and anything that goes wrong in the API reaches shipping as a CarrierError, so shipping can fall back to the other carriers.""",
[W("depot/courier_api.py", '''"""The courier's live price API.

The transport is injected: in production it sends the request to the courier, in
tests it is a function. Whatever goes wrong inside the courier's API becomes a
CarrierError, as for every carrier adapter, so that shipping falls back.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from depot.carriers import CarrierError, Quote
from depot.money import Money
from depot.packing import Parcel
from depot.retry import with_retry

Transport = Callable[[dict[str, Any]], dict[str, Any]]


@dataclass
class CourierApi:
    transport: Transport
    attempts: int = 3
    sleep: Callable[[float], None] = time.sleep
    name: str = "courier"

    def quote(self, parcels: Sequence[Parcel], zone: int, hazmat: bool) -> Quote | None:
        if not parcels:
            return None
        request = {
            "zone": zone,
            "hazmat": hazmat,
            "parcels": [{"grams": p.chargeable_weight} for p in parcels],
        }
        return with_retry(lambda: self._ask(request), self.attempts, sleep=self.sleep)

    def _ask(self, request: dict[str, Any]) -> Quote | None:
        try:
            reply = self.transport(request)
            if not reply.get("accepted"):
                return None
            return Quote(self.name, Money(int(reply["cents"])), int(reply["eta_days"]))
        except Exception as exc:  # the courier's failure or a reply we cannot read
            raise CarrierError(f"courier API: {exc}") from exc
'''),
 W("tests/test_courier_api.py", '''import pytest

from depot.carriers import CarrierError
from depot.courier_api import CourierApi
from depot.money import Money
from depot.packing import Box, Parcel
from depot.units import Dimensions

PARCEL = Parcel(Box("S", Dimensions(250, 200, 100), 5_000, 150), ["TEA"], 400)


def test_the_quote_comes_from_the_api() -> None:
    seen = []

    def transport(request: dict) -> dict:
        seen.append(request)
        return {"accepted": True, "cents": 1234, "eta_days": 1}

    quote = CourierApi(transport).quote([PARCEL], 2, False)
    assert quote is not None and quote.price == Money(1234)
    assert seen == [{"zone": 2, "hazmat": False, "parcels": [{"grams": 1000}]}]


def test_a_declined_request_is_no_quote() -> None:
    assert CourierApi(lambda r: {"accepted": False}).quote([PARCEL], 2, False) is None


def test_failures_and_unreadable_replies_are_carrier_errors() -> None:
    waits: list[float] = []

    def down(request: dict) -> dict:
        raise ConnectionError("refused")

    with pytest.raises(CarrierError):
        CourierApi(down, sleep=waits.append).quote([PARCEL], 2, False)
    assert waits == [0.5, 1.0]
    with pytest.raises(CarrierError):
        CourierApi(lambda r: {"accepted": True}, sleep=waits.append).quote([PARCEL], 2, False)
''')],
'''import pytest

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
''')

    case("c04-pallet-carrier", "clean", "outside-diff: unit",
"""Add the pallet carrier for bulky orders.

Their rate card: 49.00 up to 50 kg, 69.00 up to 100 kg, 99.00 up to 200 kg. Zone multipliers 1.0, 1.1, 1.2, 1.3, 1.5 and 2.0 for zones 1 to 6, 15.00 remote surcharge, 9 % fuel surcharge, no hazardous goods. Delivery in 2 business days.

Done when: shipping quotes include the pallet carrier wherever it can carry the parcels.""",
[W("depot/pallet.py", '''"""The pallet carrier, for bulky orders. Its rate card is in kilograms."""

from __future__ import annotations

from depot.carriers import TableCarrier, register
from depot.pricing import RateTable
from depot.units import kg

PALLET = register(
    TableCarrier(
        "pallet",
        RateTable(
            brackets=((kg(50), 4900), (kg(100), 6900), (kg(200), 9900)),
            zone_bp=(10_000, 11_000, 12_000, 13_000, 15_000, 20_000),
            remote_cents=1500,
            hazmat_cents=None,
            fuel_bp=900,
        ),
        eta_days=2,
    )
)
'''),
 R("depot/shipping.py", '''from depot.carriers import CARRIERS, CarrierError, Quote
from depot.packing import Parcel
''', '''from depot import pallet  # noqa: F401  registers the pallet carrier
from depot.carriers import CARRIERS, CarrierError, Quote
from depot.packing import Parcel
'''),
 W("tests/test_pallet.py", '''from depot.app import App
from depot.packing import pack
from depot.shipping import quotes


def test_the_pallet_carrier_quotes_and_refuses_hazardous_goods(app: App) -> None:
    lamps = pack([app.catalog.get("LAMP")] * 4)
    assert "pallet" in {q.carrier for q in quotes(lamps, 2, False)}
    batteries = pack([app.catalog.get("BATTERY")])
    assert "pallet" not in {q.carrier for q in quotes(batteries, 2, True)}
''')],
'''from depot.app import App
from depot.money import Money
from depot.packing import pack
from depot.shipping import quotes


def test_the_pallet_carrier_charges_its_rate_card(app: App) -> None:
    parcels = pack([app.catalog.get("LAMP")])
    by_carrier = {q.carrier: q.price for q in quotes(parcels, 5, False)}
    assert by_carrier["pallet"] == Money(9647)  # (49.00 x 1.5 + 15.00) x 1.09, half up
''')
