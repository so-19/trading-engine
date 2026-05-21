from __future__ import annotations

from decimal import Decimal
from typing import Dict, List, Optional
from ..core.order import Order, OrderSide, OrderType
from ..core.order_book import L3OrderBook
from ..core.trade import Trade
from ..events.event import Event, EventType
from ..events.event_bus import EventBus
from .market_data import L2Level, MarketDataSnapshot
from .security import Security, DEFAULT_SECURITIES
import time

class Exchange:
    """
    Central exchange managing order books for 50+ securities.
    Responsibilities:
      - Maintaining one L3OrderBook per listed symbol
      - Routing incoming orders to the correct book
      - Publishing aggregated market data snapshots
      - Maintaining a global trade log for cross-symbol analytics
    """
    def __init__(self, name: str = "EXCHANGE", load_defaults: bool = True) -> None:
        self.name = name
        self._books: Dict[str, L3OrderBook] = {}
        self._securities: Dict[str, Security] = {}
        self._global_bus = EventBus()
        self._global_trades: List[Trade] = []
        self._is_open: bool = False
        if load_defaults:
            for sec in DEFAULT_SECURITIES:
                self.list_security(sec)
    def open_market(self) -> None:
        self._is_open = True
        self._global_bus.publish(
            Event(EventType.BOOK_SNAPSHOT, "EXCHANGE", {"action": "MARKET_OPEN"})
        )

    def close_market(self) -> None:
        self._is_open = False
        self._global_bus.publish(
            Event(EventType.BOOK_SNAPSHOT, "EXCHANGE", {"action": "MARKET_CLOSE"})
        )
    def list_security(self, security: Security) -> None:
        """List a new security and create its order book."""
        if security.symbol in self._securities:
            return
        self._securities[security.symbol] = security
        book = L3OrderBook(security.symbol)
        # Bridge per-book events to the global bus
        book.subscribe_all(self._on_book_event)
        self._books[security.symbol] = book

    def delist_security(self, symbol: str) -> None:
        self._books.pop(symbol, None)
        self._securities.pop(symbol, None)
    def submit_order(self, order: Order) -> List[Trade]:
        """Route an order to the correct book and return trades."""
        book = self._books.get(order.symbol)
        if book is None:
            order.reject()
            return []
        trades = book.submit_order(order)
        return trades

    def cancel_order(self, symbol: str, order_id: str) -> Optional[Order]:
        book = self._books.get(symbol)
        return book.cancel_order(order_id) if book else None

    def modify_order(
        self,
        symbol: str,
        order_id: str,
        new_quantity: Optional[Decimal] = None,
        new_price: Optional[Decimal] = None,
    ) -> Optional[Order]:
        book = self._books.get(symbol)
        return book.modify_order(order_id, new_quantity, new_price) if book else None

    def get_book(self, symbol: str) -> Optional[L3OrderBook]:
        return self._books.get(symbol)
    def get_market_data(self, symbol: str, levels: int = 10) -> Optional[MarketDataSnapshot]:
        """Return an L2 market data snapshot for the given symbol."""
        book = self._books.get(symbol)
        if book is None:
            return None

        depth = book.get_depth(levels)
        bids = [
            L2Level(
                price=lvl["price"],
                quantity=lvl["quantity"],
                order_count=lvl["order_count"],
            )
            for lvl in depth["bids"]
        ]
        asks = [
            L2Level(
                price=lvl["price"],
                quantity=lvl["quantity"],
                order_count=lvl["order_count"],
            )
            for lvl in depth["asks"]
        ]

        last_trade = None
        last_qty = None
        trades = book.get_trades()
        if trades:
            last_trade = trades[-1].price
            last_qty = trades[-1].quantity

        return MarketDataSnapshot(
            symbol=symbol,
            timestamp=time.time_ns(),
            bids=bids,
            asks=asks,
            last_trade_price=last_trade,
            last_trade_quantity=last_qty,
            sequence=book.sequence,
        )

    def get_all_symbols(self) -> List[str]:
        return list(self._books.keys())

    def get_security(self, symbol: str) -> Optional[Security]:
        return self._securities.get(symbol)
    def get_all_trades(self) -> List[Trade]:
        return list(self._global_trades)
    def get_trades(self, symbol: str) -> List[Trade]:
        book = self._books.get(symbol)
        return book.get_trades() if book else []

    def total_volume(self, symbol: str) -> Decimal:
        return sum(t.quantity for t in self.get_trades(symbol))

    def total_notional(self, symbol: str) -> Decimal:
        return sum(t.notional for t in self.get_trades(symbol))
    def vwap(self, symbol: str) -> Optional[Decimal]:
        trades = self.get_trades(symbol)
        if not trades:
            return None
        total_notional = sum(t.notional for t in trades)
        total_volume = sum(t.quantity for t in trades)
        return total_notional / total_volume if total_volume > 0 else None

    def subscribe_all(self, handler) -> None:
        self._global_bus.subscribe_all(handler)

    def subscribe(self, event_type: EventType, handler) -> None:
        self._global_bus.subscribe(event_type, handler)

    def _on_book_event(self, event: Event) -> None:
        if event.event_type == EventType.TRADE_EXECUTED:
            self._global_trades.append(event.data)
        self._global_bus.publish(event)

    def market_summary(self) -> Dict:
        summary = {}
        for symbol, book in self._books.items():
            trades = book.get_trades()
            summary[symbol] = {
                "best_bid": book.best_bid,
                "best_ask": book.best_ask,
                "spread": book.spread,
                "mid_price": book.mid_price,
                "last_trade": book.last_trade_price,
                "trade_count": len(trades),
                "total_volume": sum(t.quantity for t in trades),
                "resting_orders": book.order_count,
            }
        return summary

    def __repr__(self) -> str:
        return (
            f"Exchange(name={self.name}, symbols={len(self._books)}, "
            f"open={self._is_open})"
        )
