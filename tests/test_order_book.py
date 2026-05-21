"""
Tests for L3OrderBook - resting, cancellation, modification, and book state queries.
"""
import pytest
from decimal import Decimal
from orderbook.core.order import Order, OrderSide, OrderType, OrderStatus, TimeInForce
from orderbook.core.order_book import L3OrderBook

def book(symbol="AAPL"):
    return L3OrderBook(symbol)
def limit(side, qty, price, symbol="AAPL", tif=TimeInForce.GTC):
    return Order(symbol, side, OrderType.LIMIT, Decimal(str(qty)), Decimal(str(price)), time_in_force=tif)


def market(side, qty, symbol="AAPL"):
    return Order(symbol, side, OrderType.MARKET, Decimal(str(qty)))

class TestEmptyBook:
    def test_best_bid_is_none_when_empty(self):
        b = book()
        assert b.best_bid is None

    def test_best_ask_is_none_when_empty(self):
        b = book()
        assert b.best_ask is None

    def test_spread_is_none_when_empty(self):
        b = book()
        assert b.spread is None

    def test_mid_price_is_none_when_empty(self):
        b = book()
        assert b.mid_price is None


class TestLimitOrderResting:
    def test_buy_limit_rests_when_no_crossing_ask(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        trades = b.submit_order(o)
        assert len(trades) == 0
        assert b.best_bid == Decimal("149.00")
        assert o.status == OrderStatus.OPEN

    def test_sell_limit_rests_when_no_crossing_bid(self):
        b = book()
        o = limit(OrderSide.SELL, 100, "151.00")
        trades = b.submit_order(o)
        assert len(trades) == 0
        assert b.best_ask == Decimal("151.00")

    def test_multiple_bids_at_different_prices(self):
        b = book()
        b.submit_order(limit(OrderSide.BUY, 100, "149.00"))
        b.submit_order(limit(OrderSide.BUY, 100, "148.50"))
        b.submit_order(limit(OrderSide.BUY, 100, "150.00"))
        assert b.best_bid == Decimal("150.00")

    def test_multiple_asks_at_different_prices(self):
        b = book()
        b.submit_order(limit(OrderSide.SELL, 100, "151.00"))
        b.submit_order(limit(OrderSide.SELL, 100, "150.50"))
        b.submit_order(limit(OrderSide.SELL, 100, "152.00"))
        assert b.best_ask == Decimal("150.50")

    def test_spread_computed_correctly(self):
        b = book()
        b.submit_order(limit(OrderSide.BUY, 100, "149.00"))
        b.submit_order(limit(OrderSide.SELL, 100, "151.00"))
        assert b.spread == Decimal("2.00")

    def test_mid_price_computed_correctly(self):
        b = book()
        b.submit_order(limit(OrderSide.BUY, 100, "149.00"))
        b.submit_order(limit(OrderSide.SELL, 100, "151.00"))
        assert b.mid_price == Decimal("150.00")

    def test_order_registered_in_order_map(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o)
        assert b.get_order(o.order_id) is o


class TestOrderCancellation:
    def test_cancel_resting_bid(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o)
        cancelled = b.cancel_order(o.order_id)
        assert cancelled is o
        assert o.status == OrderStatus.CANCELLED
        assert b.best_bid is None

    def test_cancel_removes_price_level_when_last_order(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o)
        b.cancel_order(o.order_id)
        assert Decimal("149.00") not in b._bids

    def test_cancel_preserves_other_orders_at_same_price(self):
        b = book()
        o1 = limit(OrderSide.BUY, 100, "149.00")
        o2 = limit(OrderSide.BUY, 200, "149.00")
        b.submit_order(o1)
        b.submit_order(o2)
        b.cancel_order(o1.order_id)
        level = b._bids[Decimal("149.00")]
        assert level.order_count == 1
        assert level.front() is o2

    def test_cancel_nonexistent_returns_none(self):
        b = book()
        result = b.cancel_order("nonexistent-id")
        assert result is None

    def test_cancel_deregisters_from_order_map(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o)
        b.cancel_order(o.order_id)
        assert b.get_order(o.order_id) is None


class TestOrderModification:
    def test_quantity_decrease_preserves_queue_position(self):
        b = book()
        o1 = limit(OrderSide.BUY, 200, "149.00")
        o2 = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o1)
        b.submit_order(o2)
        b.modify_order(o1.order_id, new_quantity=Decimal("150"))
        level = b._bids[Decimal("149.00")]
        assert level.front() is o1  # still at front of queue
        assert o1.remaining_quantity == Decimal("150")

    def test_quantity_increase_loses_queue_position(self):
        b = book()
        o1 = limit(OrderSide.BUY, 100, "149.00")
        o2 = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o1)
        b.submit_order(o2)
        b.modify_order(o1.order_id, new_quantity=Decimal("300"))
        level = b._bids[Decimal("149.00")]
        assert level.front() is o2  # o2 is now at front after o1 was re-queued

    def test_price_change_loses_queue_position(self):
        b = book()
        o = limit(OrderSide.BUY, 100, "149.00")
        b.submit_order(o)
        b.modify_order(o.order_id, new_price=Decimal("149.50"))
        assert Decimal("149.00") not in b._bids
        assert b.best_bid == Decimal("149.50")

    def test_modify_nonexistent_order_returns_none(self):
        b = book()
        result = b.modify_order("nonexistent", new_quantity=Decimal("50"))
        assert result is None


class TestBookDepthSnapshot:
    def test_get_depth_returns_correct_structure(self):
        b = book()
        b.submit_order(limit(OrderSide.BUY, 100, "149.00"))
        b.submit_order(limit(OrderSide.SELL, 200, "151.00"))
        depth = b.get_depth(10)
        assert "bids" in depth
        assert "asks" in depth
        assert depth["bids"][0]["price"] == Decimal("149.00")
        assert depth["bids"][0]["quantity"] == Decimal("100")
        assert depth["asks"][0]["price"] == Decimal("151.00")

    def test_get_depth_aggregates_multiple_orders_at_same_price(self):
        b = book()
        b.submit_order(limit(OrderSide.BUY, 100, "149.00"))
        b.submit_order(limit(OrderSide.BUY, 50, "149.00"))
        depth = b.get_depth(5)
        assert depth["bids"][0]["quantity"] == Decimal("150")
        assert depth["bids"][0]["order_count"] == 2

    def test_get_depth_respects_level_limit(self):
        b = book()
        for i in range(10):
            b.submit_order(limit(OrderSide.BUY, 100, f"14{i}.00"))
        depth = b.get_depth(3)
        assert len(depth["bids"]) == 3


class TestValidation:
    def test_reject_zero_quantity(self):
        b = book()
        o = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("0"), Decimal("150"))
        trades = b.submit_order(o)
        assert o.status == OrderStatus.REJECTED
        assert len(trades) == 0

    def test_reject_limit_without_price(self):
        b = book()
        o = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"))
        trades = b.submit_order(o)
        assert o.status == OrderStatus.REJECTED

    def test_reject_stop_without_stop_price(self):
        b = book()
        o = Order("AAPL", OrderSide.BUY, OrderType.STOP_MARKET, Decimal("100"))
        trades = b.submit_order(o)
        assert o.status == OrderStatus.REJECTED

    def test_reject_negative_price(self):
        b = book()
        o = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), Decimal("-1"))
        trades = b.submit_order(o)
        assert o.status == OrderStatus.REJECTED
