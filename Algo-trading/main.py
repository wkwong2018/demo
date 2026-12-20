#!/usr/bin/env python3
"""Offline stock screener/analyser (portfolio demo).

Buy/Hold/Sell is an analysis label only: no broker, no orders, no network.
"""
import argparse, csv, math, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
DEFAULT_CANDIDATES = BASE / "data" / "sample_candidates.csv"
MIN_PRICE_ROWS = 50  # for the 50-day moving average
CANDIDATE_COLUMNS = ("ticker", "pe_ratio", "revenue_growth_pct",
                     "debt_to_equity")
PRICE_COLUMNS = ("date", "ticker", "close")


class InputError(Exception):
    """Missing file, missing column or unusable data."""


def flatten_column(name):
    """Normalise header, incl. yfinance MultiIndex ('Close','AAPL')."""
    text = str(name).strip()
    if text.startswith("(") and "," in text:
        text = text[1:].split(",", 1)[0].strip(" '\"")
    return text.lower().replace(" ", "_")


def _read_rows(path, required, label):
    path = Path(path)
    if not path.is_file():
        raise InputError(f"{label} file not found: {path}")
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise InputError(f"{label} file is empty: {path}")
        field_map = {flatten_column(n): n for n in reader.fieldnames if n}
        missing = [c for c in required if c not in field_map]
        if missing:
            raise InputError(f"{label} file {path} is missing column(s): "
                             + ", ".join(missing))
        rows = [{c: (row[field_map[c]] or "").strip() for c in required}
                for row in reader]
    if not rows:
        raise InputError(f"{label} file has no data rows: {path}")
    return rows


def _number(value, label, row_no):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise InputError(f"{label} row {row_no}: not a number: {value!r}")
    if not math.isfinite(number):
        raise InputError(f"{label} row {row_no}: not finite: {value!r}")
    return number


def load_candidates(path):
    candidates, seen = [], set()
    rows = _read_rows(path, CANDIDATE_COLUMNS, "candidates")
    for i, row in enumerate(rows, start=2):
        ticker = row["ticker"].upper()
        if not ticker or ticker in seen:
            raise InputError(f"candidates row {i}: empty/duplicate ticker")
        seen.add(ticker)
        candidates.append({
            "ticker": ticker,
            "pe_ratio": _number(row["pe_ratio"], "candidates", i),
            "revenue_growth_pct": _number(
                row["revenue_growth_pct"], "candidates", i),
            "debt_to_equity": _number(row["debt_to_equity"],
                                       "candidates", i)})
    return candidates


def load_prices(path):
    prices, seen = {}, set()
    for i, row in enumerate(_read_rows(path, PRICE_COLUMNS, "prices"), 2):
        ticker, date = row["ticker"].upper(), row["date"]
        close = _number(row["close"], "prices", i)
        if not ticker or not date or close <= 0:
            raise InputError(f"prices row {i}: bad ticker/date/close")
        if (ticker, date) in seen:
            raise InputError(f"prices row {i}: duplicate {ticker} {date}")
        seen.add((ticker, date))
        prices.setdefault(ticker, []).append((date, close))
    return {t: [c for _, c in sorted(rows)] for t, rows in prices.items()}


def synthetic_prices(tickers, days=80):
    profiles = {  # ticker: (start, daily drift, wave amplitude)
        "SYN-UP": (100.0, 0.40, 4.0), "SYN-VALUE": (60.0, 0.18, 2.5),
        "SYN-FLAT": (80.0, 0.02, 2.0), "SYN-DOWN": (140.0, -0.55, 3.0)}
    return {t: [round(profiles[t][0] + profiles[t][1] * d
                      + profiles[t][2] * math.sin(d / 5.0), 2)
                for d in range(days)]
            for t in tickers if t in profiles}


def passes_screen(c):
    return (0 < c["pe_ratio"] <= 30 and c["revenue_growth_pct"] >= 0
            and c["debt_to_equity"] <= 2.0)


def sma(values, window):
    return sum(values[-window:]) / window


def rsi(closes, period=14):
    changes = [b - a for a, b in zip(closes, closes[1:])][-period:]
    gains = sum(c for c in changes if c > 0) / period
    losses = sum(-c for c in changes if c < 0) / period
    if losses == 0:
        return 100.0 if gains > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + gains / losses)


def _clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def score_stock(candidate, closes):
    if len(closes) < MIN_PRICE_ROWS:
        raise InputError(f"{candidate['ticker']}: need at least "
                         f"{MIN_PRICE_ROWS} price rows, got {len(closes)}")
    close, sma20, sma50 = closes[-1], sma(closes, 20), sma(closes, 50)
    momentum_pct = (closes[-1] / closes[-21] - 1.0) * 100.0
    rsi_value = rsi(closes)
    trend = ((10 if close > sma20 else 0) + (10 if sma20 > sma50 else 0)
             + (10 if close > sma50 else 0))                     # /30
    momentum = _clamp((momentum_pct + 10.0) / 20.0) * 20          # /20
    rsi_score = _clamp(20.0 - abs(rsi_value - 57.5) * 0.5, 0, 20)  # /20
    valuation = _clamp((30.0 - candidate["pe_ratio"]) / 20.0) * 15  # /15
    growth = _clamp((candidate["revenue_growth_pct"] + 5.0) / 25.0) * 10
    leverage = _clamp((2.0 - candidate["debt_to_equity"]) / 2.0) * 5
    total = trend + momentum + rsi_score + valuation + growth + leverage
    label = "Buy" if total >= 70 else "Sell" if total <= 40 else "Hold"
    return {"ticker": candidate["ticker"], "close": round(close, 2),
            "sma20": round(sma20, 2), "sma50": round(sma50, 2),
            "momentum_20d_pct": round(momentum_pct, 2),
            "rsi14": round(rsi_value, 1), "score": round(total, 1),
            "label": label}


def analyse(candidates, prices):
    results, screened_out = [], []
    for candidate in candidates:
        if not passes_screen(candidate):
            screened_out.append(candidate["ticker"])
            continue
        closes = prices.get(candidate["ticker"])
        if not closes:
            raise InputError(f"{candidate['ticker']}: no price data")
        results.append(score_stock(candidate, closes))
    return sorted(results, key=lambda r: r["score"], reverse=True), \
        screened_out


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Offline screener/analyser; never places orders.")
    parser.add_argument("--candidates", default=str(DEFAULT_CANDIDATES),
                        help="candidates CSV (default: bundled sample)")
    parser.add_argument("--prices", default=None,
                        help="prices CSV date,ticker,close (default: "
                             "synthetic sample prices)")
    args = parser.parse_args(argv)
    try:
        candidates = load_candidates(args.candidates)
        prices = (load_prices(args.prices) if args.prices else
                  synthetic_prices([c["ticker"] for c in candidates]))
        results, screened_out = analyse(candidates, prices)
    except InputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print("ticker  close   sma20   sma50   mom20%  rsi14  score  label")
    for r in results:
        print(f"{r['ticker']:<8}{r['close']:<8}{r['sma20']:<8}"
              f"{r['sma50']:<8}{r['momentum_20d_pct']:<8}"
              f"{r['rsi14']:<7}{r['score']:<7}{r['label']}")
    if screened_out:
        print("screened out: " + ", ".join(screened_out))
    if not results:
        print("no candidates passed the screen")
    return 0


if __name__ == "__main__":
    sys.exit(main())
