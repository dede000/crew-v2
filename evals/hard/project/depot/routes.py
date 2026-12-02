"""Named request handlers, each with the role it needs."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from depot.app import App
from depot.permissions import Role, User, require

Request = dict[str, Any]
Response = dict[str, Any]
Handler = Callable[[App, User, Request], Response]

ROUTES: dict[str, tuple[Handler, Role]] = {}


class NotFound(LookupError):
    pass


def route(name: str, role: Role = Role.STAFF) -> Callable[[Handler], Handler]:
    """Register a handler under name. Most routes are for warehouse staff."""

    def register(handler: Handler) -> Handler:
        if name in ROUTES:
            raise ValueError(f"route {name} is already registered")
        ROUTES[name] = (handler, role)
        return handler

    return register


def dispatch(app: App, name: str, user: User, request: Request) -> Response:
    try:
        handler, role = ROUTES[name]
    except KeyError:
        raise NotFound(name) from None
    require(user, role)
    return handler(app, user, request)
