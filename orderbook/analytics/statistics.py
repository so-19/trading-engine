from __future__ import annotations
from collections import deque
from decimal import Decimal
from typing import Deque, List, Optional, Tuple
from ..core.order import OrderSide
from ..core.trade import Trade
class TradeStatistics:
    """
    Streaming accumulator for trade-level statistics.
    Computes VWAP, volume, tick-by-tick statistics, and Kyle's lambda.
    """
    def __init__(self, window: Optional[int] = None) -> None:
        """
        Args:
            window: If set, statistics are computed over the last `window`
                    trades only (rolling window). None means use all trades.
        """
        self._trades: Deque[Trade] = deque(maxlen=window)
        self._total_notional: Decimal = Decimal("0")
        self._total_volume: Decimal = Decimal("0")
        self._window = window

    def add_trade(self, trade: Trade) -> None:
        if self._window is not None and len(self._trades) == self._window:
            oldest = self._trades[0]  # will be evicted
            self._total_notional -= oldest.notional
            self._total_volume -= oldest.quantity
        self._trades.append(trade)
        self._total_notional += trade.notional
        self._total_volume += trade.quantity

    @property
    def vwap(self) -> Optional[Decimal]:
        """Volume-weighted average price across all tracked trades."""
        if self._total_volume == Decimal("0"):
            return None
        return self._total_notional / self._total_volume

    @property
    def total_volume(self) -> Decimal:
        return self._total_volume

    @property
    def total_notional(self) -> Decimal:
        return self._total_notional

    @property
    def trade_count(self) -> int:
        return len(self._trades)

    @property
    def average_trade_size(self) -> Optional[Decimal]:
        if not self._trades:
            return None
        return self._total_volume / Decimal(str(len(self._trades)))

    @property
    def last_price(self) -> Optional[Decimal]:
        return self._trades[-1].price if self._trades else None

    def price_series(self) -> List[Decimal]:
        return [t.price for t in self._trades]

    def volume_series(self) -> List[Decimal]:
        return [t.quantity for t in self._trades]

    def signed_volume_series(self) -> List[Decimal]:
        """
        Returns signed volume: positive for taker buys, negative for taker sells.
        Taker side is inferred from maker_side (taker is the opposite).
        """
        result = []
        for t in self._trades:
            signed = t.quantity if t.taker_side == "BUY" else -t.quantity
            result.append(signed)
        return result

    def price_changes(self) -> List[Decimal]:
        prices = self.price_series()
        return [prices[i] - prices[i - 1] for i in range(1, len(prices))]

    def kyle_lambda(self) -> Optional[float]:
        """
        Estimate Kyle's lambda from trade history.
        ΔP_t = λ * signed_volume_t + ε
        Requires at least 3 trades for a meaningful estimate.
        """
        prices = self.price_series()
        signed_vols = self.signed_volume_series()
        if len(prices) < 3:
            return None
        dp = [float(prices[i] - prices[i - 1]) for i in range(1, len(prices))]
        sv = [float(signed_vols[i]) for i in range(1, len(signed_vols))]
        n = len(dp)
        mean_dp = sum(dp) / n
        mean_sv = sum(sv) / n
        cov = sum((dp[i] - mean_dp) * (sv[i] - mean_sv) for i in range(n))
        var_sv = sum((sv[i] - mean_sv) ** 2 for i in range(n))
        if var_sv == 0:
            return None
        return cov / var_sv

    def realized_volatility(self, annualize: bool = False) -> Optional[float]:
        """
        Realized volatility from log returns of trade prices.
        If annualize=True, assumes 252 trading days and 23,400 seconds/day
        (i.e., multiplies by sqrt(252 * 23400) for tick-level data).
        """
        prices = self.price_series()
        if len(prices) < 2:
            return None
        import math
        log_returns = [
            math.log(float(prices[i]) / float(prices[i - 1]))
            for i in range(1, len(prices))
            if float(prices[i - 1]) > 0
        ]
        if not log_returns:
            return None
        n = len(log_returns)
        mean_r = sum(log_returns) / n
        variance = sum((r - mean_r) ** 2 for r in log_returns) / max(n - 1, 1)
        rv = math.sqrt(variance)
        if annualize:
            rv *= math.sqrt(252 * 23400)
        return rv

    def price_range(self) -> Optional[Tuple[Decimal, Decimal]]:
        """(low, high) across all tracked trades."""
        if not self._trades:
            return None
        prices = [t.price for t in self._trades]
        return min(prices), max(prices)

    def reset(self) -> None:
        self._trades.clear()
        self._total_notional = Decimal("0")
        self._total_volume = Decimal("0")

    def __repr__(self) -> str:
        return (
            f"TradeStatistics(trades={self.trade_count}, "
            f"volume={self.total_volume}, vwap={self.vwap})"
        )

class BookImbalanceTracker:
    """
    Tracks changes in best bid/ask size between book updates to compute
    the delta-based Order Flow Imbalance (OFI).
    OFI_t = ΔBid_t - ΔAsk_t
    where ΔBid_t = bid_size_t - bid_size_{t-1} if price unchanged,
                    bid_size_t                    if price improved,
                   -bid_size_{t-1}                if price worsened.
    """
    def __init__(self) -> None:
        self._prev_bid_price: Optional[Decimal] = None
        self._prev_bid_qty: Optional[Decimal] = None
        self._prev_ask_price: Optional[Decimal] = None
        self._prev_ask_qty: Optional[Decimal] = None
        self._ofi_series: List[Decimal] = []

    def update(
        self,
        bid_price: Optional[Decimal],
        bid_qty: Optional[Decimal],
        ask_price: Optional[Decimal],
        ask_qty: Optional[Decimal],
    ) -> Optional[Decimal]:
        """
        Update with new best bid/ask state and return the OFI increment.
        """
        ofi: Optional[Decimal] = None

        if (
            self._prev_bid_price is not None
            and self._prev_ask_price is not None
            and bid_price is not None
            and ask_price is not None
        ):
            # Bid side delta
            if bid_price > self._prev_bid_price:
                delta_bid = bid_qty or Decimal("0")
            elif bid_price == self._prev_bid_price:
                delta_bid = (bid_qty or Decimal("0")) - (self._prev_bid_qty or Decimal("0"))
            else:
                delta_bid = -(self._prev_bid_qty or Decimal("0"))
            # Ask side delta
            if ask_price < self._prev_ask_price:
                delta_ask = ask_qty or Decimal("0")
            elif ask_price == self._prev_ask_price:
                delta_ask = (ask_qty or Decimal("0")) - (self._prev_ask_qty or Decimal("0"))
            else:
                delta_ask = -(self._prev_ask_qty or Decimal("0"))
            ofi = delta_bid - delta_ask
            self._ofi_series.append(ofi)
        self._prev_bid_price = bid_price
        self._prev_bid_qty = bid_qty
        self._prev_ask_price = ask_price
        self._prev_ask_qty = ask_qty
        return ofi

    def cumulative_ofi(self) -> Decimal:
        if not self._ofi_series:
            return Decimal("0")
        return sum(self._ofi_series)

    def ofi_series(self) -> List[Decimal]:
        return list(self._ofi_series)

    def reset(self) -> None:
        self._ofi_series.clear()
        self._prev_bid_price = None
        self._prev_bid_qty = None
        self._prev_ask_price = None
        self._prev_ask_qty = None
