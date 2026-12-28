"""Tests for the synthetic exchange. Run: python3 -m unittest -v"""

import unittest
from decimal import Decimal

from exchange import Exchange, OrderStatus, OrderType, Side

D = Decimal


def make_exchange() -> Exchange:
    ex = Exchange()
    ex.create_account("alice", {"USDT": "100000", "BTC": "2"})
    ex.create_account("bob", {"USDT": "100000", "BTC": "2"})
    ex.create_account("carol", {"USDT": "100000", "BTC": "2"})
    return ex


class MatchingTests(unittest.TestCase):
    def test_limit_orders_match_at_resting_price(self):
        ex = make_exchange()
        sell = ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.5", "60000")
        buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "61000")
        self.assertEqual(sell.status, OrderStatus.FILLED)
        self.assertEqual(buy.status, OrderStatus.FILLED)
        self.assertEqual(len(ex.trades), 1)
        # Trade price is the resting (sell) price, not the buyer's limit.
        self.assertEqual(ex.trades[0].price, D("60000"))
        # Price improvement is refunded: bob reserved 30500, paid 30000.
        self.assertEqual(ex.balances("bob")["USDT"]["available"], D("70000"))
        self.assertEqual(ex.balances("bob")["USDT"]["reserved"], D("0"))
        self.assertEqual(ex.balances("bob")["BTC"]["available"], D("2.5"))
        self.assertEqual(ex.balances("alice")["USDT"]["available"], D("130000"))
        self.assertEqual(ex.balances("alice")["BTC"]["available"], D("1.5"))

    def test_price_priority_beats_time_priority(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.4", "60500")
        ex.place_order("carol", Side.SELL, OrderType.LIMIT, "0.4", "60000")
        ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.4", "61000")
        self.assertEqual(ex.trades[0].seller, "carol")
        self.assertEqual(ex.trades[0].price, D("60000"))

    def test_time_priority_within_a_price_level(self):
        ex = make_exchange()
        first = ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.4", "60000")
        second = ex.place_order("carol", Side.SELL, OrderType.LIMIT, "0.4", "60000")
        ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        self.assertEqual(first.status, OrderStatus.FILLED)
        self.assertEqual(second.status, OrderStatus.PARTIALLY_FILLED)
        self.assertEqual(second.remaining, D("0.3"))
        self.assertEqual([t.seller for t in ex.trades], ["alice", "carol"])

    def test_non_crossing_limit_order_rests_in_book(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.5", "62000")
        buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "61000")
        self.assertEqual(buy.status, OrderStatus.OPEN)
        self.assertEqual(ex.trades, [])
        self.assertEqual(
            ex.order_book(),
            {"bids": [(D("61000"), D("0.5"))], "asks": [(D("62000"), D("0.5"))]},
        )

    def test_partial_fill_leaves_remainder_resting(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.3", "60000")
        buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        self.assertEqual(buy.status, OrderStatus.PARTIALLY_FILLED)
        self.assertEqual(buy.remaining, D("0.2"))
        # Reservation for the unfilled part stays held.
        self.assertEqual(ex.balances("bob")["USDT"]["reserved"], D("12000"))

    def test_market_buy_walks_the_book(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.3", "60000")
        ex.place_order("carol", Side.SELL, OrderType.LIMIT, "0.3", "60100")
        buy = ex.place_order("bob", Side.BUY, OrderType.MARKET, "0.5")
        self.assertEqual(buy.status, OrderStatus.FILLED)
        self.assertEqual(
            [(t.price, t.quantity) for t in ex.trades],
            [(D("60000"), D("0.3")), (D("60100"), D("0.2"))],
        )
        # 0.3*60000 + 0.2*60100 = 30020
        self.assertEqual(ex.balances("bob")["USDT"]["available"], D("69980"))

    def test_market_sell_matches_best_bid_first(self):
        ex = make_exchange()
        ex.place_order("alice", Side.BUY, OrderType.LIMIT, "0.3", "59900")
        ex.place_order("carol", Side.BUY, OrderType.LIMIT, "0.3", "60000")
        sell = ex.place_order("bob", Side.SELL, OrderType.MARKET, "0.4")
        self.assertEqual(sell.status, OrderStatus.FILLED)
        self.assertEqual(
            [(t.buyer, t.price) for t in ex.trades],
            [("carol", D("60000")), ("alice", D("59900"))],
        )

    def test_market_order_partial_fill_cancels_remainder(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.2", "60000")
        buy = ex.place_order("bob", Side.BUY, OrderType.MARKET, "0.5")
        self.assertEqual(buy.filled, D("0.2"))
        self.assertEqual(buy.status, OrderStatus.CANCELLED)
        self.assertEqual(ex.balances("bob")["BTC"]["available"], D("2.2"))

    def test_market_order_without_liquidity_is_rejected(self):
        ex = make_exchange()
        buy = ex.place_order("bob", Side.BUY, OrderType.MARKET, "0.5")
        self.assertEqual(buy.status, OrderStatus.REJECTED)
        self.assertIn("no liquidity", buy.reject_reason)


class BalanceCheckTests(unittest.TestCase):
    def test_limit_buy_rejected_when_usdt_insufficient(self):
        ex = make_exchange()
        order = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "3", "60000")
        self.assertEqual(order.status, OrderStatus.REJECTED)
        self.assertIn("insufficient USDT", order.reject_reason)
        self.assertEqual(ex.balances("bob")["USDT"]["reserved"], D("0"))
        self.assertEqual(ex.order_book()["bids"], [])

    def test_sell_rejected_when_btc_insufficient(self):
        ex = make_exchange()
        order = ex.place_order("bob", Side.SELL, OrderType.LIMIT, "3", "60000")
        self.assertEqual(order.status, OrderStatus.REJECTED)
        self.assertIn("insufficient BTC", order.reject_reason)

    def test_market_buy_rejected_when_usdt_insufficient(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "2", "60000")
        order = ex.place_order("bob", Side.BUY, OrderType.MARKET, "2")
        self.assertEqual(order.status, OrderStatus.REJECTED)
        self.assertIn("insufficient USDT", order.reject_reason)
        self.assertEqual(ex.trades, [])

    def test_reserved_funds_cannot_be_spent_twice(self):
        ex = make_exchange()
        first = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "1.5", "60000")
        self.assertEqual(first.status, OrderStatus.OPEN)
        second = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        self.assertEqual(second.status, OrderStatus.REJECTED)

    def test_invalid_orders_are_rejected_with_reasons(self):
        ex = make_exchange()
        cases = [
            ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0", "60000"),
            ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "-1"),
            ex.place_order("bob", Side.BUY, OrderType.MARKET, "0.5", "60000"),
            ex.place_order("nobody", Side.BUY, OrderType.LIMIT, "0.5", "60000"),
        ]
        for order in cases:
            self.assertEqual(order.status, OrderStatus.REJECTED)
            self.assertTrue(order.reject_reason)


class CancelTests(unittest.TestCase):
    def test_cancel_open_order_releases_reservation(self):
        ex = make_exchange()
        order = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        result = ex.cancel_order(order.order_id)
        self.assertTrue(result.cancelled)
        self.assertEqual(order.status, OrderStatus.CANCELLED)
        self.assertEqual(ex.balances("bob")["USDT"]["available"], D("100000"))
        self.assertEqual(ex.balances("bob")["USDT"]["reserved"], D("0"))
        self.assertEqual(ex.order_book()["bids"], [])

    def test_cancel_partially_filled_order_releases_remainder(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.3", "60000")
        buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        result = ex.cancel_order(buy.order_id)
        self.assertTrue(result.cancelled)
        self.assertEqual(ex.balances("bob")["USDT"]["reserved"], D("0"))
        self.assertEqual(ex.balances("bob")["USDT"]["available"], D("82000"))

    def test_filled_order_cannot_be_cancelled(self):
        ex = make_exchange()
        ex.place_order("alice", Side.SELL, OrderType.LIMIT, "0.5", "60000")
        buy = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        result = ex.cancel_order(buy.order_id)
        self.assertFalse(result.cancelled)
        self.assertIn("filled", result.reason)
        self.assertEqual(buy.status, OrderStatus.FILLED)

    def test_double_cancel_and_unknown_id(self):
        ex = make_exchange()
        order = ex.place_order("bob", Side.BUY, OrderType.LIMIT, "0.5", "60000")
        self.assertTrue(ex.cancel_order(order.order_id).cancelled)
        self.assertFalse(ex.cancel_order(order.order_id).cancelled)
        self.assertFalse(ex.cancel_order(99999).cancelled)


if __name__ == "__main__":
    unittest.main()
