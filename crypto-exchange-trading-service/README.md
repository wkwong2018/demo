# Crypto Exchange Trading Service

A small, self-contained synthetic cryptocurrency exchange: order entry,
matching, trade execution, and account balances for one synthetic pair,
**BTC-USDT**. Everything runs in memory with synthetic accounts and
synthetic prices — it never connects to a real exchange, broker API,
live market data, or any paid service.

## What it does

- **Limit and market orders**, buy and sell.
- **Price-time priority** matching: best price first; within a price
  level, the earliest order fills first. Trades execute at the resting
  order's price, so a crossing limit order keeps its price improvement.
- **Pre-trade balance checks with reservations.** A limit buy reserves
  its full quote-currency cost and any sell reserves the base currency,
  so a resting order is always fully backed and reserved funds cannot be
  spent twice. A market buy is priced against the current asks before it
  trades. Orders that cannot be funded are rejected with a reason and
  reserve nothing.
- **Cancellation** of resting orders, releasing the reservation for the
  unfilled remainder. A fully filled order reports that it cannot be
  cancelled rather than pretending the cancellation succeeded.
- **Market orders never rest**: any unfilled remainder is cancelled and
  its reservation released.
- An in-memory **trade ledger** and aggregated **order-book** view.
- Money and quantities use `Decimal` end to end — no binary
  floating-point error in balances.

## Run it

Requires Python 3.10+. No dependencies to install.

```bash
python3 demo.py              # scripted end-to-end scenario
python3 -m unittest -v       # 18 tests
```

The demo seeds three accounts, rests two asks, then walks through a
crossing limit buy (with price-improvement refund), a market buy taking
the next ask, an under-funded order being rejected, and a cancellation
releasing its reservation, printing the book and balances at each step.

## Design choices

**Language: Python, standard library only.** The point of this service is
the matching and accounting rules, and Python keeps those rules readable
in one file with zero setup: anyone can clone, run the demo, and run the
tests with no toolchain or dependency install. It is deliberately a
different shape from a JVM low-latency risk engine — correctness and
clarity of the order lifecycle over raw throughput. `Decimal` gives exact
money arithmetic, and a single lock around order entry keeps matching and
settlement atomic if callers use multiple threads.

**Reservations instead of post-trade checks.** Funds move from
`available` to `reserved` when an order is accepted, settle out of the
reservation on each fill, and return on cancellation. That makes the
balance check a one-time gate at entry and guarantees every resting order
can settle in full.

**Explicit order states.** `OPEN`, `PARTIALLY_FILLED`, `FILLED`,
`CANCELLED`, and `REJECTED` (with a human-readable reason) cover the
whole lifecycle, including the awkward cases: partial market fills,
double cancels, and cancelling a filled order.

## Layout

| File | Contents |
| --- | --- |
| `exchange.py` | The service: accounts, order entry, matching, settlement, cancellation, book and ledger views |
| `demo.py` | Reproducible end-to-end scenario |
| `test_exchange.py` | Unit tests: priority rules, partial fills, market orders, balance checks, cancellation |

## Scope and limits

Deliberately out of scope for this synthetic service: persistence,
networking or an HTTP API, multiple symbols, fees, margin, self-trade
prevention, and any real market connectivity. The matching core is kept
small enough to read in one sitting; those concerns would layer around
it, not change its rules.
