"""A small in-process event bus and an audit log that listens to it."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class Event:
    kind: str
    at: datetime
    data: dict[str, Any] = field(default_factory=lambda: dict[str, Any]())


Handler = Callable[[Event], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[str, list[Handler]] = defaultdict(list)

    def subscribe(self, kind: str, handler: Handler) -> None:
        self._handlers[kind].append(handler)

    def publish(self, event: Event) -> None:
        for handler in [*self._handlers[event.kind], *self._handlers["*"]]:
            handler(event)


class AuditLog:
    def __init__(self, bus: EventBus) -> None:
        self.entries: list[Event] = []
        bus.subscribe("*", self.entries.append)

    def kinds(self) -> list[str]:
        return [e.kind for e in self.entries]
