# Algo-trading — offline stock screener & analyser

A portfolio demo that screens stock candidates on simple fundamentals
and scores the survivors with technical indicators. It runs fully
offline on synthetic sample data: no network calls, no live downloads.

**Analysis only.** The `Buy` / `Hold` / `Sell` output is a scoring
label. This program never connects to a broker and never places,
modifies or cancels any order. It is not investment advice.

## Run it (offline)

```bash
cd Algo-trading
python main.py
```

That uses the bundled synthetic candidates
(`data/sample_candidates.csv`) and deterministic synthetic prices
generated in code, and prints a ranked table plus any screened-out
tickers. Exit code `0` on success.

With your own CSV files (the paths given are the files actually read):

```bash
python main.py --candidates my_candidates.csv --prices my_prices.csv
```

- Candidates CSV columns: `ticker,pe_ratio,revenue_growth_pct,debt_to_equity`
- Prices CSV columns: `date,ticker,close` (long format, one row per
  ticker per day; at least 50 rows per screened ticker). Headers are
  case-insensitive, and yfinance-style MultiIndex headers such as
  `('Close', 'AAPL')` are flattened to `close`. If `--prices` is
  omitted, synthetic prices exist only for the sample tickers, so
  other tickers report missing price data.

## How it works

1. **Screen** — keep candidates with `0 < pe_ratio <= 30`,
   `revenue_growth_pct >= 0` and `debt_to_equity <= 2.0`.
2. **Score** each survivor 0–100:
   - Trend (30): close above SMA20, SMA20 above SMA50, close above
     SMA50 — 10 points each.
   - Momentum (20): 20-day return, scaled linearly from −10% (0
     points) to +10% (20 points), clamped.
   - RSI14 (20): full points near 57.5, losing 0.5 points per RSI
     point away from it, floored at 0.
   - Valuation (15): P/E of 10 or below scores full, 30 scores 0,
     linear between.
   - Growth (10): revenue growth from −5% (0) to +20% (10), clamped.
   - Leverage (5): debt/equity 0 scores full, 2.0 scores 0, linear.
3. **Label** — score ≥ 70 `Buy`, ≤ 40 `Sell`, otherwise `Hold`.

## Errors

Missing input file, missing CSV column, non-numeric values, duplicate
rows, non-positive closes, or fewer than 50 price rows for a screened
ticker print a clear `error: ...` message to stderr and exit `2`.

## Tests

```bash
python -m unittest discover -s tests -v
```

Tests cover the offline sample run, scoring order/labels, missing
input, missing columns, insufficient price history, the screen, and
MultiIndex header flattening. They use only synthetic/temp data, make
no network calls and call no broker.

## Dependencies & limitations

Python 3.10+ standard library only (see `requirements.txt`); SMA, RSI
and momentum are pure Python, so TA-Lib/pandas/yfinance are not needed.
There is deliberately no live-download mode. Sample tickers and prices
are synthetic — not real securities, accounts or holdings. The scoring
weights are illustrative, not backtested.
