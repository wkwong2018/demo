# mini-RPA — offline trade-limit checker

A small Python portfolio project that checks trades against four limit
rules. It uses **synthetic data only**, makes **no network calls**, and
never connects to a real trading system. Standard library only — no
dependencies to install (Python 3.10+).

## Run

```bash
cd mini-RPA
python main.py                 # check the sample trades.csv
python main.py --input my.csv --output violations.csv
python main.py --source api    # built-in synthetic offline API response
python main.py --source api --simulate-api-failure
python -m unittest discover -s tests
```

The sample `trades.csv` deliberately contains one violation of each
rule, plus clean trades (including one exactly at the limits), so the
default run prints 4 violations.

Exit codes: `0` no violations, `1` violations found, `2` input, config
or API error (nothing was checked; the error is printed to stderr).

## Rules (thresholds in `config.json`)

| Rule | Violation when |
| --- | --- |
| `POSITION_LIMIT` | `abs(quantity)` > `position_limit` (1,000,000) |
| `RESTRICTED_SYMBOL` | symbol is in `restricted_symbols` (`ABCX`, `XYZR`) |
| `NOTIONAL_THRESHOLD` | `abs(quantity) * price` > `notional_threshold` (5,000,000) |
| `OUTSIDE_MARKET_HOURS` | timestamp time is outside 09:30–16:00 (inclusive) |

Quantity may be signed (buy/sell); limits use its absolute value.
Values exactly at a limit pass. Market hours compare the wall-clock
time as written in the timestamp — no timezone conversion.

## Input format

CSV with header `id,symbol,quantity,price,timestamp`, e.g.
`T001,ALPHA,100,25.00,2026-01-05T10:00:00`. A malformed row is
reported as `INVALID_RECORD` and the remaining rows are still checked.
A missing file or missing column is a fatal, clearly reported error —
the program never hangs or silently swallows failures.

## Limitations

- Demo only: no real market data, broker/API integration, database,
  job queue, or scheduling. The `--source api` mode returns a fixed
  synthetic payload so the flow can be shown fully offline.
- Single market-hours window per day; no holidays or overnight sessions.
- Checks are per-trade; positions are not aggregated across trades.
