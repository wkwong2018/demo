#!/usr/bin/env python3
"""mini-RPA: offline trade-limit checker using synthetic data only.

Reads trades from a CSV file (default) or a built-in synthetic API
response, then checks four rules: position limit, restricted symbols,
notional threshold, and market hours. It never connects to a network
or a real trading system.

Exit codes: 0 = no violations, 1 = violations found,
2 = input/config/API error (nothing was checked).
"""

import argparse
import csv
import json
import sys
from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal, InvalidOperation
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
REQUIRED_COLUMNS = ("id", "symbol", "quantity", "price", "timestamp")

# Built-in synthetic payload returned by the offline "API" source.
SYNTHETIC_API_TRADES = [
    {"id": "API-001", "symbol": "ALPHA", "quantity": 100,
     "price": "25.00", "timestamp": "2026-01-05T10:00:00"},
    {"id": "API-002", "symbol": "XYZR", "quantity": 10,
     "price": "10.00", "timestamp": "2026-01-05T10:05:00"},
]


class CheckerError(Exception):
    """Fatal error: the run cannot check anything (exit code 2)."""


@dataclass(frozen=True)
class Config:
    position_limit: int
    restricted_symbols: frozenset
    notional_threshold: Decimal
    market_start: time
    market_end: time


@dataclass(frozen=True)
class Violation:
    trade_id: str
    rule: str
    detail: str


def _positive_int(value, name):
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise CheckerError(f"config {name} must be a positive integer")
    return value


def _positive_decimal(value, name):
    try:
        number = Decimal(str(value))
    except InvalidOperation:
        raise CheckerError(f"config {name} must be a number") from None
    if not number.is_finite() or number <= 0:
        raise CheckerError(f"config {name} must be positive and finite")
    return number


def _parse_clock(value, name):
    try:
        return datetime.strptime(str(value), "%H:%M").time()
    except ValueError:
        raise CheckerError(f"config {name} must be HH:MM") from None


def load_config(path):
    """Load and validate config.json; raise CheckerError on any problem."""
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise CheckerError(f"config file not found: {path}") from None
    except (OSError, json.JSONDecodeError) as exc:
        raise CheckerError(f"cannot read config {path}: {exc}") from None
    if not isinstance(raw, dict):
        raise CheckerError("config must be a JSON object")
    symbols = raw.get("restricted_symbols")
    if not isinstance(symbols, list) or not all(
            isinstance(s, str) and s.strip() for s in symbols):
        raise CheckerError(
            "config restricted_symbols must be a list of symbol strings")
    hours = raw.get("market_hours")
    if not isinstance(hours, dict):
        raise CheckerError("config market_hours must be an object")
    start = _parse_clock(hours.get("start"), "market_hours.start")
    end = _parse_clock(hours.get("end"), "market_hours.end")
    if start >= end:
        raise CheckerError("config market_hours.start must be before end")
    return Config(
        position_limit=_positive_int(
            raw.get("position_limit"), "position_limit"),
        restricted_symbols=frozenset(s.strip().upper() for s in symbols),
        notional_threshold=_positive_decimal(
            raw.get("notional_threshold"), "notional_threshold"),
        market_start=start,
        market_end=end,
    )


def read_trades_csv(path):
    """Return raw trade dicts from CSV; fatal errors raise CheckerError."""
    try:
        handle = open(path, newline="", encoding="utf-8-sig")
    except FileNotFoundError:
        raise CheckerError(f"trades file not found: {path}") from None
    except OSError as exc:
        raise CheckerError(f"cannot read trades file {path}: {exc}") from None
    with handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED_COLUMNS
                   if c not in (reader.fieldnames or [])]
        if missing:
            raise CheckerError(
                f"{path} is missing column(s): {', '.join(missing)}")
        return list(reader)


def fetch_synthetic_api_trades(simulate_failure=False):
    """Offline stand-in for an API call; never touches the network."""
    if simulate_failure:
        raise CheckerError(
            "synthetic API request failed (simulated); no trades checked")
    return [dict(trade) for trade in SYNTHETIC_API_TRADES]
def _parse_trade(raw):
    """Validate one raw record; return (id, symbol, qty, price, timestamp).

    Raises ValueError with a human-readable reason for bad records.
    Quantity may be signed (buy/sell); limits use its absolute value.
    """
    if not isinstance(raw, dict) or None in raw:
        raise ValueError("record has extra fields")
    trade_id = str(raw.get("id") or "").strip()
    symbol = str(raw.get("symbol") or "").strip().upper()
    if not trade_id:
        raise ValueError("missing id")
    if not symbol:
        raise ValueError("missing symbol")
    raw_qty = raw.get("quantity")
    if isinstance(raw_qty, bool):
        raise ValueError("quantity must be a non-zero integer")
    try:
        quantity = int(str(raw_qty).strip(), 10)
    except (TypeError, ValueError):
        raise ValueError("quantity must be a non-zero integer") from None
    if quantity == 0:
        raise ValueError("quantity must be a non-zero integer")
    try:
        price = Decimal(str(raw.get("price")).strip())
    except InvalidOperation:
        raise ValueError("price must be a positive number") from None
    if not price.is_finite() or price <= 0:
        raise ValueError("price must be a positive number")
    try:
        timestamp = datetime.fromisoformat(str(raw.get("timestamp")).strip())
    except (TypeError, ValueError):
        raise ValueError("timestamp must be ISO 8601") from None
    return trade_id, symbol, quantity, price, timestamp


def check_trade(raw, config, row_label=""):
    """Check one record against the four rules; return Violations.

    A malformed record yields one INVALID_RECORD violation instead of
    aborting the whole run, so other trades are still checked.
    """
    fallback_id = str(raw.get("id") or "").strip() if isinstance(raw, dict) \
        else ""
    try:
        trade_id, symbol, quantity, price, timestamp = _parse_trade(raw)
    except ValueError as exc:
        where = f"{row_label}: " if row_label else ""
        return [Violation(fallback_id or "unknown", "INVALID_RECORD",
                          f"{where}{exc}")]
    violations = []
    if abs(quantity) > config.position_limit:
        violations.append(Violation(
            trade_id, "POSITION_LIMIT",
            f"|quantity| {abs(quantity)} > limit {config.position_limit}"))
    if symbol in config.restricted_symbols:
        violations.append(Violation(
            trade_id, "RESTRICTED_SYMBOL", f"{symbol} is restricted"))
    notional = abs(quantity) * price
    if notional > config.notional_threshold:
        violations.append(Violation(
            trade_id, "NOTIONAL_THRESHOLD",
            f"notional {notional} > threshold "
            f"{config.notional_threshold}"))
    # Wall-clock time as written; no timezone conversion (see README).
    if not config.market_start <= timestamp.time() <= config.market_end:
        violations.append(Violation(
            trade_id, "OUTSIDE_MARKET_HOURS",
            f"{timestamp.time():%H:%M:%S} outside "
            f"{config.market_start:%H:%M}-{config.market_end:%H:%M}"))
    return violations


def check_trades(raw_trades, config):
    violations = []
    for index, raw in enumerate(raw_trades, start=1):
        violations.extend(check_trade(raw, config, row_label=f"row {index}"))
    return violations


def write_violations_csv(violations, path):
    try:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["trade_id", "rule", "detail"])
            for v in violations:
                writer.writerow([v.trade_id, v.rule, v.detail])
    except OSError as exc:
        raise CheckerError(f"cannot write output {path}: {exc}") from None


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline synthetic trade-limit checker (mini-RPA).")
    parser.add_argument("--source", choices=("file", "api"), default="file",
                        help="file = CSV input (default); "
                             "api = built-in synthetic offline response")
    parser.add_argument("--input", default=None,
                        help="trades CSV path (default: trades.csv "
                             "beside main.py)")
    parser.add_argument("--config", default=None,
                        help="config path (default: config.json "
                             "beside main.py)")
    parser.add_argument("--output", default=None,
                        help="also write violations to this CSV path")
    parser.add_argument("--simulate-api-failure", action="store_true",
                        help="with --source api, simulate an API failure")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        config = load_config(args.config or BASE_DIR / "config.json")
        if args.source == "api":
            raw_trades = fetch_synthetic_api_trades(
                simulate_failure=args.simulate_api_failure)
        else:
            raw_trades = read_trades_csv(args.input or BASE_DIR / "trades.csv")
        violations = check_trades(raw_trades, config)
        if args.output:
            write_violations_csv(violations, args.output)
    except CheckerError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    for v in violations:
        print(f"{v.trade_id}: {v.rule} - {v.detail}")
    print(f"Checked {len(raw_trades)} trade(s); "
          f"{len(violations)} violation(s).")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
