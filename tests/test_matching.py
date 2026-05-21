"""
Tests for the matching engine - price-time priority, partial fills, market orders, IOC/FOK, and stop order triggers.
"""
import pytest
from decimal import Decimal
from orderbook.core.order import Order, OrderSide, OrderType, OrderStatus, TimeInForce
from orderbook.core.order_book import L3OrderBook
def book():
    return L3OrderBook("TEST")


def L(side, qty, price, tif=TimeInForce.GTC):
    return Order("TEST", side, OrderType.LIMIT, Decimal(str(qty)), Decimal(str(price)), time_in_force=tif)


def M(side, qty):
    return Order("TEST", side, OrderType.MARKET, Decimal(str(qty)))


def stop_market(side, qty, stop_price):
    return Order("TEST", side, OrderType.STOP_MARKET, Decimal(str(qty)), stop_price=Decimal(str(stop_price)))


def stop_limit(side, qty, stop_price, limit_price):
    return Order(
        "TEST", side, OrderType.STOP_LIMIT, Decimal(str(qty)),
        price=Decimal(str(limit_price)),
        stop_price=Decimal(str(stop_price)),
    )


class TestLimitVsLimit:
    def test_crossing_limit_generates_one_trade(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(L(OrderSide.BUY, 100, "100.00"))
        assert len(trades) == 1

    def test_trade_price_is_makers_price(self):
        """Taker executes at the maker's (resting) price."""
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(L(OrderSide.BUY, 100, "101.00"))
        assert trades[0].price == Decimal("100.00")

    def test_both_orders_fully_filled(self):
        b = book()
        sell = L(OrderSide.SELL, 100, "100.00")
        buy = L(OrderSide.BUY, 100, "100.00")
        b.submit_order(sell)
        b.submit_order(buy)
        assert sell.status == OrderStatus.FILLED
        assert buy.status == OrderStatus.FILLED

    def test_buy_above_ask_executes_at_ask(self):
        """Buy at $102 against ask at $100 — trade at $100 (maker price)."""
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(L(OrderSide.BUY, 100, "102.00"))
        assert trades[0].price == Decimal("100.00")

    def test_buy_below_ask_does_not_cross(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(L(OrderSide.BUY, 100, "99.00"))
        assert len(trades) == 0
        assert b.best_bid == Decimal("99.00")
        assert b.best_ask == Decimal("100.00")

    def test_sell_below_bid_executes_at_bid(self):
        b = book()
        b.submit_order(L(OrderSide.BUY, 100, "100.00"))
        trades = b.submit_order(L(OrderSide.SELL, 100, "98.00"))
        assert trades[0].price == Decimal("100.00")

    def test_partial_fill_taker_rests_remainder(self):
        """Taker qty 200 against maker qty 100 → taker partially filled, rest rests."""
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        buy = L(OrderSide.BUY, 200, "100.00")
        trades = b.submit_order(buy)
        assert len(trades) == 1
        assert trades[0].quantity == Decimal("100")
        assert buy.status == OrderStatus.PARTIALLY_FILLED
        assert buy.remaining_quantity == Decimal("100")
        assert b.best_bid == Decimal("100.00")

    def test_partial_fill_maker_consumed(self):
        """Taker qty 50 against maker qty 100 → maker partially filled, remains in book."""
        b = book()
        sell = L(OrderSide.SELL, 100, "100.00")
        b.submit_order(sell)
        b.submit_order(L(OrderSide.BUY, 50, "100.00"))
        assert sell.status == OrderStatus.PARTIALLY_FILLED
        assert sell.remaining_quantity == Decimal("50")
        assert b.best_ask == Decimal("100.00")

    def test_book_empty_after_full_fill(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        b.submit_order(L(OrderSide.BUY, 100, "100.00"))
        assert b.best_bid is None
        assert b.best_ask is None


class TestFIFOPriority:
    def test_first_order_fills_first(self):
        """Two orders at same price: first submitted fills first (FIFO)."""
        b = book()
        sell1 = L(OrderSide.SELL, 100, "100.00")
        sell2 = L(OrderSide.SELL, 100, "100.00")
        b.submit_order(sell1)
        b.submit_order(sell2)
        b.submit_order(L(OrderSide.BUY, 100, "100.00"))
        assert sell1.status == OrderStatus.FILLED
        assert sell2.status == OrderStatus.OPEN  # untouched

    def test_higher_bid_fills_first(self):
        """Sell order matches against the highest bid first."""
        b = book()
        bid_low = L(OrderSide.BUY, 100, "99.00")
        bid_high = L(OrderSide.BUY, 100, "101.00")
        b.submit_order(bid_low)
        b.submit_order(bid_high)
        b.submit_order(L(OrderSide.SELL, 100, "99.00"))
        assert bid_high.status == OrderStatus.FILLED
        assert bid_low.status == OrderStatus.OPEN

    def test_lower_ask_fills_first(self):
        """Buy order matches against the lowest ask first."""
        b = book()
        ask_high = L(OrderSide.SELL, 100, "101.00")
        ask_low = L(OrderSide.SELL, 100, "100.00")
        b.submit_order(ask_high)
        b.submit_order(ask_low)
        b.submit_order(L(OrderSide.BUY, 100, "101.00"))
        assert ask_low.status == OrderStatus.FILLED
        assert ask_high.status == OrderStatus.OPEN

    def test_sweep_multiple_levels(self):
        """Large market order sweeps through multiple price levels."""
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        b.submit_order(L(OrderSide.SELL, 100, "101.00"))
        b.submit_order(L(OrderSide.SELL, 100, "102.00"))
        trades = b.submit_order(M(OrderSide.BUY, 300))
        assert len(trades) == 3
        assert b.best_ask is None


class TestMarketOrders:
    def test_market_buy_against_ask(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(M(OrderSide.BUY, 100))
        assert len(trades) == 1
        assert trades[0].quantity == Decimal("100")

    def test_market_sell_against_bid(self):
        b = book()
        b.submit_order(L(OrderSide.BUY, 100, "100.00"))
        trades = b.submit_order(M(OrderSide.SELL, 100))
        assert len(trades) == 1

    def test_market_order_cancelled_if_no_liquidity(self):
        b = book()
        order = M(OrderSide.BUY, 100)
        trades = b.submit_order(order)
        assert len(trades) == 0
        assert order.status == OrderStatus.CANCELLED

    def test_market_order_partially_filled_then_cancelled(self):
        """Market order gets 50 of 100 filled; remaining 50 is cancelled."""
        b = book()
        b.submit_order(L(OrderSide.SELL, 50, "100.00"))
        mo = M(OrderSide.BUY, 100)
        trades = b.submit_order(mo)
        assert len(trades) == 1
        assert trades[0].quantity == Decimal("50")
        assert mo.status == OrderStatus.CANCELLED
        # No remaining order in the book
        assert b.best_bid is None

    def test_last_trade_price_updated_after_fill(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        b.submit_order(M(OrderSide.BUY, 100))
        assert b.last_trade_price == Decimal("100.00")


class TestIOCOrders:
    def test_ioc_fills_crossing_portion(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 50, "100.00"))
        ioc = L(OrderSide.BUY, 100, "100.00", tif=TimeInForce.IOC)
        trades = b.submit_order(ioc)
        assert len(trades) == 1
        assert trades[0].quantity == Decimal("50")

    def test_ioc_remainder_cancelled(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 50, "100.00"))
        ioc = L(OrderSide.BUY, 100, "100.00", tif=TimeInForce.IOC)
        b.submit_order(ioc)
        assert ioc.status == OrderStatus.CANCELLED
        assert b.best_bid is None  # no remainder resting

    def test_ioc_fully_cancelled_when_no_crossing(self):
        b = book()
        ioc = L(OrderSide.BUY, 100, "99.00", tif=TimeInForce.IOC)
        trades = b.submit_order(ioc)
        assert len(trades) == 0
        assert ioc.status == OrderStatus.CANCELLED


class TestFOKOrders:
    def test_fok_executes_when_fully_fillable(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 200, "100.00"))
        fok = L(OrderSide.BUY, 100, "100.00", tif=TimeInForce.FOK)
        trades = b.submit_order(fok)
        assert len(trades) == 1
        assert fok.status == OrderStatus.FILLED

    def test_fok_rejected_when_not_fully_fillable(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 50, "100.00"))
        fok = L(OrderSide.BUY, 100, "100.00", tif=TimeInForce.FOK)
        trades = b.submit_order(fok)
        assert len(trades) == 0
        assert fok.status == OrderStatus.REJECTED

    def test_fok_rejected_leaves_book_unchanged(self):
        b = book()
        sell = L(OrderSide.SELL, 50, "100.00")
        b.submit_order(sell)
        fok = L(OrderSide.BUY, 100, "100.00", tif=TimeInForce.FOK)
        b.submit_order(fok)
        # Sell order should be untouched
        assert sell.status == OrderStatus.OPEN
        assert sell.filled_quantity == Decimal("0")


class TestStopOrders:
    def test_stop_buy_parks_in_stop_book(self):
        b = book()
        o = stop_market(OrderSide.BUY, 100, "105.00")
        b.submit_order(o)
        assert o.status == OrderStatus.OPEN
        assert Decimal("105.00") in b._stop_buys

    def test_stop_sell_parks_in_stop_book(self):
        b = book()
        o = stop_market(OrderSide.SELL, 100, "95.00")
        b.submit_order(o)
        assert Decimal("95.00") in b._stop_sells

    def test_stop_buy_triggers_on_price_rise(self):
        """Stop-buy at 105 triggers when a trade happens at >= 105."""
        b = book()
        # Seed liquidity so the triggered market order can fill
        b.submit_order(L(OrderSide.SELL, 200, "106.00"))
        stop = stop_market(OrderSide.BUY, 100, "105.00")
        b.submit_order(stop)
        # Trigger: drive price to 106 with a real trade
        b.submit_order(L(OrderSide.BUY, 100, "106.00"))
        b.submit_order(L(OrderSide.SELL, 100, "106.00"))
        trade_seller = L(OrderSide.SELL, 100, "105.00")
        b.submit_order(L(OrderSide.BUY, 100, "106.00"))
        b.submit_order(trade_seller)
        # After trades above, stop at 105 should have been triggered
        # (last_trade_price >= 105)
        # Verify it's no longer in the stop book
        assert Decimal("105.00") not in b._stop_buys

    def test_stop_limit_triggers_and_rests_as_limit(self):
        """Stop-limit: on trigger, a limit order is placed at the specified price."""
        b = book()
        # Place a stop-limit buy: trigger at 105, limit price 106
        sl = stop_limit(OrderSide.BUY, 100, stop_price="105.00", limit_price="106.00")
        b.submit_order(sl)
        # Seed ask above trigger so the activated limit can potentially rest
        b.submit_order(L(OrderSide.SELL, 100, "107.00"))
        # Now trigger by pushing price to 105
        b.submit_order(L(OrderSide.BUY, 50, "105.00"))
        b.submit_order(L(OrderSide.SELL, 50, "105.00"))
        # Stop should be cleared
        assert Decimal("105.00") not in b._stop_buys

    def test_stop_sell_triggers_on_price_fall(self):
        """Stop-sell at 95 triggers when a trade happens at <= 95."""
        b = book()
        b.submit_order(L(OrderSide.BUY, 200, "94.00"))
        stop = stop_market(OrderSide.SELL, 100, "95.00")
        b.submit_order(stop)
        # Drive price to 95
        b.submit_order(L(OrderSide.SELL, 100, "95.00"))
        b.submit_order(L(OrderSide.BUY, 100, "95.00"))
        assert Decimal("95.00") not in b._stop_sells

    def test_cancel_stop_order(self):
        b = book()
        o = stop_market(OrderSide.BUY, 100, "105.00")
        b.submit_order(o)
        result = b.cancel_order(o.order_id)
        assert result is o
        assert o.status == OrderStatus.CANCELLED
        assert Decimal("105.00") not in b._stop_buys


class TestMultipleFillsAndVWAP:
    def test_maker_vwap_across_multiple_fills(self):
        """
        A passive sell of 100 gets filled in three chunks:
        30 @ 100, 30 @ 100, 40 @ 100 → avg fill = 100 exactly.
        """
        b = book()
        sell = L(OrderSide.SELL, 100, "100.00")
        b.submit_order(sell)
        b.submit_order(M(OrderSide.BUY, 30))
        b.submit_order(M(OrderSide.BUY, 30))
        b.submit_order(M(OrderSide.BUY, 40))
        assert sell.status == OrderStatus.FILLED
        assert sell.avg_fill_price == Decimal("100.00")

    def test_trade_quantity_matches_fill(self):
        b = book()
        b.submit_order(L(OrderSide.SELL, 100, "100.00"))
        trades = b.submit_order(M(OrderSide.BUY, 60))
        assert sum(t.quantity for t in trades) == Decimal("60")

    def test_sequence_increments_per_order(self):
        b = book()
        assert b.sequence == 0
        b.submit_order(L(OrderSide.BUY, 100, "99.00"))
        assert b.sequence == 1
        b.submit_order(L(OrderSide.SELL, 100, "101.00"))
        assert b.sequence == 2
