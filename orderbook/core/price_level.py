from __future__ import annotations
from collections import deque
from decimal import Decimal
from typing import Deque, Iterator, Optional

from .order import Order

class PriceLevel:
    """
    FIFO queue of resting orders at a single price point.
    Implements price-time priority: orders at the same price are matched in the order they arrived (oldest first).
    """
    __slots__ = ("price", "_queue")
    def __init__(self, price: Decimal) -> None:
        self.price: Decimal = price
        self._queue: Deque[Order] = deque()

    def add(self, order: Order) -> None:
        self._queue.append(order)

    def front(self) -> Optional[Order]:
        return self._queue[0] if self._queue else None

    def pop_front(self) -> Optional[Order]:
        return self._queue.popleft() if self._queue else None

    def remove(self, order_id: str) -> Optional[Order]:
        for i, order in enumerate(self._queue):
            if order.order_id == order_id:
                del self._queue[i]
                return order
        return None

    @property
    def total_quantity(self) -> Decimal:
        """Total resting quantity across all orders at this level."""
        return sum(o.remaining_quantity for o in self._queue)

    @property
    def order_count(self) -> int:
        return len(self._queue)

    @property
    def is_empty(self) -> bool:
        return not self._queue

    def __iter__(self) -> Iterator[Order]:
        return iter(self._queue)

    def __len__(self) -> int:
        return len(self._queue)

    def __repr__(self) -> str:
        return (
            f"PriceLevel(price={self.price}, "
            f"qty={self.total_quantity}, n={self.order_count})"
        )
