from __future__ import annotations
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum
from typing import Optional
import uuid
import time
class OrderSide(Enum):
    BUY="BUY"
    SELL="SELL"
class OrderType(Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"
    STOP_MARKET = "STOP_MARKET"
    STOP_LIMIT = "STOP_LIMIT"

class TimeInForce(Enum):
    GTC = "GTC"   # Good Till Cancel: rests in book until filled or cancelled
    IOC = "IOC"   # Immediate or Cancel :fill what's available, cancel the rest
    FOK = "FOK"   # Fill or Kill : fill entire quantity immediately or reject
    DAY = "DAY"   # Expire at end of trading day (treated as GTC in simulation)

class OrderStatus(Enum):
    PENDING = "PENDING"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"

@dataclass
class Order:
    """
    Represents a single order in the trading system.
    """
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: Decimal
    price: Optional[Decimal] = None# None for MARKET orders
    stop_price: Optional[Decimal] = None# Required for STOP_* orders
    time_in_force: TimeInForce = TimeInForce.GTC
    order_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: int = field(default_factory=lambda: time.time_ns())
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: Decimal = field(default_factory=lambda: Decimal("0"))
    avg_fill_price: Decimal = field(default_factory=lambda: Decimal("0"))
    # Tracks cumulative notional for accurate VWAP calculation without precision loss
    _fill_notional: Decimal = field(default_factory=lambda: Decimal("0"), repr=False)
    def __post_init__(self) -> None:
        if not isinstance(self.quantity, Decimal):
            self.quantity = Decimal(str(self.quantity))
        if self.price is not None and not isinstance(self.price, Decimal):
            self.price = Decimal(str(self.price))
        if self.stop_price is not None and not isinstance(self.stop_price, Decimal):
            self.stop_price = Decimal(str(self.stop_price))
        if not isinstance(self.filled_quantity, Decimal):
            self.filled_quantity = Decimal(str(self.filled_quantity))

    @property
    def remaining_quantity(self) -> Decimal:
        return self.quantity - self.filled_quantity

    @property
    def is_active(self) -> bool:
        return self.status in (OrderStatus.OPEN, OrderStatus.PARTIALLY_FILLED)

    @property
    def is_terminal(self) -> bool:
        return self.status in (
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
        )

    def fill(self, quantity: Decimal, price: Decimal) -> None:
        """Apply a (partial) fill. Maintains running VWAP via notional accumulation."""
        self._fill_notional += price * quantity
        self.filled_quantity += quantity
        self.avg_fill_price = self._fill_notional / self.filled_quantity
        self.status = (
            OrderStatus.FILLED
            if self.filled_quantity >= self.quantity
            else OrderStatus.PARTIALLY_FILLED
        )

    def cancel(self) -> bool:
        """Attempt to cancel. Returns True if the state transition was valid."""
        if not self.is_terminal:
            self.status = OrderStatus.CANCELLED
            return True
        return False

    def reject(self) -> None:
        self.status = OrderStatus.REJECTED

    def __hash__(self) -> int:
        return hash(self.order_id)

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Order) and self.order_id == other.order_id

    def __repr__(self) -> str:
        price_str = f"@{self.price}" if self.price is not None else "@MKT"
        return (
            f"Order({self.order_id[:8]} {self.symbol} {self.side.value} "
            f"{self.order_type.value} qty={self.quantity}{price_str} "
            f"filled={self.filled_quantity} [{self.status.value}])"
        )
