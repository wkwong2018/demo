"""Rerunnable synthetic demo: python3 demo.py"""
from datetime import date
from decimal import Decimal

from post_trade import Trade, process, report

TRADES = [
    # Block buy split 60/40 across two synthetic accounts; settles.
    Trade("T-001", "ACME", "buy", 1000, Decimal("25.50"),
          date(2026, 12, 29),
          {"ACC-A": Decimal("0.6"), "ACC-B": Decimal("0.4")}),
    # Sell split in thirds across three accounts (167/167/166); settles.
    Trade("T-002", "BETA", "sell", 500, Decimal("40.00"),
          date(2026, 12, 29),
          {"ACC-A": Decimal(1) / 3, "ACC-B": Decimal(1) / 3,
           "ACC-C": Decimal(1) / 3}),
    # Break 1: ratios sum to 0.9, so allocation cannot proceed.
    Trade("T-003", "GAMMA", "buy", 300, Decimal("12.75"),
          date(2026, 12, 29),
          {"ACC-A": Decimal("0.5"), "ACC-B": Decimal("0.4")}),
    # Break 2: allocates and clears, then fails to settle.
    Trade("T-004", "DELTA", "sell", 200, Decimal("88.10"),
          date(2026, 12, 29),
          {"ACC-B": Decimal("0.5"), "ACC-C": Decimal("0.5")},
          settle_fail_reason="insufficient securities in ACC-C "
                             "(synthetic)"),
]

if __name__ == "__main__":
    print(report(process(TRADES)))
