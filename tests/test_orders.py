"""Tests for Order dataclass - construction, fills, cancellations."""

import pytest
from decimal import Decimal
from orderbook.core.order import Order, OrderSide, OrderType, OrderStatus, TimeInForce
def make_limit_buy(qty="100", price="150.00", symbol="AAPL"):
    return Order(
        symbol=symbol,
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=Decimal(qty),
        price=Decimal(price),
    )


def make_market_sell(qty="50", symbol="AAPL"):
    return Order(
        symbol=symbol,
        side=OrderSide.SELL,
        order_type=OrderType.MARKET,
        quantity=Decimal(qty),
    )
class TestOrderConstruction:
    def test_decimal_coercion_from_str(self):
        o = Order("X", OrderSide.BUY, OrderType.LIMIT, "100", "50.25")
        assert isinstance(o.quantity, Decimal)
        assert isinstance(o.price, Decimal)
        assert o.quantity == Decimal("100")
        assert o.price == Decimal("50.25")

    def test_decimal_coercion_from_float(self):
        o = Order("X", OrderSide.BUY, OrderType.LIMIT, 100, 50.25)
        assert isinstance(o.quantity, Decimal)
        assert isinstance(o.price, Decimal)

    def test_initial_status_is_pending(self):
        o = make_limit_buy()
        assert o.status == OrderStatus.PENDING

    def test_remaining_quantity_equals_quantity_before_any_fill(self):
        o = make_limit_buy(qty="200")
        assert o.remaining_quantity == Decimal("200")

    def test_order_id_is_unique(self):
        ids = {make_limit_buy().order_id for _ in range(1000)}
        assert len(ids) == 1000

    def test_market_order_has_no_price(self):
        o = make_market_sell()
        assert o.price is None

    def test_stop_price_coercion(self):
        o = Order("X", OrderSide.BUY, OrderType.STOP_LIMIT, 100, "151.00", stop_price="149.50")
        assert isinstance(o.stop_price, Decimal)
        assert o.stop_price == Decimal("149.50")


class TestOrderFill:
    def test_partial_fill_updates_status(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("40"), Decimal("150.00"))
        assert o.status == OrderStatus.PARTIALLY_FILLED
        assert o.filled_quantity == Decimal("40")
        assert o.remaining_quantity == Decimal("60")

    def test_full_fill_updates_status(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("100"), Decimal("150.00"))
        assert o.status == OrderStatus.FILLED
        assert o.remaining_quantity == Decimal("0")

    def test_avg_fill_price_single_fill(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("100"), Decimal("150.50"))
        assert o.avg_fill_price == Decimal("150.50")

    def test_avg_fill_price_multiple_fills(self):
        """VWAP across fills: 50 @ 100 and 50 @ 110 → avg = 105."""
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("50"), Decimal("100"))
        o.fill(Decimal("50"), Decimal("110"))
        assert o.avg_fill_price == Decimal("105")

    def test_avg_fill_price_weighted_correctly(self):
        """70 @ 100 + 30 @ 120 → VWAP = (7000+3600)/100 = 106."""
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("70"), Decimal("100"))
        o.fill(Decimal("30"), Decimal("120"))
        assert o.avg_fill_price == Decimal("106")


class TestOrderCancel:
    def test_cancel_open_order(self):
        o = make_limit_buy()
        o.status = OrderStatus.OPEN
        result = o.cancel()
        assert result is True
        assert o.status == OrderStatus.CANCELLED

    def test_cancel_partially_filled_order(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("50"), Decimal("150"))
        result = o.cancel()
        assert result is True
        assert o.status == OrderStatus.CANCELLED

    def test_cannot_cancel_filled_order(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("100"), Decimal("150"))
        result = o.cancel()
        assert result is False
        assert o.status == OrderStatus.FILLED

    def test_cannot_cancel_already_cancelled(self):
        o = make_limit_buy()
        o.status = OrderStatus.OPEN
        o.cancel()
        result = o.cancel()
        assert result is False


class TestOrderProperties:
    def test_is_active_when_open(self):
        o = make_limit_buy()
        o.status = OrderStatus.OPEN
        assert o.is_active is True

    def test_is_active_when_partially_filled(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("30"), Decimal("150"))
        assert o.is_active is True

    def test_not_active_when_filled(self):
        o = make_limit_buy(qty="100")
        o.status = OrderStatus.OPEN
        o.fill(Decimal("100"), Decimal("150"))
        assert o.is_active is False

    def test_is_terminal_when_cancelled(self):
        o = make_limit_buy()
        o.status = OrderStatus.OPEN
        o.cancel()
        assert o.is_terminal is True

    def test_equality_by_order_id(self):
        o1 = make_limit_buy()
        o2 = make_limit_buy()
        assert o1 != o2
        o1_copy = Order(
            symbol=o1.symbol,
            side=o1.side,
            order_type=o1.order_type,
            quantity=o1.quantity,
            price=o1.price,
            order_id=o1.order_id,
        )
        assert o1 == o1_copy
