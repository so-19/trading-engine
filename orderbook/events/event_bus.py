from __future__ import annotations
from collections import defaultdict
from typing import Callable, DefaultDict, List
from .event import Event, EventType
Handler = Callable[[Event], None]

class EventBus:
    """
    Lightweight publish-subscribe bus
    Each EventBus instance is scoped to a single order book so handlers are
    never accidentally cross-wired between symbols.
    """

    def __init__(self) -> None:
        self._handlers: DefaultDict[EventType, List[Handler]] = defaultdict(list)
        self._catch_all: List[Handler] = []

    def subscribe(self, event_type: EventType, handler: Handler) -> None:
        """Subscribe to a specific event type."""
        self._handlers[event_type].append(handler)

    def subscribe_all(self, handler: Handler) -> None:
        """Subscribe to every event type."""
        self._catch_all.append(handler)

    def unsubscribe(self, event_type: EventType, handler: Handler) -> None:
        try:
            self._handlers[event_type].remove(handler)
        except ValueError:
            pass

    def publish(self, event: Event) -> None:
        for h in self._handlers[event.event_type]:
            h(event)
        for h in self._catch_all:
            h(event)
