"""
Demonstrates the core features of the L3 order book:
  - Limit and market order submission
  - Order matching and trade generation
  - Partial fills
  - Order cancellation and modification
  - Stop orders
  - Event subscriptions
"""
from decimal import Decimal
from orderbook import Exchange, Order, OrderSide, OrderType, EventType
from orderbook.core.order import TimeInForce
def separator(title=""):
    print(f"\n{'─' * 60}")
    if title:
        print(f"  {title}")
        print(f"{'─' * 60}")
def print_book(exchange, symbol, levels=5):
    depth = exchange.get_book(symbol).get_depth(levels)
    print(f"\n  Order Book: {symbol}")
    print(f"  {'ASKS':^40}")
    for lvl in reversed(depth["asks"][:levels]):
        print(f"{lvl['price']:>10}   {lvl['quantity']:>10}   ({lvl['order_count']} orders)")
    bb = exchange.get_book(symbol).best_bid
    ba = exchange.get_book(symbol).best_ask
    spread = exchange.get_book(symbol).spread
    mid = exchange.get_book(symbol).mid_price
    print(f"  {'  ─ ─ ─  BID/ASK: ' + str(bb) + ' / ' + str(ba) + '  SPREAD: ' + str(spread) + '  MID: ' + str(mid):^50}")
    for lvl in depth["bids"][:levels]:
        print(f"    {lvl['price']:>10}   {lvl['quantity']:>10}   ({lvl['order_count']} orders)")
    print(f"  {'BIDS':^40}")


def main():
    separator("1. Setting up exchange")
    exchange = Exchange(load_defaults=False)
    from orderbook import Security
    exchange.list_security(Security("AAPL", "Apple Inc."))
    exchange.open_market()
    print("  Exchange opened. Symbol: AAPL")
    def on_trade(event):
        t = event.data
        print(f"  [TRADE] {t.quantity} @ {t.price}  (maker={t.maker_side})")
    exchange.subscribe(EventType.TRADE_EXECUTED, on_trade)
    separator("2. Seeding the book with passive limit orders")
    levels = [
        # (side, qty, price)
        (OrderSide.SELL,500,"150.04"),
        (OrderSide.SELL,300,"150.03"),
        (OrderSide.SELL,200,"150.02"),
        (OrderSide.SELL,100,"150.01"),
        (OrderSide.BUY, 100,"149.99"),
        (OrderSide.BUY, 200,"149.98"),
        (OrderSide.BUY, 300,"149.97"),
        (OrderSide.BUY, 500,"149.96"),
    ]
    for side, qty, price in levels:
        o = Order("AAPL", side, OrderType.LIMIT, Decimal(str(qty)), Decimal(price))
        exchange.submit_order(o)
    print_book(exchange, "AAPL")
    separator("3. Aggressive limit buy (crosses the spread)")
    buy = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("150"), Decimal("150.02"))
    print(f"  Submitting: {buy}")
    trades = exchange.submit_order(buy)
    print(f"  Trades generated: {len(trades)}")
    for t in trades:
        print(f"    {t}")
    print(f"  Taker order status: {buy.status.value}  avg_fill={buy.avg_fill_price}")
    print_book(exchange, "AAPL")
    separator("4. Market sell — sweeps multiple bid levels")
    sell_market = Order("AAPL", OrderSide.SELL, OrderType.MARKET, Decimal("400"))
    print(f"  Submitting: {sell_market}")
    trades = exchange.submit_order(sell_market)
    print(f"  Trades generated: {len(trades)}")
    print(f"  Taker avg fill price: {sell_market.avg_fill_price}")
    print_book(exchange, "AAPL")
    separator("5. IOC order - fills what it can, cancels remainder")
    ioc = Order(
        "AAPL", OrderSide.BUY, OrderType.LIMIT,
        Decimal("1000"), Decimal("150.04"),
        time_in_force=TimeInForce.IOC,
    )
    print(f"  Submitting IOC: qty=1000 @ 150.04")
    trades = exchange.submit_order(ioc)
    print(f"  Filled: {ioc.filled_quantity}   Remaining cancelled: {ioc.status.value}")
    print_book(exchange, "AAPL")
    separator("6. Order cancellation")
    # Re-seed
    resting = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("300"), Decimal("149.90"))
    exchange.submit_order(resting)
    print(f"  Placed resting bid: {resting}")
    cancelled = exchange.cancel_order("AAPL", resting.order_id)
    print(f"  Cancelled: {cancelled}")
    book = exchange.get_book("AAPL")
    print(f"  Best bid after cancel: {book.best_bid}")
    separator("7. Order modification")
    o1 = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), Decimal("149.80"))
    o2 = Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), Decimal("149.80"))
    exchange.submit_order(o1)
    exchange.submit_order(o2)
    print(f"  Placed o1={o1.order_id[:8]} then o2={o2.order_id[:8]} both at 149.80")
    # Decrease quantity of o1 --> keeps queue position
    exchange.modify_order("AAPL", o1.order_id, new_quantity=Decimal("50"))
    level = exchange.get_book("AAPL")._bids[Decimal("149.80")]
    front = level.front()
    print(f"  After decreasing o1 qty to 50: front of queue is {front.order_id[:8]} (expect o1)")
    # Increase quantity of o1 --> loses queue position (re-queued at end)
    exchange.modify_order("AAPL", o1.order_id, new_quantity=Decimal("200"))
    front = level.front()
    print(f"  After increasing o1 qty to 200: front of queue is {front.order_id[:8]} (expect o2)")
    separator("8. Stop orders")
    # Re-seed book
    for i in range(5):
        p = Decimal(str(150 + i * Decimal("0.01")))
        exchange.submit_order(Order("AAPL", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), p))
    # Place a stop-market buy: activate when price reaches $150.03
    stop_buy = Order(
        "AAPL", OrderSide.BUY, OrderType.STOP_MARKET,
        Decimal("100"), stop_price=Decimal("150.03"),
    )
    exchange.submit_order(stop_buy)
    print(f"  Stop-market buy placed: triggers at >= 150.03")
    # Trigger it with a trade at 150.03
    exchange.submit_order(Order("AAPL", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), Decimal("150.03")))
    exchange.submit_order(Order("AAPL", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), Decimal("150.03")))
    print(f"  Trade executed at 150.03 — stop should be triggered")
    print(f"  Stop order is in stop book: {Decimal('150.03') in exchange.get_book('AAPL')._stop_buys}")
    separator("9. Final statistics")
    trades = exchange.get_trades("AAPL")
    vwap = exchange.vwap("AAPL")
    vol = exchange.total_volume("AAPL")
    notional = exchange.total_notional("AAPL")
    print(f"  Total trades:{len(trades)}")
    print(f"  Total volume:{vol}")
    print(f"  Total notional:{notional:.2f}")
    print(f"  VWAP: {vwap:.4f}" if vwap else "  VWAP: N/A")
    separator("Done")

if __name__ == "__main__":
    main()