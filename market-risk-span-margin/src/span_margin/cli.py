"""CLI for SPAN-inspired margin calculator."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .core import calculate_portfolio_margin, load_portfolio, to_dict


def main(argv=None):
    p = argparse.ArgumentParser(description="SPAN-inspired educational margin calculator")
    p.add_argument("--data", default="data")
    p.add_argument("--output", default=None)
    args = p.parse_args(argv)
    instruments, positions = load_portfolio(args.data)
    result = calculate_portfolio_margin(instruments, positions)
    d = to_dict(result)
    print("SPAN-inspired Margin Report (Educational, NOT official CME SPAN)")
    print(f"Gross margin: {d['gross_margin']:.2f}")
    print(f"Intra-commodity credit: -{d['intra_commodity_credit']:.2f}")
    print(f"Inter-commodity offset: -{d['inter_commodity_offset']:.2f}")
    print(f"Portfolio margin: {d['portfolio_margin']:.2f}")
    print("Per-instrument:")
    for r in d["per_instrument"]:
        print(f"  {r['symbol']} qty={r['quantity']:.0f} price={r['price']:.2f} worst_loss={r['worst_loss']:.2f} scan_margin={r['scan_margin']:.2f}")
    print("Stress PnL:")
    for k, v in d["stress_pnl"].items():
        flag = " BREACH" if k in d["breaches"] else ""
        print(f"  {k}: {v:.2f}{flag}")
    print(f"Breaches: {d['breaches'] or 'None'}")
    if args.output:
        Path(args.output).write_text(json.dumps(d, indent=2))
        print(f"Wrote {args.output}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
