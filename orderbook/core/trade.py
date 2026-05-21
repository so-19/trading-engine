from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal
import time
import uuid

@dataclass
class Trade:
    symbol: str
    maker_order_id: str
    taker_order_id: str
    maker_side: str# "BUY" or "SELL" - which side was passive
    price: Decimal
    quantity: Decimal
    timestamp: int = field(default_factory=lambda: time.time_ns())
    trade_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    @property
    def notional(self) -> Decimal:
        return self.price * self.quantity

    @property
    def taker_side(self) -> str:
        return "SELL" if self.maker_side == "BUY" else "BUY"

    def __repr__(self) -> str:
        return (
            f"Trade({self.trade_id[:8]} {self.symbol} "
            f"{self.quantity}@{self.price} maker={self.maker_side})"
        )
