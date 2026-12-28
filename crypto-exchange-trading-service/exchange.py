"""A small synthetic crypto exchange trading service.

One synthetic pair (BTC-USDT), limit and market orders on both sides,
price-time priority matching, pre-trade balance checks with reservations,
cancellation, and an in-memory trade ledger. Standard library only;
no external venue, broker, market data, or paid service is contacted.

Money and quantities use Decimal end to end so balances never accumulate
binary floating-point error.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum

SYMBOL = "BTC-USDT"
BASE, QUOTE = SYMBOL.split("-")  # BTC, USDT
ZERO = Decimal("0")


class Side(Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(Enum):
    LIMIT = "LIMIT"
    MARKET = "MARKET"


class OrderStatus(Enum):
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


@dataclass
class Account:
    name: str
    available: dict[str, Decimal] = field(default_factory=dict)
    reserved: dict[str, Decimal] = field(default_factory=dict)

    def balance(self, asset: str) -> Decimal:
        return self.available.get(asset, ZERO)

    def reserved_balance(self, asset: str) -> Decimal:
        return self.reserved.get(asset, ZERO)


@dataclass
class Order:
    order_id: int
    account: str
    side: Side
    order_type: OrderType
    quantity: Decimal
    price: Decimal | None  # None for market orders
    sequence: int  # arrival order, the time-priority key
    remaining: Decimal = ZERO
    status: OrderStatus = OrderStatus.OPEN
    reject_reason: str | None = None
    # Funds still held for this order: quote currency for a limit buy,
    # base currency for any sell. Market buys hold no reservation; their
    # full cost against the current book is checked before matching.
    reserved_remaining: Decimal = ZERO

    def __post_init__(self) -> None:
        if self.remaining == ZERO:
            self.remaining = self.quantity

    @property
    def filled(self) -> Decimal:
        return self.quantity - self.remaining


@dataclass(frozen=True)
class Trade:
    trade_id: int
    price: Decimal
    quantity: Decimal
    buyer: str
    seller: str
    buy_order_id: int
    sell_order_id: int
    sequence: int


@dataclass(frozen=True)
class CancelResult:
    cancelled: bool
    reason: str


class Exchange:
    """Single-symbol matching engine with account balances."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.accounts: dict[str, Account] = {}
        self.orders: dict[int, Order] = {}
        self.trades: list[Trade] = []
        self._bids: list[Order] = []  # resting limit buys
        self._asks: list[Order] = []  # resting limit sells
        self._order_ids = itertools.count(1)
        self._trade_ids = itertools.count(1)
        self._sequence = itertools.count(1)

    # -- accounts ---------------------------------------------------------

    def create_account(
        self, name: str, balances: dict[str, Decimal | int | str] | None = None
    ) -> Account:
        with self._lock:
            if name in self.accounts:
                raise ValueError(f"account already exists: {name}")
            account = Account(name=name)
            for asset, amount in (balances or {}).items():
                amount = Decimal(str(amount))
                if amount < ZERO:
                    raise ValueError("opening balance cannot be negative")
                account.available[asset] = amount
            self.accounts[name] = account
            return account

    def balances(self, name: str) -> dict[str, dict[str, Decimal]]:
        account = self._account(name)
        assets = sorted(set(account.available) | set(account.reserved))
        return {
            asset: {
                "available": account.balance(asset),
                "reserved": account.reserved_balance(asset),
            }
            for asset in assets
        }

    # -- order entry ------------------------------------------------------

    def place_order(
        self,
        account: str,
        side: Side,
        order_type: OrderType,
        quantity: Decimal | int | str,
        price: Decimal | int | str | None = None,
    ) -> Order:
        """Place an order; matching runs immediately.

        An order that fails validation or the pre-trade balance check is
        returned with status REJECTED and a human-readable reject_reason;
        nothing is reserved for it.
        """
        with self._lock:
            order = Order(
                order_id=next(self._order_ids),
                account=account,
                side=side,
                order_type=order_type,
                quantity=Decimal(str(quantity)),
                price=Decimal(str(price)) if price is not None else None,
                sequence=next(self._sequence),
            )
            self.orders[order.order_id] = order

            reason = self._validate(order)
            if reason is None:
                reason = self._check_and_reserve(order)
            if reason is not None:
                order.status = OrderStatus.REJECTED
                order.reject_reason = reason
                order.remaining = order.quantity
                return order

            self._match(order)

            if order.remaining == ZERO:
                order.status = OrderStatus.FILLED
            elif order.order_type is OrderType.MARKET:
                # Market orders never rest: any unfilled remainder is
                # cancelled and its reservation released.
                self._release_reservation(order)
                order.status = OrderStatus.CANCELLED
            else:
                order.status = (
                    OrderStatus.PARTIALLY_FILLED
                    if order.filled > ZERO
                    else OrderStatus.OPEN
                )
                book = self._bids if order.side is Side.BUY else self._asks
                book.append(order)
            return order

    def cancel_order(self, order_id: int) -> CancelResult:
        """Cancel a resting order and release its reservation.

        Filled, already-cancelled, and rejected orders are reported as
        not cancelled, with the reason; a filled order is never reported
        as a successful cancellation.
        """
        with self._lock:
            order = self.orders.get(order_id)
            if order is None:
                return CancelResult(False, f"unknown order id: {order_id}")
            if order.status is OrderStatus.FILLED:
                return CancelResult(False, "order is fully filled")
            if order.status is OrderStatus.CANCELLED:
                return CancelResult(False, "order is already cancelled")
            if order.status is OrderStatus.REJECTED:
                return CancelResult(False, "order was rejected")
            book = self._bids if order.side is Side.BUY else self._asks
            if order in book:
                book.remove(order)
            self._release_reservation(order)
            order.status = OrderStatus.CANCELLED
            return CancelResult(True, "cancelled; reservation released")

    # -- market data views --------------------------------------------------

    def order_book(self) -> dict[str, list[tuple[Decimal, Decimal]]]:
        """Aggregated (price, total quantity) levels, best first."""
        with self._lock:
            return {
                "bids": self._levels(self._bids, reverse=True),
                "asks": self._levels(self._asks, reverse=False),
            }

    @staticmethod
    def _levels(
        orders: list[Order], reverse: bool
    ) -> list[tuple[Decimal, Decimal]]:
        totals: dict[Decimal, Decimal] = {}
        for order in orders:
            assert order.price is not None
            totals[order.price] = totals.get(order.price, ZERO) + order.remaining
        return sorted(totals.items(), reverse=reverse)

    # -- internals ----------------------------------------------------------

    def _account(self, name: str) -> Account:
        try:
            return self.accounts[name]
        except KeyError:
            raise ValueError(f"unknown account: {name}") from None

    def _validate(self, order: Order) -> str | None:
        if order.account not in self.accounts:
            return f"unknown account: {order.account}"
        if order.quantity <= ZERO:
            return "quantity must be positive"
        if order.order_type is OrderType.LIMIT:
            if order.price is None or order.price <= ZERO:
                return "limit order price must be positive"
        elif order.price is not None:
            return "market order must not carry a price"
        return None

    def _check_and_reserve(self, order: Order) -> str | None:
        """Pre-trade balance check; reserve funds so resting orders are
        always fully backed. Returns a reject reason or None."""
        account = self.accounts[order.account]
        if order.side is Side.SELL:
            needed = order.quantity
            if account.balance(BASE) < needed:
                return (
                    f"insufficient {BASE}: need {needed}, "
                    f"available {account.balance(BASE)}"
                )
            self._move(account, BASE, needed, to_reserved=True)
            order.reserved_remaining = needed
            return None

        # Buys.
        if order.order_type is OrderType.LIMIT:
            assert order.price is not None
            needed = order.price * order.quantity
            if account.balance(QUOTE) < needed:
                return (
                    f"insufficient {QUOTE}: need {needed}, "
                    f"available {account.balance(QUOTE)}"
                )
            self._move(account, QUOTE, needed, to_reserved=True)
            order.reserved_remaining = needed
            return None

        # Market buy: price the fill against the current asks first. If
        # the book cannot cover the full quantity, the fillable part is
        # priced; the order is rejected only if even that part is
        # unaffordable, and rejected outright when there is no liquidity.
        cost, fillable = self._market_buy_cost(order.quantity)
        if fillable == ZERO:
            return "no liquidity: no resting asks"
        if account.balance(QUOTE) < cost:
            return (
                f"insufficient {QUOTE}: need {cost} for {fillable} {BASE} "
                f"at current asks, available {account.balance(QUOTE)}"
            )
        return None

    def _market_buy_cost(self, quantity: Decimal) -> tuple[Decimal, Decimal]:
        cost, fillable = ZERO, ZERO
        for ask in sorted(self._asks, key=lambda o: (o.price, o.sequence)):
            take = min(ask.remaining, quantity - fillable)
            assert ask.price is not None
            cost += ask.price * take
            fillable += take
            if fillable >= quantity:
                break
        return cost, fillable

    def _match(self, incoming: Order) -> None:
        """Match against the opposite book, best price first and, within
        a price level, earliest arrival first. Trades execute at the
        resting order's price."""
        opposite = self._asks if incoming.side is Side.BUY else self._bids
        while incoming.remaining > ZERO and opposite:
            if incoming.side is Side.BUY:
                best = min(opposite, key=lambda o: (o.price, o.sequence))
                if (
                    incoming.order_type is OrderType.LIMIT
                    and incoming.price is not None
                    and best.price is not None
                    and best.price > incoming.price
                ):
                    break
            else:
                best = min(opposite, key=lambda o: (-o.price, o.sequence))
                if (
                    incoming.order_type is OrderType.LIMIT
                    and incoming.price is not None
                    and best.price is not None
                    and best.price < incoming.price
                ):
                    break
            assert best.price is not None
            quantity = min(incoming.remaining, best.remaining)
            self._settle(incoming, best, best.price, quantity)
            incoming.remaining -= quantity
            best.remaining -= quantity
            if best.remaining == ZERO:
                best.status = OrderStatus.FILLED
                opposite.remove(best)
            else:
                best.status = OrderStatus.PARTIALLY_FILLED

    def _settle(
        self, incoming: Order, resting: Order, price: Decimal, quantity: Decimal
    ) -> None:
        buy_order = incoming if incoming.side is Side.BUY else resting
        sell_order = resting if incoming.side is Side.BUY else incoming
        buyer = self.accounts[buy_order.account]
        seller = self.accounts[sell_order.account]
        proceeds = price * quantity

        # Buyer pays quote currency. A limit buy pays out of its
        # reservation and gets any price improvement (limit price above
        # trade price) back to available; a market buy pays from
        # available, which was checked before matching.
        if buy_order.order_type is OrderType.LIMIT:
            assert buy_order.price is not None
            held = buy_order.price * quantity
            buyer.reserved[QUOTE] = buyer.reserved_balance(QUOTE) - held
            buyer.available[QUOTE] = buyer.balance(QUOTE) + (held - proceeds)
            buy_order.reserved_remaining -= held
        else:
            buyer.available[QUOTE] = buyer.balance(QUOTE) - proceeds
        seller.available[QUOTE] = seller.balance(QUOTE) + proceeds

        # Seller delivers base currency out of its reservation.
        seller.reserved[BASE] = seller.reserved_balance(BASE) - quantity
        sell_order.reserved_remaining -= quantity
        buyer.available[BASE] = buyer.balance(BASE) + quantity

        self.trades.append(
            Trade(
                trade_id=next(self._trade_ids),
                price=price,
                quantity=quantity,
                buyer=buyer.name,
                seller=seller.name,
                buy_order_id=buy_order.order_id,
                sell_order_id=sell_order.order_id,
                sequence=next(self._sequence),
            )
        )

    def _release_reservation(self, order: Order) -> None:
        if order.reserved_remaining == ZERO:
            return
        account = self.accounts[order.account]
        asset = QUOTE if order.side is Side.BUY else BASE
        self._move(account, asset, order.reserved_remaining, to_reserved=False)
        order.reserved_remaining = ZERO

    @staticmethod
    def _move(
        account: Account, asset: str, amount: Decimal, to_reserved: bool
    ) -> None:
        if to_reserved:
            account.available[asset] = account.balance(asset) - amount
            account.reserved[asset] = account.reserved_balance(asset) + amount
        else:
            account.reserved[asset] = account.reserved_balance(asset) - amount
            account.available[asset] = account.balance(asset) + amount
