"""Everything a request handler needs, in one place."""

from __future__ import annotations

from dataclasses import dataclass, field

from depot.cache import TTLCache
from depot.catalog import Catalog
from depot.clock import Clock
from depot.config import Settings
from depot.events import EventBus
from depot.orders import OrderBook
from depot.stock import Stock


@dataclass
class App:
    clock: Clock
    settings: Settings = field(default_factory=Settings)
    bus: EventBus = field(default_factory=EventBus)
    catalog: Catalog = field(default_factory=Catalog)
    orders: OrderBook = field(default_factory=OrderBook)
    stock: Stock | None = None
    product_cache: TTLCache | None = None

    def __post_init__(self) -> None:
        if self.stock is None:
            self.stock = Stock(self.bus)
        if self.product_cache is None:
            self.product_cache = TTLCache(300, self.clock)
