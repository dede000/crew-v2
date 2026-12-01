"""Stock on hand and stock reserved by open carts."""

from __future__ import annotations

import threading


class OutOfStock(Exception):
    pass


class Inventory:
    def __init__(self) -> None:
        self._on_hand: dict[str, int] = {}
        self._reserved: dict[str, int] = {}
        self._lock = threading.Lock()

    def receive(self, sku: str, quantity: int) -> None:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        with self._lock:
            self._on_hand[sku] = self._on_hand.get(sku, 0) + quantity

    def available(self, sku: str) -> int:
        return self._on_hand.get(sku, 0) - self._reserved.get(sku, 0)

    def reserve(self, sku: str, quantity: int) -> None:
        if quantity <= 0:
            raise ValueError("quantity must be positive")
        with self._lock:
            if self.available(sku) < quantity:
                raise OutOfStock(sku)
            self._reserved[sku] = self._reserved.get(sku, 0) + quantity

    def release(self, sku: str, quantity: int) -> None:
        with self._lock:
            held = self._reserved.get(sku, 0)
            if quantity > held:
                raise ValueError("releasing more than is reserved")
            self._reserved[sku] = held - quantity

    def ship(self, sku: str, quantity: int) -> None:
        with self._lock:
            held = self._reserved.get(sku, 0)
            if quantity > held:
                raise ValueError("shipping more than is reserved")
            self._reserved[sku] = held - quantity
            self._on_hand[sku] -= quantity
