# TESTING_REPORT.md

## Environment
- OS: Linux (sandbox, container)
- Python: 3.9.25 (sandbox). Project targets Python 3.10+ in pyproject.toml; code uses only 3.9-compatible syntax, so it runs here. On a local machine with Python 3.12, install with `pip install -e ".[dev]"` as in README.
- Installed packages (relevant): pytest 8.3.2, setuptools 53.0.0 (system), pluggy 1.5.0, anyio 4.4.0
- No network in sandbox, so `pip install -e ".[dev]"` from PyPI failed (no internet). Tests were run with `PYTHONPATH=src` instead, which is equivalent for this dependency-free package.
- Ruff: NOT available in sandbox (no internet to install, `No module named ruff`). Lint result is therefore NOT verified in this environment. `python -m compileall` passed as a syntax check substitute. Ruff must be re-run in CI / locally.

## Exact commands run
```bash
cd market-risk-span-margin
PYTHONPATH=src python -m pytest -v
PYTHONPATH=src python -m span_margin --data data
PYTHONPATH=src python -m compileall -q src tests
```

## pytest output summary
- 8 passed, 0 failed
- Tests: test_load, test_risk_array_length, test_zero_position_zero_loss, test_portfolio_margin_nonnegative, test_intra_credit_applies, test_stress_keys, test_breach_is_subset_of_stress, test_deterministic

## Lint result
- ruff: NOT RUN in sandbox (not installed, no network). See above.
- compileall: passed (exit 0), no syntax errors.

## Output of the default demo run, compared with README example output
Captured demo run:
```
SPAN-inspired Margin Report (Educational, NOT official CME SPAN)
Gross margin: 2305.48
Intra-commodity credit: -138.72
Inter-commodity offset: -63.60
Portfolio margin: 2103.16
Per-instrument:
  CL_F qty=10 price=78.50 worst_loss=78.50 scan_margin=78.50
  NG_F qty=-8 price=2.85 worst_loss=2.74 scan_margin=2.74
  ES_C qty=5 price=5420.00 worst_loss=690.87 scan_margin=690.87
  ES_P qty=-3 price=5420.00 worst_loss=897.37 scan_margin=897.37
  GC_F qty=4 price=2650.00 worst_loss=636.00 scan_margin=636.00
Stress PnL:
  -15% price: -4046.18 BREACH
  -10% price: -2917.77 BREACH
  +10% price: 3799.07
  +15% price: 6029.08
Breaches: ['-15% price', '-10% price']
```
Comparison: MATCHES the example output in README.md exactly (README was updated to these captured numbers).

## Edge cases tested
- Zero quantity: risk array PnL all 0, worst loss 0 (unit test).
- Empty portfolio: gross 0, portfolio margin 0, stress all 0, no breaches (manual check).
- Single-instrument portfolio: no inter-commodity offset, intra credit 0 (manual check, CL_F alone: margin 78.50, breach on -15%).
- Long/short same commodity: intra credit applies (Energy and Equity mixes in default portfolio).
- Determinism: two identical runs give identical portfolio margin.

## Known limitations and anything not tested
- NOT tested: GitHub Actions workflow (cannot run Actions in sandbox; YAML is path-filtered and mirrors the requested pattern, must be verified on first push/PR to https://github.com/wkwong2018/demo).
- NOT tested: `pip install -e .` / `span-margin` console script on Python 3.10+ (no internet in sandbox, Python 3.9 here). CI uses Python 3.12 and will verify.
- NOT tested: ruff (see above).
- NOT tested: JSON --output file in detail beyond CLI path (CLI supports --output, manual run used default stdout path).
- Model limitations: delta-gamma-vega approx, fixed 20%/10% credits/offsets, no expiry/correlation/liquidity add-ons, synthetic data only, educational not official SPAN.
- No secrets, no network, no employer/client data used.
