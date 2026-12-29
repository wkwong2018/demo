"""Tests: python3 -m unittest -v"""
import unittest
from datetime import date
from decimal import Decimal

from demo import TRADES
from post_trade import (Trade, allocate, clearing_entries,
                        next_business_day, process, report)


def trade(**kw):
    base = dict(trade_id="X", symbol="ACME", side="buy", quantity=100,
                price=Decimal("10.00"), trade_date=date(2026, 12, 29),
                allocation_ratios={"A": Decimal("0.6"),
                                   "B": Decimal("0.4")})
    base.update(kw)
    return Trade(**base)


class AllocationTests(unittest.TestCase):
    def test_parts_sum_exactly_to_trade_quantity(self):
        allocs, brk = allocate(trade(quantity=500, allocation_ratios={
            "A": Decimal(1) / 3, "B": Decimal(1) / 3,
            "C": Decimal(1) / 3}))
        self.assertIsNone(brk)
        self.assertEqual(sum(a.quantity for a in allocs), 500)
        self.assertEqual(sorted(a.quantity for a in allocs),
                         [166, 167, 167])

    def test_ratio_mismatch_is_a_break_not_a_silent_skip(self):
        allocs, brk = allocate(trade(allocation_ratios={
            "A": Decimal("0.5"), "B": Decimal("0.4")}))
        self.assertEqual(allocs, [])
        self.assertEqual(brk.kind, "allocation_mismatch")
        self.assertIn("0.9", brk.reason)

    def test_cash_is_decimal_and_exact(self):
        allocs, _ = allocate(trade())
        self.assertTrue(all(isinstance(a.cash, Decimal)
                            for a in allocs))
        self.assertEqual(sum(a.cash for a in allocs),
                         Decimal("1000.00"))


class ClearingTests(unittest.TestCase):
    def test_buy_receives_securities_pays_cash(self):
        t = trade()
        allocs, _ = allocate(t)
        for e in clearing_entries(t, allocs):
            self.assertGreater(e.securities, 0)
            self.assertLess(e.cash, 0)

    def test_sell_is_the_reverse(self):
        t = trade(side="sell")
        allocs, _ = allocate(t)
        for e in clearing_entries(t, allocs):
            self.assertLess(e.securities, 0)
            self.assertGreater(e.cash, 0)


class LifecycleTests(unittest.TestCase):
    def test_t_plus_1_skips_weekend(self):
        # 2026-12-29 is a Tuesday; Friday 2027-01-01 -> Monday 01-04.
        self.assertEqual(next_business_day(date(2026, 12, 29)),
                         date(2026, 12, 30))
        self.assertEqual(next_business_day(date(2027, 1, 1)),
                         date(2027, 1, 4))

    def test_happy_path_status_history(self):
        result = process([trade()])
        self.assertEqual(result["confirmations"][0].history,
                         ["captured", "confirmed", "allocated",
                          "cleared", "settled"])
        self.assertEqual(result["breaks"], [])

    def test_settlement_failure_keeps_reason(self):
        result = process([trade(
            settle_fail_reason="insufficient cash (synthetic)")])
        self.assertEqual(result["confirmations"][0].status, "failed")
        self.assertEqual(result["settlements"][0].status, "failed")
        self.assertIn("insufficient cash",
                      result["settlements"][0].reason)
        self.assertEqual(result["breaks"][0].kind,
                         "settlement_failure")

    def test_demo_has_both_break_kinds_and_report_lists_them(self):
        result = process(TRADES)
        kinds = {b.kind for b in result["breaks"]}
        self.assertEqual(kinds, {"allocation_mismatch",
                                 "settlement_failure"})
        text = report(result)
        for section in ("TRADES", "CONFIRMATIONS", "ALLOCATIONS",
                        "CLEARING", "SETTLEMENT", "BREAKS"):
            self.assertIn(section, text)
        self.assertIn("T-003", text)
        self.assertIn("T-004", text)


if __name__ == "__main__":
    unittest.main()
