# market-risk-span-margin

> **Disclaimer: Educational SPAN-inspired model. NOT official CME SPAN, NOT a licensed SPAN implementation, NOT for live margining, trading, or regulatory use.**

## What it calculates
Synthetic exchange-style SPAN-inspired initial-margin-style estimate with portfolio netting, stress ladders, and breach flags. One-line purpose: Synthetic exchange-style SPAN-inspired margin calculator with portfolio netting, stress ladders, and clear English methodology notes for interview demos.

## How it differs
- vs `market-risk-var-es`: that project is one-day VaR/ES + backtests. This project is margin / SPAN-inspired risk arrays + offsets, not VaR/ES backtests.
- vs `market-risk-streaming-lake`: no Kafka/lakehouse, no streaming.
- vs `market-risk-pnl-attribution`: no P&L explain / factor split. This is margin only.

## Methodology
1. **Risk array:** For each instrument, 7 price-scan points (-100% to +100% of price scan range) x 3 vol shifts (-1, 0, +1 vol scan). PnL approx = qty * (delta*dP + 0.5*gamma*dP^2 + vega*vol_shift).
2. **Scan margin:** worst loss in the risk array, floored at 0.
3. **Intra-commodity spread credit (simplified):** if same commodity has long and short scan margin, credit 20% of smaller side.
4. **Inter-commodity offset (simplified):** 10% of second-largest commodity total.
5. **Portfolio margin:** gross - intra - inter, floored at 0.
6. **Stress:** uniform -15%, -10%, +10%, +15% price shocks via delta-gamma approx. Breach if stress PnL < -portfolio margin.

## Sample data
`data/instruments.csv` (5 synthetic instruments: CL_F, NG_F, ES_C, ES_P, GC_F) and `data/positions.csv` (long/short mix to show netting). Fully synthetic, no real market data.

## Install / Run / Test
```bash
cd market-risk-span-margin
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python -m span_margin --data data
python -m pytest -q
ruff check src tests
```

## Example output
Run the CLI to see exact numbers for the synthetic portfolio (see TESTING_REPORT.md for the captured run). Example shape:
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

## Layout
```
market-risk-span-margin/
  src/span_margin/ (core.py, cli.py)
  data/ (instruments.csv, positions.csv)
  tests/ (test_core.py)
  pyproject.toml, README.md
```

## Limitations
- Delta-gamma-vega approximation, not full repricing.
- Fixed simplified credits/offsets (20%/10%) are educational, not exchange-calibrated.
- No options expiry, no correlation matrix, no liquidity / concentration add-ons, no short-option minimum.
- Deterministic synthetic data only.
