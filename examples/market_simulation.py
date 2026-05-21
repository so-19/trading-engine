"""
Simulates a full trading session across 55 securities.
Each security has a 'fundamental price' that follows a random walk.
Participants submit limit and market orders drawn from distributions calibrated around the current mid price. This produces realistic
price discovery, spread dynamics, and trade flow.
Run:
    python examples/market_simulation.py
"""
import random
import time
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, List
from orderbook import Exchange, Order, OrderSide, OrderType, Security
from orderbook.analytics import BookMetrics, TradeStatistics, BookImbalanceTracker
TICK = Decimal("0.01")
SEED = 42
def round_price(price: float) -> Decimal:
    d = Decimal(str(round(price, 2)))
    return (d / TICK).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * TICK
def rand_qty() -> Decimal:
    return Decimal(str(random.choice([10, 25, 50, 100, 200, 500])))

def generate_order(symbol: str,mid: float,market_order_prob: float = 0.15,) -> Order:
    side = random.choice([OrderSide.BUY, OrderSide.SELL])
    if random.random() < market_order_prob:
        return Order(symbol, side, OrderType.MARKET, rand_qty())
    # Limit orders: distributed around mid with a half-spread drawn from an
    # exponential distribution (reflects real order placement behaviour)
    half_spread = max(0.01, random.expovariate(1 / 0.05))
    noise = random.gauss(0, 0.02)
    if side == OrderSide.BUY:
        raw_price = mid - half_spread + noise
    else:
        raw_price = mid + half_spread + noise

    price = round_price(max(0.01, raw_price))
    return Order(symbol, side, OrderType.LIMIT, rand_qty(), price)

def seed_book(exchange: Exchange, symbol: str, mid: float, depth: int = 8) -> None:
    """Place initial resting orders to bootstrap a two-sided book."""
    for i in range(1, depth + 1):
        spread = round_price(i * 0.01)
        bid_p = round_price(mid - float(spread))
        ask_p = round_price(mid + float(spread))
        qty = Decimal(str(random.randint(100, 1000)))
        exchange.submit_order(
            Order(symbol, OrderSide.BUY, OrderType.LIMIT, qty, bid_p)
        )
        exchange.submit_order(
            Order(symbol, OrderSide.SELL, OrderType.LIMIT, qty, ask_p)
        )


def run_simulation(n_symbols: int = 10,n_orders_per_symbol: int = 2000,print_interval: int = 500,) -> None:
    random.seed(SEED)
    exchange = Exchange(load_defaults=True)
    exchange.open_market()
    symbols = exchange.get_all_symbols()[:n_symbols]
    # Fundamental prices: random walk anchors
    fund_prices: Dict[str, float] = {
        sym: random.uniform(50.0, 500.0) for sym in symbols
    }
    # Per-symbol analytics
    stats: Dict[str, TradeStatistics] = {sym: TradeStatistics() for sym in symbols}
    ofi_trackers: Dict[str, BookImbalanceTracker] = {
        sym: BookImbalanceTracker() for sym in symbols
    }
    # Wire trade events into statistics accumulators
    from orderbook import EventType
    def on_trade(event):
        sym = event.data.symbol
        if sym in stats:
            stats[sym].add_trade(event.data)
    exchange.subscribe(EventType.TRADE_EXECUTED, on_trade)
    # Seed all books
    print(f"Seeding {n_symbols} order books...")
    for sym in symbols:
        seed_book(exchange, sym, fund_prices[sym])
    print(f"Starting simulation: {n_orders_per_symbol} orders per symbol\n")
    t0 = time.perf_counter()
    total_orders = 0
    total_trades = 0
    for i in range(n_orders_per_symbol):
        for sym in symbols:
            # Random walk: drift the fundamental price slightly each step
            fund_prices[sym] *= 1 + random.gauss(0, 0.0002)
            fund_prices[sym] = max(0.01, fund_prices[sym])
            # Use mid from book if available, else fall back to fundamental
            book = exchange.get_book(sym)
            mid_val = book.mid_price
            if mid_val is None:
                mid = fund_prices[sym]
                seed_book(exchange, sym, mid, depth=3)
            else:
                mid = float(mid_val)
            order = generate_order(sym, mid)
            trades = exchange.submit_order(order)
            total_orders += 1
            total_trades += len(trades)
            # Update OFI tracker
            md = exchange.get_market_data(sym, levels=1)
            if md:
                ofi_trackers[sym].update(
                    md.best_bid, md.bid_size, md.best_ask, md.ask_size
                )
        if (i + 1) % print_interval == 0:
            elapsed = time.perf_counter() - t0
            rate = total_orders / elapsed
            print(f"  Step {i+1:>5}/{n_orders_per_symbol}  "
                  f"orders={total_orders:>8,}  "
                  f"trades={total_trades:>7,}  "
                  f"rate={rate:>10,.0f} ord/s")
    elapsed = time.perf_counter() - t0
    print(f"\n{'═' * 70}")
    print(f"  SIMULATION COMPLETE")
    print(f"{'═' * 70}")
    print(f"Symbols traded:{n_symbols}")
    print(f"Total orders:{total_orders:,}")
    print(f"Total trades:{total_trades:,}")
    print(f"Elapsed time:{elapsed:.2f}s")
    print(f"Throughput:{total_orders / elapsed:,.0f} orders/sec")
    print(f"Fill rate: {total_trades / total_orders * 100:.1f}%")
    print(f"\n  Per-symbol summary (top 10 by volume):")
    print(f"  {'Symbol':<8} {'Trades':>7} {'Volume':>10} {'VWAP':>10} {'Last':>10} {'Spread':>8} {'Kyle λ':>10}")
    print(f"  {'─'*8} {'─'*7} {'─'*10} {'─'*10} {'─'*10} {'─'*8} {'─'*10}")
    sym_data = []
    for sym in symbols:
        book = exchange.get_book(sym)
        s = stats[sym]
        lam = s.kyle_lambda()
        vol = exchange.total_volume(sym)
        vwap = exchange.vwap(sym)
        sym_data.append((sym, s.trade_count, vol, vwap, book.last_trade_price, book.spread, lam))

    sym_data.sort(key=lambda x: x[2] or Decimal("0"), reverse=True)
    for sym, tc, vol, vwap, last, spread, lam in sym_data[:10]:
        vwap_str = f"{vwap:.2f}" if vwap else "N/A"
        last_str = f"{last:.2f}" if last else "N/A"
        spread_str = f"{spread:.2f}" if spread else "N/A"
        lam_str = f"{lam:.5f}" if lam is not None else "N/A"
        print(f"  {sym:<8} {tc:>7,} {vol:>10,} {vwap_str:>10} {last_str:>10} {spread_str:>8} {lam_str:>10}")
    print(f"\n  Kyle's Lambda (price impact): higher = less liquid, wider impact per unit volume")
    print(f"  Typical values: 0.0001-0.001 for liquid equities in this simulation scale")

if __name__ == "__main__":
    run_simulation(n_symbols=10, n_orders_per_symbol=2000, print_interval=500)
