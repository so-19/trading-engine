from __future__ import annotations
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from ..core.order import Order, OrderSide, OrderType
from ..core.order_book import L3OrderBook

class BookMetrics:
    """
    Real-time metrics derived from a live order book snapshot.
    """
    @staticmethod
    def spread(book: L3OrderBook) -> Optional[Decimal]:
        """Absolute bid-ask spread (ask - bid)."""
        return book.spread

    @staticmethod
    def relative_spread(book: L3OrderBook) -> Optional[Decimal]:
        """Spread as a fraction of mid price (basis points if multiplied by 10,000)."""
        s = book.spread
        m = book.mid_price
        if s is None or m is None or m == Decimal("0"):
            return None
        return s / m

    @staticmethod
    def mid_price(book: L3OrderBook) -> Optional[Decimal]:
        return book.mid_price

    @staticmethod
    def weighted_mid_price(book: L3OrderBook) -> Optional[Decimal]:
        """
        Micro-price: weights the mid by the relative depth at best bid/ask.
            WMP = ask * (bid_qty / total) + bid * (ask_qty / total)
        When bid_qty >> ask_qty the micro-price tilts toward the ask,
        reflecting that the order book is more bid-heavy and price may
        rise. Used as a fair-value estimate in market-making models.
        """
        if not book._bids or not book._asks:
            return None
        bid_p, bid_lvl = book._bids.peekitem(0)
        ask_p, ask_lvl = book._asks.peekitem(0)
        bid_q = bid_lvl.total_quantity
        ask_q = ask_lvl.total_quantity
        total = bid_q + ask_q
        if total == Decimal("0"):
            return None
        return (ask_p * bid_q + bid_p * ask_q) / total

    @staticmethod
    def order_flow_imbalance(book: L3OrderBook) -> Optional[Decimal]:
        """
        OFI = (bid_qty - ask_qty) / (bid_qty + ask_qty) at best level.
        A signed measure of short-horizon buying/selling pressure.
        Ranges [-1, +1]; positive implies net buying pressure.
        Empirical research (Cont, Kukanov & Stoikov 2014) shows OFI is
        a robust predictor of price changes over the next few seconds.
        """
        if not book._bids or not book._asks:
            return None
        bid_q = book._bids.peekitem(0)[1].total_quantity
        ask_q = book._asks.peekitem(0)[1].total_quantity
        denom = bid_q + ask_q
        if denom == Decimal("0"):
            return None
        return (bid_q - ask_q) / denom

    @staticmethod
    def depth_imbalance(book: L3OrderBook, levels: int = 5) -> Optional[Decimal]:
        """
        Total bid depth vs ask depth across 'levels' price levels.
        A wider view of order flow imbalance capturing queue depth further
        from the touch.
        """
        bid_items = list(book._bids.items())[:levels]
        ask_items = list(book._asks.items())[:levels]
        if not bid_items or not ask_items:
            return None
        total_bid = sum(lvl.total_quantity for _, lvl in bid_items)
        total_ask = sum(lvl.total_quantity for _, lvl in ask_items)
        denom = total_bid + total_ask
        if denom == Decimal("0"):
            return None
        return (total_bid - total_ask) / denom

    @staticmethod
    def estimated_price_impact(
        book: L3OrderBook,
        quantity: Decimal,
        side: OrderSide,
    ) -> Optional[Decimal]:
        """
        Walk the book to estimate the average execution price for a market
        order of 'quantity'. Returns the average fill price, or None if the
        book does not have enough liquidity.
        This is sometimes called the 'walk-the-book' impact model and is
        a simple baseline for pre-trade transaction cost analysis (TCA).
        """
        passive_book = book._asks if side == OrderSide.BUY else book._bids
        if not passive_book:
            return None
        remaining = quantity
        total_notional = Decimal("0")
        for price, level in passive_book.items():
            if remaining <= Decimal("0"):
                break
            fill_here = min(remaining, level.total_quantity)
            total_notional += fill_here * price
            remaining -= fill_here
        if remaining > Decimal("0"):
            return None  # Insufficient liquidity
        avg_price = total_notional / quantity
        return avg_price

    @staticmethod
    def price_impact_bps(
        book: L3OrderBook,
        quantity: Decimal,
        side: OrderSide,
    ) -> Optional[Decimal]:
        """
        Price impact expressed in basis points relative to mid price.
        Positive means adverse (you pay more / receive less than mid).
        """
        mid = book.mid_price
        avg = BookMetrics.estimated_price_impact(book, quantity, side)
        if mid is None or avg is None or mid == Decimal("0"):
            return None
        impact = (avg - mid) / mid * Decimal("10000")
        return impact if side == OrderSide.BUY else -impact

    @staticmethod
    def book_pressure(book: L3OrderBook, levels: int = 3) -> Dict:
        """
        Summary of pressure at each of the top N levels — useful for
        building feature vectors for ML-based price prediction.
        """
        bid_items = list(book._bids.items())[:levels]
        ask_items = list(book._asks.items())[:levels]
        return {
            "bid_prices":     [p for p, _ in bid_items],
            "bid_quantities": [lvl.total_quantity for _, lvl in bid_items],
            "bid_counts":     [lvl.order_count for _, lvl in bid_items],
            "ask_prices":     [p for p, _ in ask_items],
            "ask_quantities": [lvl.total_quantity for _, lvl in ask_items],
            "ask_counts":     [lvl.order_count for _, lvl in ask_items],
        }

    @staticmethod
    def kyle_lambda_estimate(
        price_changes: List[Decimal],
        signed_volumes: List[Decimal],
    ) -> Optional[float]:
        """
        Estimate Kyle's lambda — the price impact coefficient.
        From Kyle (1985): ΔP_t = λ * Q_t + ε_t
        where Q_t = signed order flow (positive = buy, negative = sell).
        λ = Cov(ΔP, Q) / Var(Q)
        Higher lambda means the market is less liquid: a given order size
        moves price more.
        Returns None if insufficient data or zero variance.
        """
        n = len(price_changes)
        if n < 2 or len(signed_volumes) != n:
            return None
        dp = [float(x) for x in price_changes]
        q = [float(x) for x in signed_volumes]
        mean_dp = sum(dp) / n
        mean_q = sum(q) / n
        cov = sum((dp[i] - mean_dp) * (q[i] - mean_q) for i in range(n)) / (n - 1)
        var_q = sum((q[i] - mean_q) ** 2 for i in range(n)) / (n - 1)
        if var_q == 0:
            return None
        return cov / var_q
