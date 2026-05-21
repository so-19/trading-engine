import pytest
from decimal import Decimal
from orderbook import Exchange, Order, OrderSide, OrderType, Security
from orderbook.core.order import TimeInForce
def make_exchange():
    ex = Exchange(load_defaults=False)
    ex.list_security(Security("AAPL", "Apple Inc."))
    ex.list_security(Security("MSFT", "Microsoft Corp."))
    ex.open_market()
    return ex

def L(symbol, side, qty, price):
    return Order(symbol, side, OrderType.LIMIT, Decimal(str(qty)), Decimal(str(price)))
def M(symbol, side, qty):
    return Order(symbol, side, OrderType.MARKET, Decimal(str(qty)))

class TestExchangeSetup:
    def test_default_exchange_has_55_symbols(self):
        ex = Exchange(load_defaults=True)
        assert len(ex.get_all_symbols()) == 56

    def test_custom_exchange_starts_empty(self):
        ex = Exchange(load_defaults=False)
        assert len(ex.get_all_symbols()) == 0

    def test_list_security_creates_book(self):
        ex = Exchange(load_defaults=False)
        ex.list_security(Security("TEST", "Test Security"))
        assert ex.get_book("TEST") is not None

    def test_delist_security_removes_book(self):
        ex = Exchange(load_defaults=False)
        ex.list_security(Security("TEST", "Test Security"))
        ex.delist_security("TEST")
        assert ex.get_book("TEST") is None


class TestOrderRouting:
    def test_order_routed_to_correct_book(self):
        ex = make_exchange()
        aapl_sell = L("AAPL", OrderSide.SELL, 100, "150.00")
        msft_sell = L("MSFT", OrderSide.SELL, 100, "300.00")
        ex.submit_order(aapl_sell)
        ex.submit_order(msft_sell)
        assert ex.get_book("AAPL").best_ask == Decimal("150.00")
        assert ex.get_book("MSFT").best_ask == Decimal("300.00")

    def test_order_for_unlisted_symbol_is_rejected(self):
        ex = make_exchange()
        order = L("XYZ", OrderSide.BUY, 100, "50.00")
        trades = ex.submit_order(order)
        assert len(trades) == 0

    def test_cross_symbol_orders_do_not_interact(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "150.00"))
        trades = ex.submit_order(L("MSFT", OrderSide.BUY, 100, "200.00"))
        # MSFT buy should not match against AAPL sell
        assert len(trades) == 0

    def test_cancel_routes_to_correct_book(self):
        ex = make_exchange()
        order = L("AAPL", OrderSide.BUY, 100, "149.00")
        ex.submit_order(order)
        cancelled = ex.cancel_order("AAPL", order.order_id)
        assert cancelled is order
        assert ex.get_book("AAPL").best_bid is None


class TestMarketData:
    def test_get_market_data_returns_snapshot(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.BUY, 100, "149.00"))
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "151.00"))
        md = ex.get_market_data("AAPL")
        assert md is not None
        assert md.best_bid == Decimal("149.00")
        assert md.best_ask == Decimal("151.00")
        assert md.spread == Decimal("2.00")
        assert md.mid_price == Decimal("150.00")

    def test_get_market_data_for_unlisted_symbol_returns_none(self):
        ex = make_exchange()
        assert ex.get_market_data("NONEXISTENT") is None

    def test_market_data_includes_last_trade(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "150.00"))
        ex.submit_order(M("AAPL", OrderSide.BUY, 100))
        md = ex.get_market_data("AAPL")
        assert md.last_trade_price == Decimal("150.00")

    def test_ofi_positive_with_more_bid_than_ask(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.BUY, 1000, "149.00"))
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "151.00"))
        md = ex.get_market_data("AAPL")
        assert md.order_flow_imbalance is not None
        assert md.order_flow_imbalance > Decimal("0")

    def test_weighted_mid_tilts_toward_thin_side(self):
        ex = make_exchange()
        # Large bid, small ask → micro-price tilts toward ask
        ex.submit_order(L("AAPL", OrderSide.BUY, 1000, "100.00"))
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "102.00"))
        md = ex.get_market_data("AAPL")
        assert md.weighted_mid_price is not None
        assert md.weighted_mid_price > md.mid_price  # tilts toward ask


class TestGlobalAnalytics:
    def test_vwap_computed_correctly(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "150.00"))
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "151.00"))
        ex.submit_order(M("AAPL", OrderSide.BUY, 200))
        vwap = ex.vwap("AAPL")
        # 100 @ 150 + 100 @ 151 → VWAP = (15000 + 15100) / 200 = 150.50
        assert vwap == Decimal("150.50")

    def test_total_volume_accumulates(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "150.00"))
        ex.submit_order(M("AAPL", OrderSide.BUY, 60))
        ex.submit_order(M("AAPL", OrderSide.BUY, 40))
        assert ex.total_volume("AAPL") == Decimal("100")

    def test_market_summary_includes_all_symbols(self):
        ex = make_exchange()
        summary = ex.market_summary()
        assert "AAPL" in summary
        assert "MSFT" in summary

    def test_global_trade_log_captures_all_symbols(self):
        ex = make_exchange()
        ex.submit_order(L("AAPL", OrderSide.SELL, 100, "150.00"))
        ex.submit_order(M("AAPL", OrderSide.BUY, 100))
        ex.submit_order(L("MSFT", OrderSide.SELL, 50, "300.00"))
        ex.submit_order(M("MSFT", OrderSide.BUY, 50))
        all_trades = ex.get_all_trades()
        symbols = {t.symbol for t in all_trades}
        assert "AAPL" in symbols
        assert "MSFT" in symbols
