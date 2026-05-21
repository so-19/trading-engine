"""
Matching Engine Benchmark
Measures throughput and per-order latency for three workloads:
  1. Passive limit order insertion (no matching)
  2. Aggressive limit orders (each crosses and generates a trade)
  3. Market orders (sweeping existing liquidity)
  4. Mixed realistic workload (80% limit, 20% market, occasional cancel)
Run:
    python benchmarks/benchmark_matching.py
"""

import time
import random
import gc
from decimal import Decimal
from statistics import mean, median, stdev
from orderbook import Exchange, Order, OrderSide, OrderType, Security
SEED = 42
random.seed(SEED)
def make_exchange():
    ex = Exchange(load_defaults=False)
    ex.list_security(Security("BENCH", "Benchmark Security"))
    ex.open_market()
    return ex
def timer_ns(fn, *args) -> int:
    start = time.perf_counter_ns()
    fn(*args)
    return time.perf_counter_ns() - start

def run_benchmark(name: str, fn, n: int, warmup: int = 1000):
    latencies_ns = []
    for _ in range(warmup):
        fn()
    gc.disable()
    for _ in range(n):
        ns = timer_ns(fn)
        latencies_ns.append(ns)
    gc.enable()
    latencies_us = [x / 1000 for x in latencies_ns]
    total_s = sum(latencies_ns) / 1e9
    throughput = n / total_s
    p50 = sorted(latencies_us)[int(n * 0.50)]
    p95 = sorted(latencies_us)[int(n * 0.95)]
    p99 = sorted(latencies_us)[int(n * 0.99)]
    print(f"\n  {name}")
    print(f"n={n:,} orders")
    print(f"Throughput : {throughput:>12,.0f} orders/sec")
    print(f"Latency    : mean={mean(latencies_us):.2f}μs  "
          f"p50={p50:.2f}μs  p95={p95:.2f}μs  p99={p99:.2f}μs")
    return throughput

def bench_passive_inserts():
    """Submit non-crossing limit orders that rest in the book."""
    n = 50_000
    print(f"\n{'═' * 60}")
    print(f"  BENCHMARK 1: Passive Limit Order Insertion")
    print(f"{'═' * 60}")
    ex = make_exchange()
    prices_buy = [Decimal(str(round(100 - i * 0.01, 2))) for i in range(n)]
    prices_sell = [Decimal(str(round(110 + i * 0.01, 2))) for i in range(n)]
    idx = [0]
    def submit_buy():
        i = idx[0] % n
        idx[0] += 1
        o = Order("BENCH", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), prices_buy[i])
        ex.submit_order(o)
    def submit_sell():
        i = idx[0] % n
        idx[0] += 1
        o = Order("BENCH", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), prices_sell[i])
        ex.submit_order(o)
    run_benchmark("BUY passive inserts", submit_buy, n=20_000)
    run_benchmark("SELL passive inserts", submit_sell, n=20_000)


def bench_aggressive_limit():
    """Submit crossing limit orders (each generates a trade)."""
    n = 20_000
    print(f"\n{'═' * 60}")
    print(f"  BENCHMARK 2: Aggressive Limit Orders (each crosses)")
    print(f"{'═' * 60}")
    def run():
        ex = make_exchange()
        # Seed with 10k passive sells
        for i in range(10_000):
            p = Decimal(str(round(100 + i * 0.01, 2)))
            ex.submit_order(Order("BENCH", OrderSide.SELL, OrderType.LIMIT, Decimal("1"), p))
        idx = [0]
        def submit_aggressive_buy():
            i = idx[0] % 10_000
            idx[0] += 1
            p = Decimal(str(round(100 + i * 0.01, 2)))
            o = Order("BENCH", OrderSide.BUY, OrderType.LIMIT, Decimal("1"), p)
            ex.submit_order(o)
        run_benchmark("Crossing limit buy (1 trade/order)", submit_aggressive_buy, n=n)
    run()


def bench_market_orders():
    """Market orders sweeping pre-seeded liquidity."""
    n = 10_000
    print(f"\n{'═' * 60}")
    print(f"  BENCHMARK 3: Market Orders")
    print(f"{'═' * 60}")
    ex = make_exchange()
    def reseed():
        for i in range(1, 6):
            p = Decimal(str(round(100 + i * 0.01, 2)))
            ex.submit_order(Order("BENCH", OrderSide.SELL, OrderType.LIMIT, Decimal("1000"), p))
    reseed()
    call_count = [0]
    def submit_market():
        call_count[0] += 1
        if call_count[0] % 100 == 0:
            reseed()
        o = Order("BENCH", OrderSide.BUY, OrderType.MARKET, Decimal("10"))
        ex.submit_order(o)
    run_benchmark("Market buy (small qty)", submit_market, n=n)


def bench_mixed_workload():
    """Realistic mixed workload: 75% limit, 20% market, 5% cancel."""
    n = 30_000
    print(f"\n{'═' * 60}")
    print(f"  BENCHMARK 4: Mixed Realistic Workload (75% limit, 20% market, 5% cancel)")
    print(f"{'═' * 60}")
    ex = make_exchange()
    active_orders = []
    # Seed initial book
    mid = 100.0
    for i in range(1, 11):
        bp = Decimal(str(round(mid - i * 0.01, 2)))
        ap = Decimal(str(round(mid + i * 0.01, 2)))
        b = Order("BENCH", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), bp)
        a = Order("BENCH", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), ap)
        ex.submit_order(b)
        ex.submit_order(a)
        active_orders.extend([b, a])
    call_count = [0]
    def mixed_step():
        call_count[0] += 1
        book = ex.get_book("BENCH")
        book_mid = book.mid_price or Decimal("100")
        r = random.random()
        if r < 0.75:
            # Limit order
            side = random.choice([OrderSide.BUY, OrderSide.SELL])
            offset = Decimal(str(round(random.uniform(-0.05, 0.05), 2)))
            price = max(Decimal("0.01"), book_mid + offset)
            o = Order("BENCH", side, OrderType.LIMIT, Decimal("50"), price)
            ex.submit_order(o)
            if o.is_active:
                active_orders.append(o)
        elif r < 0.95:
            # Market order
            side = random.choice([OrderSide.BUY, OrderSide.SELL])
            ex.submit_order(Order("BENCH", side, OrderType.MARKET, Decimal("20")))
            # Reseed if needed
            if not book._bids or not book._asks:
                for i in range(1, 4):
                    bpp = book_mid - Decimal(str(i * 0.01))
                    app = book_mid + Decimal(str(i * 0.01))
                    ex.submit_order(Order("BENCH", OrderSide.BUY, OrderType.LIMIT, Decimal("100"), bpp))
                    ex.submit_order(Order("BENCH", OrderSide.SELL, OrderType.LIMIT, Decimal("100"), app))
        else:
            # Cancel a random active order
            active = [o for o in active_orders if o.is_active]
            if active:
                victim = random.choice(active)
                ex.cancel_order("BENCH", victim.order_id)

    run_benchmark("Mixed workload", mixed_step, n=n)


def main():
    print(f"\n{'═' * 60}")
    print(f"  L3 ORDER BOOK — MATCHING ENGINE BENCHMARK")
    print(f"  Python {__import__('sys').version.split()[0]}")
    print(f"{'═' * 60}")
    bench_passive_inserts()
    bench_aggressive_limit()
    bench_market_orders()
    bench_mixed_workload()
    print(f"\n{'═' * 60}")
    print(f"  Benchmark complete.")
    print(f"{'═' * 60}\n")


if __name__ == "__main__":
    main()