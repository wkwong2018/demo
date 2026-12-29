# Post-Trade Lifecycle (synthetic demo)

A standalone, rerunnable demonstration of the post-trade lifecycle for
already-executed trades: confirmation, allocation, clearing, T+1
settlement, and break reporting. Every trade, account, symbol and amount
is synthetic. Nothing connects to any broker, clearing house, market
data feed or external service.

## Language choice

Python 3, standard library only. Post-trade logic is mostly exact
arithmetic and state transitions, so `Decimal` amounts, dataclasses and
`unittest` cover it with zero dependencies: anyone can rerun the demo
with a stock Python 3 install, and the money maths never touches binary
floating point.

## Run it

```bash
python3 demo.py            # prints the full text report
python3 -m unittest -v     # runs the test suite
```

## What the demo shows

Four synthetic executed trades on 2026-12-29:

| Trade | Side | Qty | Symbol | Allocation | Outcome |
|---|---|---|---|---|---|
| T-001 | buy | 1000 | ACME | ACC-A 60% / ACC-B 40% | settles T+1 |
| T-002 | sell | 500 | BETA | thirds across ACC-A/B/C (167/167/166) | settles T+1 |
| T-003 | buy | 300 | GAMMA | ratios sum to 0.9 | **break: allocation mismatch** |
| T-004 | sell | 200 | DELTA | ACC-B 50% / ACC-C 50% | **break: settlement failure** |

## Design

- **Confirmation** — each trade gets a confirmation whose status walks
  `captured -> confirmed -> allocated -> cleared -> settled`, or ends at
  `failed`. The full history is kept, not just the final state.
- **Allocation** — a block trade is split across two or more synthetic
  accounts by ratio using the largest-remainder method, so allocated
  quantities always sum exactly to the trade quantity (500 in thirds is
  167/167/166, never 499 or 501). Ratios that do not sum to 1 are a
  break, not a silent rounding.
- **Clearing** — per account, signed securities and cash: a buy receives
  securities and pays cash; a sell delivers securities and receives
  cash. Amounts are `Decimal`, quantised to cents.
- **Settlement** — scheduled T+1 (next business day, weekends skipped).
  A trade is `settled` only when settlement succeeds; a failure keeps
  its reason and stays visible.
- **Breaks** — allocation mismatches and settlement failures are
  collected with reasons and printed in their own report section.
  Nothing is silently skipped: a broken trade still appears in the
  trades and confirmations sections with status `failed`.

## Files

- `post_trade.py` — the lifecycle engine and text report.
- `demo.py` — the four synthetic trades and the rerunnable entry point.
- `test_post_trade.py` — `unittest` suite: exact allocation sums,
  ratio-mismatch break, Decimal cash, buy/sell clearing signs, T+1
  weekend handling, settlement-failure reason, report sections.

## Scope limits

Deliberately out of scope: order entry and matching (trades arrive
already executed), real calendars beyond weekend skipping, netting
across symbols, partial settlement, and any external connectivity.
