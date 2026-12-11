# Market Risk — JVM Low-Latency Scenario Calculator

Synthetic low-latency portfolio risk calculator on the JVM, showing
allocation-conscious Java, a small Spring Boot API, tests, and a container,
using only synthetic data.

## What it calculates

Each position has a quantity, a price and a factor beta. For a scenario
factor shock `s` (e.g. `-0.10` for −10%), a position's percentage move is
`beta × s`, capped to ±50% so one scenario cannot move a position by more
than half its value. Scenario P&L is the sum over positions of
`quantity × price × move`. The headline numbers are:

- **Scenario P&L** for each shock in the grid (default −20% … +20%)
- **Worst scenario loss** — the largest loss across the grid, floored at 0
- **Delta exposure** — `sum(quantity × price × beta)`

All data is synthetic: 12 fictional instruments in
[`data/positions.csv`](data/positions.csv). No market data, no broker APIs,
no API keys, no network needed at runtime.

## Low-allocation design

The calculation hot loop (`RiskEngine.calculate`) is written to avoid
allocation and GC pressure:

- Positions are stored as parallel primitive arrays (`double[] quantity`,
  `price`, `beta`) — structure of arrays, contiguous memory, no boxing.
- Results are written into caller-owned, preallocated arrays. The engine
  allocates nothing inside the loop: no objects, iterators, streams or
  string work.
- Per-position notional (`quantity × price`) is precomputed once per call
  into a reusable scratch array, so the inner loop is one multiply-add per
  position per scenario plus the cap branch.
- The HTTP layer keeps one engine per request thread (`ThreadLocal`), so
  no locking is needed on the calculation path.

This is **low-allocation, not a zero-GC claim**: allocation happens at
portfolio load time and in the JSON layer. The benchmark harness measures
the engine loop directly — on the test machine it allocated 160 bytes
*in total* across 20,000 measured calls (0.01 bytes/call; see
[TESTING_REPORT.md](TESTING_REPORT.md)).

## Run it

Requires JDK 21+ and Maven 3.9+.

```bash
# Tests
mvn test

# Demo (bundled synthetic portfolio, prints the table below)
mvn package -DskipTests
java -jar target/market-risk-jvm-low-latency-1.0.0.jar demo

# HTTP API on port 8080
java -jar target/market-risk-jvm-low-latency-1.0.0.jar
curl http://localhost:8080/risk/demo
curl -X POST http://localhost:8080/risk/calculate \
  -H 'Content-Type: application/json' \
  -d '{"positions":[{"instrument":"SYN-A","quantity":100,"price":50.0,"beta":1.0}],"shocks":[-0.1,0.1]}'

# Benchmark (plain timing harness, not JMH)
java -cp target/classes com.portfolio.risk.core.BenchmarkMain 1000 20000

# Container
docker build -t market-risk-jvm-low-latency .
docker run -p 8080:8080 market-risk-jvm-low-latency
```

## Example output

`java -jar target/market-risk-jvm-low-latency-1.0.0.jar demo`:

```text
Synthetic portfolio: 12 positions
Delta exposure (sum qty*price*beta): 308499.38
Scenario P&L (factor shock -> portfolio P&L):
   -20.0%     -61699.88
   -10.0%     -30849.94
    -5.0%     -15424.97
    +0.0%          0.00
    +5.0%      15424.97
   +10.0%      30849.94
   +20.0%      61699.88
Worst scenario loss: 61699.88
```

`GET /risk/demo` returns the same numbers as JSON.

## How this differs from the Python projects in this portfolio

The other `market-risk-*` projects are Python and focus on risk
methodology (VaR/ES backtesting, SPAN-style margin, P&L attribution,
streaming limits). This project is about the **runtime**: the same style
of scenario calculation implemented allocation-consciously on the JVM,
with measured latency percentiles and measured allocation, behind a
Spring Boot API with a container image and a Kubernetes manifest example
([`k8s/deployment.yaml`](k8s/deployment.yaml), demonstration only).

## Limitations

- Single-factor beta model with a ±50% move cap — deliberately simple and
  explainable, not a production risk model (no vol surface, no
  correlations, no liquidity or gap adjustments).
- The benchmark is a plain timing harness (single thread, no fork
  isolation); JMH would give more rigorous numbers.
- `RiskEngine` instances are not thread-safe by design; the API layer
  confines one engine per thread.
- Synthetic data only; prices and betas are invented for demonstration.
