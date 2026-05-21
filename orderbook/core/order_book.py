from __future__ import annotations
from decimal import Decimal
from typing import Dict, List, Optional, Tuple
from sortedcontainers import SortedDict
from .order import Order, OrderSide, OrderType, OrderStatus, TimeInForce
from .price_level import PriceLevel
from .trade import Trade
from ..events.event import Event, EventType
from ..events.event_bus import EventBus
class L3OrderBook:
    """
    Level-3 order book with price-time priority (FIFO) matching.
    Data structure choices:
    Bids / Asks :SortedDict- O(log n) insert/delete of price levels
    Within level:deque- O(1) FIFO enqueue/dequeue
    Order lookup:dict- O(1) lookup by order_id
    Stop orders :SortedDict- O(log n) trigger scan after each trade
    Matching rule: price-time priority
    Trade price is always the *maker* (passive) price, the order already
    resting in the book sets the price.
    """
    def __init__(self, symbol: str, event_bus: Optional[EventBus] = None) -> None:
        self.symbol = symbol
        self._bus = event_bus or EventBus()
        # Bids sorted descending (highest price = best bid at index 0)
        self._bids: SortedDict = SortedDict(lambda p: -p)
        # Asks sorted ascending (lowest price = best ask at index 0)
        self._asks: SortedDict = SortedDict()
        self._order_map: Dict[str, Order] = {}
        # Stop orders indexed by stop_price.
        # Buy stops: trigger when last_trade_price RISES to/above stop_price → ascending
        self._stop_buys: SortedDict = SortedDict()
        # Sell stops: trigger when last_trade_price FALLS to/below stop_price → descending
        self._stop_sells: SortedDict = SortedDict(lambda p: -p)
        self._last_trade_price: Optional[Decimal] = None
        self._sequence: int = 0
        self._trade_history: List[Trade] = []
    def submit_order(self, order: Order) -> List[Trade]:
        """
        Submit an order for matching. Returns all trades generated.
        Execution semantics by order type:
          MARKET- match immediately at any price; remainder cancelled
          LIMIT GTC - match what crosses; rest remainder in book
          LIMIT IOC - match what crosses; cancel remainder immediately
          LIMIT FOK - fill entire quantity or reject the whole order
          STOP_MARKET - park in stop book; activate as MARKET when triggered
          STOP_LIMIT  - park in stop book; activate as LIMIT  when triggered
        """
        reason = self._validate(order)
        if reason:
            order.reject()
            self._publish(EventType.ORDER_REJECTED, order)
            return []
        self._order_map[order.order_id] = order
        order.status = OrderStatus.OPEN
        if order.order_type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
            self._register_stop(order)
            self._publish(EventType.ORDER_ADDED, order)
            return []
        trades = self._execute(order)
        # Fire ORDER_ADDED only if order survived and is resting in the book
        if order.is_active:
            self._publish(EventType.ORDER_ADDED, order)
        # After each batch of fills, check if any stop orders were triggered
        if trades:
            self._trigger_stops(self._last_trade_price)
        self._sequence += 1
        return trades

    def cancel_order(self, order_id: str) -> Optional[Order]:
        """Cancel a resting or stop order. Returns the cancelled order or None."""
        order = self._order_map.get(order_id)
        if order is None or not order.cancel():
            return None
        if order.order_type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
            self._remove_from_stop_book(order)
        else:
            side_book = self._bids if order.side == OrderSide.BUY else self._asks
            if order.price is not None and order.price in side_book:
                level: PriceLevel = side_book[order.price]
                level.remove(order_id)
                if level.is_empty:
                    del side_book[order.price]

        del self._order_map[order_id]
        self._publish(EventType.ORDER_CANCELLED, order)
        return order

    def modify_order(
        self,
        order_id: str,
        new_quantity: Optional[Decimal] = None,
        new_price: Optional[Decimal] = None,
    ) -> Optional[Order]:
        """
        Modify quantity or price of a resting limit order.
        """
        order = self._order_map.get(order_id)
        if order is None or not order.is_active:
            return None
        if order.order_type not in (OrderType.LIMIT,):
            return None
        if new_quantity is not None and not isinstance(new_quantity, Decimal):
            new_quantity = Decimal(str(new_quantity))
        if new_price is not None and not isinstance(new_price, Decimal):
            new_price = Decimal(str(new_price))

        price_changed = new_price is not None and new_price != order.price
        qty_increased = (
            new_quantity is not None
            and new_quantity > order.remaining_quantity
        )

        if price_changed or qty_increased:
            # Remove from current position in the book
            side_book = self._bids if order.side == OrderSide.BUY else self._asks
            if order.price is not None and order.price in side_book:
                side_book[order.price].remove(order_id)
                if side_book[order.price].is_empty:
                    del side_book[order.price]
            if new_price is not None:
                order.price = new_price
            if new_quantity is not None:
                order.quantity = order.filled_quantity + new_quantity
            self._add_to_book(order)
        else:
            # Quantity decrease only — update in place, no re-queue
            if new_quantity is not None:
                order.quantity = order.filled_quantity + new_quantity

        self._publish(EventType.ORDER_MODIFIED, order)
        return order
    @property
    def best_bid(self) -> Optional[Decimal]:
        return self._bids.peekitem(0)[0] if self._bids else None

    @property
    def best_ask(self) -> Optional[Decimal]:
        return self._asks.peekitem(0)[0] if self._asks else None

    @property
    def spread(self) -> Optional[Decimal]:
        if self._bids and self._asks:
            return self._asks.peekitem(0)[0] - self._bids.peekitem(0)[0]
        return None

    @property
    def mid_price(self) -> Optional[Decimal]:
        if self._bids and self._asks:
            return (self._asks.peekitem(0)[0] + self._bids.peekitem(0)[0]) / Decimal("2")
        return None

    @property
    def last_trade_price(self) -> Optional[Decimal]:
        return self._last_trade_price

    @property
    def sequence(self) -> int:
        """Monotonically increasing counter incremented after each order processed."""
        return self._sequence

    @property
    def order_count(self) -> int:
        return len(self._order_map)

    def get_order(self, order_id: str) -> Optional[Order]:
        return self._order_map.get(order_id)

    def get_depth(self, levels: int = 10) -> Dict:
        """
        L2 aggregated depth snapshot : total quantity and order count per price level.
        """
        bids = [
            {
                "price": p,
                "quantity": lvl.total_quantity,
                "order_count": lvl.order_count,
            }
            for p, lvl in list(self._bids.items())[:levels]
        ]
        asks = [
            {
                "price": p,
                "quantity": lvl.total_quantity,
                "order_count": lvl.order_count,
            }
            for p, lvl in list(self._asks.items())[:levels]
        ]
        return {"symbol": self.symbol, "bids": bids, "asks": asks}

    def get_l3_snapshot(self) -> Dict:
        """Full L3 snapshot, every individual order visible at each price level."""
        bids = {
            str(p): [
                {
                    "order_id": o.order_id,
                    "quantity": str(o.remaining_quantity),
                    "timestamp": o.timestamp,
                }
                for o in lvl
            ]
            for p, lvl in self._bids.items()
        }
        asks = {
            str(p): [
                {
                    "order_id": o.order_id,
                    "quantity": str(o.remaining_quantity),
                    "timestamp": o.timestamp,
                }
                for o in lvl
            ]
            for p, lvl in self._asks.items()
        }
        return {"symbol": self.symbol, "bids": bids, "asks": asks}

    def get_trades(self) -> List[Trade]:
        return list(self._trade_history)

    def subscribe(self, event_type: EventType, handler) -> None:
        self._bus.subscribe(event_type, handler)

    def subscribe_all(self, handler) -> None:
        self._bus.subscribe_all(handler)

    def _execute(self, order: Order) -> List[Trade]:
        """Route order to appropriate execution path and handle TIF semantics."""
        if order.order_type == OrderType.MARKET:
            trades = self._match(order, price_limit=None)
            # Market orders: any unfilled remainder is cancelled (no resting)
            if order.remaining_quantity > Decimal("0"):
                order.cancel()
                if order.order_id in self._order_map:
                    del self._order_map[order.order_id]
            return trades
        # LIMIT order
        trades = self._match(order, price_limit=order.price)
        if order.remaining_quantity > Decimal("0"):
            tif = order.time_in_force
            if tif in (TimeInForce.IOC, TimeInForce.FOK):
                # IOC: cancel remainder; FOK was pre-validated so this handles cleanup
                order.cancel()
                if order.order_id in self._order_map:
                    del self._order_map[order.order_id]
            else:
                # GTC / DAY: rest in book
                self._add_to_book(order)

        return trades

    def _match(self, taker: Order, price_limit: Optional[Decimal]) -> List[Trade]:
        """
        Core price-time priority matching loop.
        Iterates through the passive side in price priority order, then within
        each price level processes orders in FIFO order. Stops when:
          - taker is fully filled, OR
          - no passive orders remain at an acceptable price
        """
        trades: List[Trade] = []
        passive_book = self._asks if taker.side == OrderSide.BUY else self._bids
        while taker.remaining_quantity > Decimal("0") and passive_book:
            best_price, level = passive_book.peekitem(0)
            # Price check: for buy orders stop when best ask exceeds limit;
            # for sell orders stop when best bid falls below limit.
            if price_limit is not None:
                if taker.side == OrderSide.BUY and best_price > price_limit:
                    break
                if taker.side == OrderSide.SELL and best_price < price_limit:
                    break
            # FIFO: match against orders at this price level in arrival order
            while not level.is_empty and taker.remaining_quantity > Decimal("0"):
                maker = level.front()
                fill_qty = min(taker.remaining_quantity, maker.remaining_quantity)
                trade = self._fill(taker, maker, best_price, fill_qty)
                trades.append(trade)
                if maker.remaining_quantity == Decimal("0"):
                    level.pop_front()
                    self._order_map.pop(maker.order_id, None)

            if level.is_empty:
                del passive_book[best_price]

        return trades

    def _fill(
        self,
        taker: Order,
        maker: Order,
        price: Decimal,
        quantity: Decimal,
    ) -> Trade:
        """Execute a single fill between taker and maker, emit events."""
        taker.fill(quantity, price)
        maker.fill(quantity, price)
        trade = Trade(
            symbol=self.symbol,
            maker_order_id=maker.order_id,
            taker_order_id=taker.order_id,
            maker_side=maker.side.value,
            price=price,
            quantity=quantity,
        )
        self._last_trade_price = price
        self._trade_history.append(trade)
        self._publish(EventType.TRADE_EXECUTED, trade)
        # Per-order fill events
        fill_event = (
            EventType.ORDER_FILLED
            if taker.status == OrderStatus.FILLED
            else EventType.ORDER_PARTIALLY_FILLED
        )
        self._publish(fill_event, taker)

        maker_fill_event = (
            EventType.ORDER_FILLED
            if maker.status == OrderStatus.FILLED
            else EventType.ORDER_PARTIALLY_FILLED
        )
        self._publish(maker_fill_event, maker)

        return trade

    def _add_to_book(self, order: Order) -> None:
        side_book = self._bids if order.side == OrderSide.BUY else self._asks
        if order.price not in side_book:
            side_book[order.price] = PriceLevel(order.price)
        side_book[order.price].add(order)
    def _register_stop(self, order: Order) -> None:
        stop_book = (
            self._stop_buys if order.side == OrderSide.BUY else self._stop_sells
        )
        if order.stop_price not in stop_book:
            stop_book[order.stop_price] = []
        stop_book[order.stop_price].append(order)

    def _remove_from_stop_book(self, order: Order) -> None:
        stop_book = (
            self._stop_buys if order.side == OrderSide.BUY else self._stop_sells
        )
        if order.stop_price in stop_book:
            try:
                stop_book[order.stop_price].remove(order)
            except ValueError:
                pass
            if not stop_book[order.stop_price]:
                del stop_book[order.stop_price]

    def _trigger_stops(self, trigger_price: Decimal) -> None:
        """
        After a trade, check whether any stop orders should activate.
        Buy stops  trigger when price RISES  to/above the stop price.
        Sell stops trigger when price FALLS to/below the stop price.
        Uses an iterative approach to handle cascading triggers cleanly: if a triggered stop itself generates trades, those are checked
        again in the next iteration.
        """
        triggered: List[Order] = []
        # Buy stops: sorted ascending → peel off lowest stop_prices first
        while self._stop_buys:
            sp, orders = self._stop_buys.peekitem(0)
            if sp <= trigger_price:   # trigger when market_price >= stop_price
                triggered.extend(orders)
                del self._stop_buys[sp]
            else:
                break
        # Sell stops: sorted descending → peel off highest stop_prices first
        while self._stop_sells:
            sp, orders = self._stop_sells.peekitem(0)
            if sp >= trigger_price:   # trigger when market_price <= stop_price
                triggered.extend(orders)
                del self._stop_sells[sp]
            else:
                break

        for stop_order in triggered:
            self._order_map.pop(stop_order.order_id, None)
            self._publish(EventType.STOP_TRIGGERED, stop_order)
            activated = self._convert_stop(stop_order)
            new_trades = self.submit_order(activated)
            # If the activated order traded, check stops again (cascade)
            if new_trades and self._last_trade_price is not None:
                self._trigger_stops(self._last_trade_price)

    def _convert_stop(self, stop_order: Order) -> Order:
        """Convert a triggered stop order into its active (market/limit) counterpart."""
        new_type = (
            OrderType.MARKET
            if stop_order.order_type == OrderType.STOP_MARKET
            else OrderType.LIMIT
        )
        return Order(
            symbol=stop_order.symbol,
            side=stop_order.side,
            order_type=new_type,
            quantity=stop_order.remaining_quantity,
            price=stop_order.price,
            time_in_force=stop_order.time_in_force,
        )
    def _validate(self, order: Order) -> Optional[str]:
        if order.quantity <= Decimal("0"):
            return "quantity must be positive"
        if order.order_type == OrderType.LIMIT and order.price is None:
            return "LIMIT order requires a price"
        if order.order_type in (OrderType.STOP_MARKET, OrderType.STOP_LIMIT):
            if order.stop_price is None:
                return "stop order requires stop_price"
            if order.order_type == OrderType.STOP_LIMIT and order.price is None:
                return "STOP_LIMIT order requires a limit price"
        if order.order_type == OrderType.LIMIT and order.price is not None:
            if order.price <= Decimal("0"):
                return "price must be positive"
        if order.time_in_force == TimeInForce.FOK:
            if not self._can_fill_fok(order):
                return "FOK order cannot be fully filled at current book state"
        return None

    def _can_fill_fok(self, order: Order) -> bool:
        """Check if the passive book can absorb the entire FOK quantity."""
        book = self._asks if order.side == OrderSide.BUY else self._bids
        remaining = order.quantity
        for price, level in book.items():
            if order.price is not None:
                if order.side == OrderSide.BUY and price > order.price:
                    break
                if order.side == OrderSide.SELL and price < order.price:
                    break
            remaining -= level.total_quantity
            if remaining <= Decimal("0"):
                return True
        return remaining <= Decimal("0")

    def _publish(self, event_type: EventType, data: object) -> None:
        self._bus.publish(
            Event(event_type=event_type, symbol=self.symbol, data=data)
        )

    def __repr__(self) -> str:
        return (
            f"L3OrderBook(symbol={self.symbol}, "
            f"bid={self.best_bid}, ask={self.best_ask}, "
            f"orders={self.order_count})"
        )
