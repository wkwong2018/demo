"""Tests for mini-RPA. Run from mini-RPA/: python -m unittest discover -s tests"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as checker  # noqa: E402

CONFIG = checker.load_config(
    Path(__file__).resolve().parents[1] / "config.json")


def trade(**overrides):
    base = {"id": "T1", "symbol": "ALPHA", "quantity": "100",
            "price": "25.00", "timestamp": "2026-01-05T10:00:00"}
    base.update(overrides)
    return base


def rules(raw):
    return [v.rule for v in checker.check_trade(raw, CONFIG)]


class RuleTests(unittest.TestCase):
    def test_clean_trade_and_boundaries_pass(self):
        self.assertEqual(rules(trade()), [])
        # Exactly at both limits and at market close: still clean.
        self.assertEqual(rules(trade(
            quantity="1000000", price="5.00",
            timestamp="2026-01-05T16:00:00")), [])

    def test_position_limit(self):
        self.assertEqual(rules(trade(quantity="1000001", price="1.00")),
                         ["POSITION_LIMIT"])
        self.assertEqual(rules(trade(quantity="-1000001", price="1.00")),
                         ["POSITION_LIMIT"])

    def test_restricted_symbol_case_insensitive(self):
        self.assertEqual(rules(trade(symbol="abcx")), ["RESTRICTED_SYMBOL"])

    def test_notional_threshold(self):
        self.assertEqual(rules(trade(quantity="100000", price="60.00")),
                         ["NOTIONAL_THRESHOLD"])

    def test_outside_market_hours(self):
        self.assertEqual(rules(trade(timestamp="2026-01-05T08:15:00")),
                         ["OUTSIDE_MARKET_HOURS"])
        self.assertEqual(rules(trade(timestamp="2026-01-05T16:00:01")),
                         ["OUTSIDE_MARKET_HOURS"])

    def test_invalid_record_does_not_stop_other_trades(self):
        violations = checker.check_trades(
            [trade(id="BAD", quantity="ten"), trade(id="OK")], CONFIG)
        self.assertEqual([(v.trade_id, v.rule) for v in violations],
                         [("BAD", "INVALID_RECORD")])
        self.assertEqual(rules(trade(price="-1")), ["INVALID_RECORD"])
        self.assertEqual(rules(trade(timestamp="not-a-time")),
                         ["INVALID_RECORD"])


class SourceAndCliTests(unittest.TestCase):
    def test_missing_file_is_fatal_and_clear(self):
        with self.assertRaisesRegex(checker.CheckerError, "not found"):
            checker.read_trades_csv("does-not-exist.csv")
        self.assertEqual(checker.main(["--input", "does-not-exist.csv"]), 2)

    def test_missing_column_is_fatal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "trades.csv"
            path.write_text("id,symbol\nT1,ALPHA\n", encoding="utf-8")
            with self.assertRaisesRegex(checker.CheckerError,
                                        "missing column"):
                checker.read_trades_csv(path)

    def test_synthetic_api_and_simulated_failure(self):
        trades = checker.fetch_synthetic_api_trades()
        self.assertEqual([v.rule for v in
                          checker.check_trades(trades, CONFIG)],
                         ["RESTRICTED_SYMBOL"])
        with self.assertRaisesRegex(checker.CheckerError, "API"):
            checker.fetch_synthetic_api_trades(simulate_failure=True)
        self.assertEqual(checker.main(
            ["--source", "api", "--simulate-api-failure"]), 2)

    def test_sample_file_exit_code_and_violations(self):
        sample = Path(__file__).resolve().parents[1] / "trades.csv"
        violations = checker.check_trades(
            checker.read_trades_csv(sample), CONFIG)
        self.assertEqual([v.rule for v in violations],
                         ["POSITION_LIMIT", "RESTRICTED_SYMBOL",
                          "NOTIONAL_THRESHOLD", "OUTSIDE_MARKET_HOURS"])
        self.assertEqual(checker.main([]), 1)  # sample has violations


if __name__ == "__main__":
    unittest.main()
