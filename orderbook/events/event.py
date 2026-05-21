from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
import time

class EventType(Enum):
    ORDER_ADDED = "ORDER_ADDED"
    ORDER_CANCELLED = "ORDER_CANCELLED"
    ORDER_MODIFIED = "ORDER_MODIFIED"
    ORDER_PARTIALLY_FILLED = "ORDER_PARTIALLY_FILLED"
    ORDER_FILLED = "ORDER_FILLED"
    ORDER_REJECTED = "ORDER_REJECTED"
    TRADE_EXECUTED = "TRADE_EXECUTED"
    STOP_TRIGGERED = "STOP_TRIGGERED"
    BOOK_SNAPSHOT = "BOOK_SNAPSHOT"

@dataclass(frozen=True)
class Event:
    event_type: EventType
    symbol: str
    data: Any
    timestamp: int = field(default_factory=lambda: time.time_ns())

    def __repr__(self) -> str:
        return f"Event({self.event_type.value} symbol={self.symbol})"
