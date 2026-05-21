"""
Analytics Demo
Demonstrates the market microstructure analytics layer:
  - Spread, mid price, micro-price (weighted mid)
  - Order Flow Imbalance (OFI) and depth imbalance
  - Price impact estimation (walk-the-book)
  - Kyle's lambda estimation from trade data
  - Realized volatility from tick-by-tick prices
  - BookImbalanceTracker delta-OFI
Run:
    python examples/analytics_demo.py
"""
import random
from decimal import Decimal
from orderbook import Exchange, Order, OrderSide, OrderType, Security, EventType
from orderbook.analytics import BookMetrics, TradeStatistics, BookImbalanceTracker
from orderbook.analytics.metrics import BookMetrics
TICK = Decimal("0.01")
random.seed(0)
def rp(price: float) -> Decimal:
    return Decimal(str(round(price, 2)))
def separator(title):
    print(f"\n{'─' * 60}")
    print(f"  {title}")
    print(f"{'─' * 60}")

def main():
    exchange = Exchange(load_defaults=False)
    exchange.list_security(Security("SPY", "SPDR S&P 500 ETF"))
    exchange.open_market()
    book = exchange.get_book("SPY")
    stats = TradeStatistics()
    ofi_tracker = BookImbalanceTracker()
    exchange.subscribe(EventType.TRADE_EXECUTED, lambda e: stats.add_trade(e.data))
    # Build a two-sided book
    separator("1. Building two-sided order book around SPY $450.00")
    mid = 450.00
    for i in range(1, 6):
        bp = rp(mid - i * 0.01)
        ap = rp(mid + i * 0.01)
        bq = Decimal(str(random.randint(200, 2000)))
        aq = Decimal(str(random.randint(200, 2000)))
        exchange.submit_order(Order("SPY", OrderSide.BUY, OrderType.LIMIT, bq, bp))
        exchange.submit_order(Order("SPY", OrderSide.SELL, OrderType.LIMIT, aq, ap))
    print(f"Best bid :{book.best_bid}")
    print(f"  Best ask : {book.best_ask}")
    print(f"Spread: {book.spread} ({float(book.spread) * 10000 / float(book.mid_price):.2f} bps)")
    print(f"  Mid price: {book.mid_price}")
    # 2. Micro-price (weighted mid)
    separator("2. Micro-price vs simple mid price")
    bid_p, bid_lvl = book._bids.peekitem(0)
    ask_p, ask_lvl = book._asks.peekitem(0)
    print(f"  Best bid qty : {bid_lvl.total_quantity}")
    print(f"  Best ask qty : {ask_lvl.total_quantity}")
    wmp = BookMetrics.weighted_mid_price(book)
    mid_p = book.mid_price
    print(f"  Simple mid   : {mid_p}")
    print(f"  Micro-price  : {wmp:.6f}")
    diff_bps = abs(float(wmp) - float(mid_p)) / float(mid_p) * 10000
    print(f"  Difference   : {diff_bps:.4f} bps")
    print(f"  → Micro-price leans {'toward ask' if wmp > mid_p else 'toward bid'}")
    separator("3. Order Flow Imbalance (OFI)")
    ofi = BookMetrics.order_flow_imbalance(book)
    depth_imb = BookMetrics.depth_imbalance(book, levels=5)
    print(f"  Best-level OFI   : {ofi:+.4f}  (>0 = bid heavy, <0 = ask heavy)")
    print(f"  5-level imbalance: {depth_imb:+.4f}")
    print(f"  Interpretation: {'BUY pressure' if ofi > 0 else 'SELL pressure'} at the touch")
    separator("4. Price impact (walk-the-book model)")
    for qty in [100, 500, 1000, 5000]:
        avg = BookMetrics.estimated_price_impact(book, Decimal(str(qty)), OrderSide.BUY)
        bps = BookMetrics.price_impact_bps(book, Decimal(str(qty)), OrderSide.BUY)
        if avg and bps:
            print(f"  Buy {qty:>5} shares: avg fill = {avg:.4f}, "
                  f"impact = {bps:.2f} bps, "
                  f"slippage = {float(avg - book.best_ask):.4f}")
        else:
            print(f"  Buy {qty:>5} shares: insufficient liquidity")
    separator("5. Execute a series of trades and compute VWAP")
    for _ in range(20):
        side = random.choice([OrderSide.BUY, OrderSide.SELL])
        qty = Decimal(str(random.choice([50, 100, 200])))
        exchange.submit_order(Order("SPY", side, OrderType.MARKET, qty))
        # Re-seed liquidity
        for i in range(1, 4):
            bp = rp(float(book.best_bid or 449.95) - i * 0.01)
            ap = rp(float(book.best_ask or 450.05) + i * 0.01)
            exchange.submit_order(
                Order("SPY", OrderSide.BUY, OrderType.LIMIT, Decimal("300"), bp)
            )
            exchange.submit_order(
                Order("SPY", OrderSide.SELL, OrderType.LIMIT, Decimal("300"), ap)
            )
    print(f"Trades executed:{stats.trade_count}")
    print(f"Total volume: {stats.total_volume}")
    print(f"VWAP: {stats.vwap:.4f}" if stats.vwap else "  VWAP: N/A")
    print(f"Avg trade size:{stats.average_trade_size:.1f}" if stats.average_trade_size else "")
    price_range = stats.price_range()
    if price_range:
        print(f"  Price range: {price_range[0]} - {price_range[1]}")
    separator("6. Kyle's Lambda - price impact coefficient")
    lam = stats.kyle_lambda()
    if lam is not None:
        print(f"  λ = {lam:.6f}")
        print(f"  Interpretation: a 100-share order moves price by ~{abs(lam) * 100:.4f}")
        print(f"  (Kyle 1985: ΔP_t = λ * signed_volume_t + ε_t)")
    else:
        print("  Not enough trades to estimate lambda (need ≥ 3).")
    separator("7. Realized volatility from tick prices")
    rv = stats.realized_volatility(annualize=False)
    rv_ann = stats.realized_volatility(annualize=True)
    if rv and rv_ann:
        print(f"Tick-level realized vol:{rv:.6f}")
        print(f"Annualized realized vol:{rv_ann * 100:.2f}%")
        print(f"(annualized = tick_vol * sqrt(252 * 23400))")
    else:
        print("Not enough price data.")
    separator("8. Delta-based OFI tracker")
    ofi2 = BookImbalanceTracker()
    # Simulate book updates
    book_states = [
        (Decimal("449.99"), Decimal("500"), Decimal("450.01"), Decimal("300")),
        (Decimal("449.99"), Decimal("700"), Decimal("450.01"), Decimal("200")),  # bid grows
        (Decimal("450.00"), Decimal("400"), Decimal("450.02"), Decimal("400")),  # bid improves
        (Decimal("449.98"), Decimal("600"), Decimal("450.01"), Decimal("250")),  # bid worsens
    ]
    print(f"  {'Bid Price':>10} {'Bid Qty':>8} {'Ask Price':>10} {'Ask Qty':>8} {'OFI Δ':>10}")
    for bp, bq, ap, aq in book_states:
        delta = ofi2.update(bp, bq, ap, aq)
        delta_str = f"{delta:+.0f}" if delta is not None else "  (init)"
        print(f"  {str(bp):>10} {str(bq):>8} {str(ap):>10} {str(aq):>8} {delta_str:>10}")
    print(f"  Cumulative OFI: {ofi2.cumulative_ofi():+.0f}")
    print(f"  → Positive = net buying pressure over this period")
    separator("9. Book pressure feature vector (for ML models)")
    pressure = BookMetrics.book_pressure(book, levels=3)
    print(f"Bid prices:{[str(p) for p in pressure['bid_prices']]}")
    print(f"Bid quantities: {[str(q) for q in pressure['bid_quantities']]}")
    print(f"Ask prices:{[str(p) for p in pressure['ask_prices']]}")
    print(f"Ask quantities: {[str(q) for q in pressure['ask_quantities']]}")
    print(f"Feed these as features to a price-direction classifier")
    separator("Analytics demo complete")

if __name__ == "__main__":
    main()