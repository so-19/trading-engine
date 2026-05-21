from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Optional
def round_to_tick(price: Decimal, tick_size: Decimal) -> Decimal:
    """Snap a price to the nearest valid tick increment."""
    ticks = (price / tick_size).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
    return ticks * tick_size

def to_bps(fraction: Decimal) -> Decimal:
    """Convert a fractional price difference to basis points."""
    return fraction * Decimal("10000")

def from_bps(bps: Decimal, mid: Decimal) -> Decimal:
    """Convert basis points offset to an absolute price offset from mid."""
    return mid * bps / Decimal("10000")

def spread_in_ticks(spread: Decimal, tick_size: Decimal) -> int:
    """Express a spread as an integer number of ticks."""
    return int((spread / tick_size).to_integral_value(rounding=ROUND_HALF_UP))

def price_levels_between(low: Decimal, high: Decimal, tick_size: Decimal) -> int:
    """Count the number of distinct price levels between low and high (inclusive)."""
    if high < low:
        return 0
    return int(((high - low) / tick_size).to_integral_value(rounding=ROUND_HALF_UP)) + 1
