"""Pagination for list responses."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Page(Generic[T]):
    items: list[T]
    page: int
    pages: int
    total: int


def paginate(items: Sequence[T], page: int, size: int) -> Page[T]:
    """Page numbers start at 1. An empty list has one empty page."""
    if page < 1 or size < 1:
        raise ValueError("page and size start at 1")
    pages = max(1, -(-len(items) // size))
    start = (page - 1) * size
    return Page(list(items[start : start + size]), page, pages, len(items))
