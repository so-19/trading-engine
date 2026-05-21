"""
Trading Orderbook : High-performance L3 order book with event-driven matching engine.
Quick start:
    from orderbook import Exchange, Order, OrderSide, OrderType
    from decimal import Decimal
    ex = Exchange()
    ex.open_market()
    # Passive sell resting in the book
    ask = Order("AAPL", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), Decimal("150.00"))
    ex.submit_order(ask)
    # Aggressive buy crosses the spread and generates a trade
    bid = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), Decimal("150.00"))
    trades = ex.submit_order(bid)
    print(trades)  # [Trade(...)]
"""
from .core.order import Order, OrderSide, OrderType, OrderStatus, TimeInForce
from .core.trade import Trade
from .core.order_book import L3OrderBook
from .events.event import Event, EventType
from .events.event_bus import EventBus
from .market.security import Security
from .market.exchange import Exchange
from .market.market_data import MarketDataSnapshot, L2Level
from .analytics.metrics import BookMetrics
from .analytics.statistics import TradeStatistics, BookImbalanceTracker

__all__ = [
    # Core
    "Order",
    "OrderSide",
    "OrderType",
    "OrderStatus",
    "TimeInForce",
    "Trade",
    "L3OrderBook",
    # Events
    "Event",
    "EventType",
    "EventBus",
    # Market
    "Security",
    "Exchange",
    "MarketDataSnapshot",
    "L2Level",
    # Analytics
    "BookMetrics",
    "TradeStatistics",
    "BookImbalanceTracker",
]

__version__ = "1.0.0"
