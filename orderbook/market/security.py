from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Optional

@dataclass
class Security:
    """
    Metadata for a tradable instrument.
    tick_size: minimum price increment (e.g. $0.01 for most equities)
    lot_size: minimum order quantity (1 for most equities)
    """
    symbol: str
    name: str
    tick_size: Decimal = Decimal("0.01")
    lot_size: Decimal = Decimal("1")
    min_price: Optional[Decimal] = None
    max_price: Optional[Decimal] = None
    currency: str = "USD"
    asset_class: str = "EQUITY"

    def __post_init__(self) -> None:
        if not isinstance(self.tick_size, Decimal):
            self.tick_size = Decimal(str(self.tick_size))
        if not isinstance(self.lot_size, Decimal):
            self.lot_size = Decimal(str(self.lot_size))

    def round_price(self, price: Decimal) -> Decimal:
        """Snap a price to the nearest valid tick."""
        from decimal import ROUND_HALF_UP
        ticks = (price / self.tick_size).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        return ticks * self.tick_size

    def __repr__(self) -> str:
        return f"Security({self.symbol} '{self.name}' tick={self.tick_size})"


# Default universe: 55 securities across equities, ETFs, and financials

DEFAULT_SECURITIES = [
    Security("AAPL","Apple Inc.",tick_size=Decimal("0.01")),
    Security("MSFT","Microsoft Corp.",tick_size=Decimal("0.01")),
    Security("GOOGL","Alphabet Inc.",tick_size=Decimal("0.01")),
    Security("AMZN","Amazon.com Inc.",tick_size=Decimal("0.01")),
    Security("NVDA","NVIDIA Corp.",tick_size=Decimal("0.01")),
    Security("META","Meta Platforms Inc.",tick_size=Decimal("0.01")),
    Security("TSLA","Tesla Inc.",tick_size=Decimal("0.01")),
    Security("AVGO","Broadcom Inc.",tick_size=Decimal("0.01")),
    Security("ORCL","Oracle Corp.",tick_size=Decimal("0.01")),
    Security("NFLX","Netflix Inc.",tick_size=Decimal("0.01")),
    Security("AMD", "Advanced Micro Devices",tick_size=Decimal("0.01")),
    Security("INTC","Intel Corp.",tick_size=Decimal("0.01")),
    Security("QCOM","Qualcomm Inc.",tick_size=Decimal("0.01")),
    Security("TXN", "Texas Instruments Inc.",tick_size=Decimal("0.01")),
    Security("AMAT","Applied Materials Inc.",tick_size=Decimal("0.01")),
    Security("CRM", "Salesforce Inc.",tick_size=Decimal("0.01")),
    Security("ADBE","Adobe Inc.",tick_size=Decimal("0.01")),
    Security("NOW", "ServiceNow Inc.",tick_size=Decimal("0.01")),
    Security("PANW","Palo Alto Networks",tick_size=Decimal("0.01")),
    Security("INTU","Intuit Inc.",tick_size=Decimal("0.01")),
    Security("JPM", "JPMorgan Chase & Co.",  tick_size=Decimal("0.01")),
    Security("BAC", "Bank of America Corp.", tick_size=Decimal("0.01")),
    Security("GS",  "Goldman Sachs Group",tick_size=Decimal("0.01")),
    Security("MS",  "Morgan Stanley",tick_size=Decimal("0.01")),
    Security("WFC", "Wells Fargo & Co.",tick_size=Decimal("0.01")),
    Security("C","Citigroup Inc.",tick_size=Decimal("0.01")),
    Security("BLK", "BlackRock Inc.",tick_size=Decimal("0.01")),
    Security("SCHW","Charles Schwab Corp.",  tick_size=Decimal("0.01")),
    Security("V","Visa Inc.",tick_size=Decimal("0.01")),
    Security("MA",  "Mastercard Inc.",tick_size=Decimal("0.01")),
    Security("PYPL","PayPal Holdings Inc.",  tick_size=Decimal("0.01")),
    Security("SQ",  "Block Inc.",tick_size=Decimal("0.01")),
    Security("COIN","Coinbase Global Inc.",  tick_size=Decimal("0.01")),
    Security("CME", "CME Group Inc.",tick_size=Decimal("0.01")),
    Security("ICE", "Intercontinental Exchange",tick_size=Decimal("0.01")),
    Security("CBOE","Cboe Global Markets",tick_size=Decimal("0.01")),
    Security("NDAQ","Nasdaq Inc.",tick_size=Decimal("0.01")),
    Security("SPY", "SPDR S&P 500 ETF",tick_size=Decimal("0.01")),
    Security("QQQ", "Invesco QQQ Trust",tick_size=Decimal("0.01")),
    Security("IWM", "iShares Russell 2000 ETF",tick_size=Decimal("0.01")),
    Security("DIA", "SPDR Dow Jones ETF",tick_size=Decimal("0.01")),
    Security("VTI", "Vanguard Total Market ETF", tick_size=Decimal("0.01")),
    Security("GLD", "SPDR Gold Shares",tick_size=Decimal("0.01")),
    Security("SLV", "iShares Silver Trust",tick_size=Decimal("0.01")),
    Security("USO", "United States Oil Fund",tick_size=Decimal("0.01")),
    Security("TLT", "iShares 20+ Year Tsy ETF",tick_size=Decimal("0.01")),
    Security("HYG", "iShares HY Corp Bond ETF",tick_size=Decimal("0.01")),
    Security("XOM", "Exxon Mobil Corp.",tick_size=Decimal("0.01")),
    Security("CVX", "Chevron Corp.",tick_size=Decimal("0.01")),
    Security("COP", "ConocoPhillips",tick_size=Decimal("0.01")),
    Security("SLB", "SLB (Schlumberger)",  tick_size=Decimal("0.01")),
    Security("OXY", "Occidental Petroleum",tick_size=Decimal("0.01")),
    Security("JNJ", "Johnson & Johnson",tick_size=Decimal("0.01")),
    Security("UNH", "UnitedHealth Group",  tick_size=Decimal("0.01")),
    Security("PFE", "Pfizer Inc.",tick_size=Decimal("0.01")),
    Security("ABBV","AbbVie Inc.",tick_size=Decimal("0.01")),
]
