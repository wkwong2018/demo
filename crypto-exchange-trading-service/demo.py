"""Reproducible demo: python3 demo.py

Seeds three synthetic accounts, rests two asks, then shows a crossing
limit buy, a market buy walking the book, a rejected order, and a
cancellation, printing the book, trades, and balances at each step.
"""

from exchange import Exchange, OrderType, Side


def show_book(ex: Exchange) -> None:
    book = ex.order_book()
    print("  asks:", [(str(p), str(q)) for p, q in book["asks"]] or "empty")
    print("  bids:", [(str(p), str(q)) for p, q in book["bids"]] or "empty")


def main() -> None:
    ex = Exchange()
    ex.create_account("alice", {"USDT": "100000", "BTC": "2"})
    ex.create_account("bob", {"USDT": "100000", "BTC": "2"})
    ex.create_account("carol", {"USDT": "100000", "BTC": "2"})

    print("1. Alice and Carol rest limit sells (asks)")
    ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.50", "60000")
    ex.place_order("carol", Side.SELL, OrderType.LIMIT, "0.40", "60100")
    show_book(ex)

    print("2. Bob limit-buys 0.50 BTC with a 60500 limit (crosses Alice)")
    buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.50", "60500")
    print(f"   order {buy.order_id}: {buy.status.value}, filled {buy.filled}")
    print("   trade:", [(str(t.price), str(t.quantity), t.seller) for t in ex.trades])
    print("   Bob USDT (price improvement refunded):", ex.balances("bob")["USDT"])
    show_book(ex)

    print("3. Bob market-buys 0.25 BTC (takes Carol's ask)")
    buy = ex.place_order("bob", Side.BUY, OrderType.MARKET, "0.25")
    print(f"   order {buy.order_id}: {buy.status.value}, filled {buy.filled}")
    show_book(ex)

    print("4. Bob tries to buy 5 BTC at 60000 (not enough USDT)")
    order = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "5", "60000")
    print(f"   order {order.order_id}: {order.status.value} - {order.reject_reason}")

    print("5. Alice rests a bid, then cancels it")
    bid = ex.place_order("alice", Side.BUY, OrderType.LIMIT, "0.10", "59000")
    print("   reserved while resting:", ex.balances("alice")["USDT"])
    result = ex.cancel_order(bid.order_id)
    print(f"   cancel: {result.cancelled} - {result.reason}")
    print("   after cancel:", ex.balances("alice")["USDT"])

    print("6. Final balances")
    for name in ("alice", "bob", "carol"):
        print(f"   {name}:", {a: str(v["available"]) for a, v in ex.balances(name).items()})
    print(f"   trades executed: {len(ex.trades)}")


if __name__ == "__main__":
    main()
