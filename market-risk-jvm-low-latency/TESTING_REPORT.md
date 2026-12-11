# Testing Report — market-risk-jvm-low-latency

## Environment

| Item | Value |
|---|---|
| OS | Ubuntu 24.04.5 LTS (Linux VM, x86_64) |
| Java | Eclipse Temurin JDK 21.0.13.1+2 (OpenJDK 64-Bit Server VM) |
| Build tool | Apache Maven 3.9.9 |
| Framework | Spring Boot 3.3.5 (spring-boot-starter-web, starter-test) |
| Test framework | JUnit 5 (via spring-boot-starter-test) |

Note: the build sandbox blocks direct TCP from Java processes, so Maven
dependencies were resolved from Maven Central into a pre-populated local
repository before running Maven offline. The project itself needs no
special setup: on a normal network, plain `mvn test` works.

## Approach

Core behaviour was specified test-first against hand-computed values
(two-position portfolio, cap behaviour, empty portfolio) before the API
layer was added; API tests then pin the HTTP contract to the same numbers.

## Commands and results

### Unit + API tests

```bash
mvn test
```

Result: **14 tests run, 0 failures, 0 errors, 0 skipped** — BUILD SUCCESS.

| Test class | Tests | Covers |
|---|---|---|
| `RiskEngineTest` | 8 | Hand-computed two-position P&L/worst loss/delta; ±50% move cap; empty portfolio; zero shock; worst-loss floor at 0; engine reuse across portfolio sizes; argument validation; hot-loop allocation bound (< 128 bytes/call after warmup, measured with `ThreadMXBean`) |
| `PortfolioLoaderTest` | 2 | CSV parsing into primitive arrays; malformed row rejection |
| `RiskControllerTest` | 4 | `GET /risk/demo`; `POST /risk/calculate` vs hand calculation; negative price → 400; default shocks when omitted |

### Demo run vs README

```bash
mvn package -DskipTests
java -jar target/market-risk-jvm-low-latency-1.0.0.jar demo
```

Output matches the README example exactly:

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

### HTTP API smoke test (live server + curl)

- `GET /risk/demo` → 200, `positionCount: 12`, `worstLoss: 61699.875`,
  `deltaExposure: 308499.375` (same figures as the CLI demo).
- `POST /risk/calculate` with the two-position test portfolio →
  `scenarioPnl: [-450.0, 450.0]`, `worstLoss: 450.0`,
  `deltaExposure: 4500.0`, matching the hand calculation.

### Benchmark

```bash
java -cp target/classes com.portfolio.risk.core.BenchmarkMain 1000 20000
java -cp target/classes com.portfolio.risk.core.BenchmarkMain 100 20000
```

Measured on the VM above (7 scenarios per call, 4,000 warmup calls):

| Positions | p50 | p95 | p99 | max | Allocation |
|---|---|---|---|---|---|
| 100 | 841 ns | 862 ns | 1,142 ns | 63,355 ns | 160 bytes total / 20,000 calls (0.01 B/call) |
| 1,000 | 8,893 ns | 8,963 ns | 18,508 ns | 642,402 ns | 160 bytes total / 20,000 calls (0.01 B/call) |

The 160 bytes is a one-off (scratch growth / measurement overhead), not
per-call allocation; the JUnit allocation test asserts < 128 bytes/call
average to stay robust across machines. No zero-GC claim is made for the
application as a whole — JSON handling and Spring allocate normally;
only the engine loop is allocation-free by construction and measurement.

## Lint / format

No separate linter is configured. Code follows standard Java formatting
conventions; the build compiles with no warnings treated as errors.
(JUnit/Mockito dynamic-agent warnings on JDK 21 are test-runtime noise,
not project warnings.)

## Edge cases covered

- Empty portfolio → all-zero P&L, worst loss 0, delta 0.
- Single position; short positions (negative quantity).
- Extreme shocks with beta 2.0 → move capped at ±50%.
- All-gain scenario set → worst loss floored at 0.
- Engine reuse: larger portfolio followed by smaller one (no stale scratch).
- Mismatched array lengths and undersized output array → `IllegalArgumentException`.
- API: negative price / non-finite numbers → HTTP 400; missing shocks → default grid.
- CSV: blank lines skipped; wrong column count → `IOException`.

## Known limitations

- Benchmark is a plain harness, not JMH: single-threaded, no fork
  isolation, JIT state depends on warmup. Latency figures are indicative
  for this VM, not portable guarantees.
- Single-factor model; the ±50% cap is a modelling choice, documented in
  the README, not calibrated to any real portfolio.
- Docker image build was not executed in the sandbox (no Docker daemon);
  the Dockerfile follows the standard Maven multi-stage pattern and the
  jar it packages is the one tested above. **未確認** in a live Docker
  environment.
- The Kubernetes manifest is an example only and was not applied anywhere.
