"""The request handlers."""

from __future__ import annotations

from typing import Any

from depot import packing, shipping
from depot.app import App
from depot.cache import MISSING
from depot.catalog import Product
from depot.money import Money
from depot.orders import Status
from depot.pages import paginate
from depot.permissions import Role, User
from depot.routes import Request, Response, route
from depot.serializers import money_to_dict, order_to_dict


def product_view(product: Product) -> dict[str, Any]:
    return {
        "sku": product.sku,
        "name": product.name,
        "price": money_to_dict(product.price),
        "weight_g": product.weight_g,
        "active": product.active,
    }


@route("products.get", role=Role.VIEWER)
def get_product(app: App, user: User, request: Request) -> Response:
    sku = str(request["sku"])
    assert app.product_cache is not None
    cached = app.product_cache.get(sku)
    if cached is MISSING:
        cached = product_view(app.catalog.get(sku))
        app.product_cache.put(sku, cached)
    return cached


@route("products.update", role=Role.MANAGER)
def update_product(app: App, user: User, request: Request) -> Response:
    sku = str(request["sku"])
    changes: dict[str, Any] = {}
    if "name" in request:
        changes["name"] = str(request["name"])
    if "active" in request:
        changes["active"] = bool(request["active"])
    product = app.catalog.update(sku, **changes)
    assert app.product_cache is not None
    app.product_cache.invalidate(sku)
    return product_view(product)


@route("orders.get", role=Role.VIEWER)
def get_order(app: App, user: User, request: Request) -> Response:
    return order_to_dict(app.orders.get(str(request["id"])))


@route("orders.list", role=Role.VIEWER)
def list_orders(app: App, user: User, request: Request) -> Response:
    size = min(int(request.get("size", app.settings.page_size)), app.settings.max_page_size)
    page = paginate(app.orders.list(), int(request.get("page", 1)), size)
    return {
        "orders": [order_to_dict(o) for o in page.items],
        "page": page.page,
        "pages": page.pages,
        "total": page.total,
    }


@route("orders.cancel")
def cancel_order(app: App, user: User, request: Request) -> Response:
    order = app.orders.get(str(request["id"]))
    order.move(Status.CANCELLED, app.clock.now())
    return order_to_dict(order)


@route("shipping.quote")
def quote_order(app: App, user: User, request: Request) -> Response:
    order = app.orders.get(str(request["id"]))
    units = [app.catalog.get(l.sku) for l in order.lines for _ in range(l.quantity)]
    parcels = packing.pack(units)
    hazmat = any(p.hazmat for p in units)
    within = request.get("within_days")
    quote = shipping.choose(parcels, order.zone, hazmat, None if within is None else int(within))
    return {
        "carrier": quote.carrier,
        "price": money_to_dict(quote.price),
        "eta_days": quote.eta_days,
        "parcels": len(parcels),
    }


def order_value(app: App, order_id: str) -> Money:
    return app.orders.get(order_id).total
