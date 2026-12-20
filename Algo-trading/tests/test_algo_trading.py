import csv
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as algo  # noqa: E402


def write_csv(path, header, rows):
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


class AlgoTradingTests(unittest.TestCase):
    def run_main(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = algo.main(argv)
        return code, out.getvalue(), err.getvalue()

    def test_offline_sample_run(self):
        code, out, _ = self.run_main([])
        self.assertEqual(code, 0)
        self.assertIn("SYN-UP", out)
        self.assertIn("screened out: SYN-SKIP", out)

    def test_scoring_order_and_labels(self):
        candidates = algo.load_candidates(algo.DEFAULT_CANDIDATES)
        prices = algo.synthetic_prices([c["ticker"] for c in candidates])
        results, screened_out = algo.analyse(candidates, prices)
        self.assertEqual(screened_out, ["SYN-SKIP"])
        by_ticker = {r["ticker"]: r for r in results}
        self.assertGreater(by_ticker["SYN-UP"]["score"],
                           by_ticker["SYN-DOWN"]["score"])
        self.assertEqual(by_ticker["SYN-UP"]["label"], "Buy")
        self.assertEqual(by_ticker["SYN-DOWN"]["label"], "Sell")
        self.assertEqual(results[0]["score"],
                         max(r["score"] for r in results))

    def test_missing_input_file(self):
        code, _, err = self.run_main(["--candidates", "no-such-file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("not found", err)

    def test_missing_column(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidates.csv"
            write_csv(path, ["ticker", "pe_ratio"], [["AAA", "10"]])
            code, _, err = self.run_main(["--candidates", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("missing column", err)
        self.assertIn("revenue_growth_pct", err)

    def test_insufficient_price_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates.csv"
            prices = Path(tmp) / "prices.csv"
            write_csv(candidates,
                      ["ticker", "pe_ratio", "revenue_growth_pct",
                       "debt_to_equity"], [["AAA", "10", "5", "0.5"]])
            write_csv(prices, ["date", "ticker", "close"],
                      [[f"2026-01-{day:02d}", "AAA", "100"]
                       for day in range(1, 11)])
            code, _, err = self.run_main(
                ["--candidates", str(candidates),
                 "--prices", str(prices)])
        self.assertEqual(code, 2)
        self.assertIn("at least 50 price rows", err)

    def test_user_supplied_files_are_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidates = Path(tmp) / "candidates.csv"
            prices = Path(tmp) / "prices.csv"
            write_csv(candidates,
                      ["ticker", "pe_ratio", "revenue_growth_pct",
                       "debt_to_equity"], [["ZZZ", "8", "20", "0.1"]])
            write_csv(prices, ["date", "ticker", "close"],
                      [[f"2026-{(day // 28) + 1:02d}-{(day % 28) + 1:02d}",
                        "ZZZ", str(50 + day)] for day in range(60)])
            code, out, _ = self.run_main(
                ["--candidates", str(candidates),
                 "--prices", str(prices)])
        self.assertEqual(code, 0)
        self.assertIn("ZZZ", out)

    def test_multiindex_header_flattening(self):
        self.assertEqual(algo.flatten_column("('Close', 'AAPL')"), "close")
        self.assertEqual(algo.flatten_column("Close"), "close")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.csv"
            write_csv(path, ["Date", "Ticker", "('Close', 'AAA')"],
                      [[f"2026-01-{day:02d}", "AAA", "100"]
                       for day in range(1, 29)])
            prices = algo.load_prices(path)
        self.assertEqual(len(prices["AAA"]), 28)

    def test_screen_rejects_weak_fundamentals(self):
        weak = {"ticker": "WEAK", "pe_ratio": 55.0,
                "revenue_growth_pct": -4.0, "debt_to_equity": 3.5}
        self.assertFalse(algo.passes_screen(weak))


if __name__ == "__main__":
    unittest.main()
