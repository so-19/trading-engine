from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import List, Optional
import time

@dataclass
class L2Level:
    """A single aggregated price level in an L2 market data snapshot."""
    price: Decimal
    quantity: Decimal
    order_count: int

@dataclass
class MarketDataSnapshot:
    """
    Point-in-time snapshot of market data for a single symbol.
    """
    symbol: str
    timestamp: int
    bids: List[L2Level]
    asks: List[L2Level]
    last_trade_price: Optional[Decimal] = None
    last_trade_quantity: Optional[Decimal] = None
    sequence: int = 0
    @property
    def best_bid(self) -> Optional[Decimal]:
        return self.bids[0].price if self.bids else None

    @property
    def best_ask(self) -> Optional[Decimal]:
        return self.asks[0].price if self.asks else None

    @property
    def spread(self) -> Optional[Decimal]:
        if self.bids and self.asks:
            return self.asks[0].price - self.bids[0].price
        return None

    @property
    def mid_price(self) -> Optional[Decimal]:
        if self.bids and self.asks:
            return (self.bids[0].price + self.asks[0].price) / Decimal("2")
        return None

    @property
    def bid_size(self) -> Optional[Decimal]:
        return self.bids[0].quantity if self.bids else None

    @property
    def ask_size(self) -> Optional[Decimal]:
        return self.asks[0].quantity if self.asks else None

    @property
    def order_flow_imbalance(self) -> Optional[Decimal]:
        """
        OFI = (bid_qty - ask_qty) / (bid_qty + ask_qty) at best level.
        """
        if not self.bids or not self.asks:
            return None
        b = self.bids[0].quantity
        a = self.asks[0].quantity
        denom = b + a
        return (b - a) / denom if denom > Decimal("0") else None

    @property
    def weighted_mid_price(self) -> Optional[Decimal]:
        """
        Weights mid price by the relative depth at best bid/ask:
            WMP = ask * (bid_qty / total) + bid * (ask_qty / total)
        """
        if not self.bids or not self.asks:
            return None
        bid_p = self.bids[0].price
        ask_p = self.asks[0].price
        bid_q = self.bids[0].quantity
        ask_q = self.asks[0].quantity
        total = bid_q + ask_q
        if total == Decimal("0"):
            return None
        return (ask_p * bid_q + bid_p * ask_q) / total

    def __repr__(self) -> str:
        return (
            f"MktData({self.symbol} bid={self.best_bid} ask={self.best_ask} "
            f"last={self.last_trade_price})"
        )
