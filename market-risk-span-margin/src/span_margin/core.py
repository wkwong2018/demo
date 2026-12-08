"""Core deterministic SPAN-inspired calculations. Educational only, not CME SPAN."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Instrument:
    symbol: str
    underlying: str
    commodity: str
    price: float
    price_scan: float
    vol_scan: float
    delta: float
    gamma: float
    vega: float

@dataclass
class Position:
    symbol: str
    quantity: float

@dataclass
class RiskResult:
    symbol: str
    commodity: str
    quantity: float
    price: float
    worst_loss: float
    scan_margin: float
    risk_array: list = field(default_factory=list)

@dataclass
class PortfolioResult:
    per_instrument: list
    gross_margin: float
    intra_credit: float
    inter_offset: float
    portfolio_margin: float
    stress: dict
    breaches: list

def load_portfolio(data_dir):
    data_dir = Path(data_dir)
    instruments = {}
    with open(data_dir / "instruments.csv", newline="") as f:
        for r in csv.DictReader(f):
            instruments[r["symbol"]] = Instrument(r["symbol"], r["underlying"], r["commodity"], float(r["price"]), float(r["price_scan"]), float(r["vol_scan"]), float(r["delta"]), float(r["gamma"]), float(r["vega"]))
    positions = []
    with open(data_dir / "positions.csv", newline="") as f:
        for r in csv.DictReader(f):
            positions.append(Position(r["symbol"], float(r["quantity"])))
    return instruments, positions

def risk_array_for(inst, qty):
    out = []
    for pp in [-1.0, -0.67, -0.33, 0.0, 0.33, 0.67, 1.0]:
        for vs in (-1.0, 0.0, 1.0):
            d_price = inst.price * inst.price_scan * pp
            pnl = qty * (inst.delta * d_price + 0.5 * inst.gamma * d_price * d_price + inst.vega * vs * inst.vol_scan)
            out.append({"price_shift_frac": round(pp * inst.price_scan, 4), "vol_shift": vs * inst.vol_scan, "pnl": round(pnl, 2)})
    return out

def worst_loss(arr):
    return -min(x["pnl"] for x in arr) if arr else 0.0

def calculate_portfolio_margin(instruments, positions, stress_shocks=None):
    per = []
    for pos in positions:
        inst = instruments[pos.symbol]
        arr = risk_array_for(inst, pos.quantity)
        wl = worst_loss(arr)
        per.append(RiskResult(inst.symbol, inst.commodity, pos.quantity, inst.price, round(max(wl, 0.0), 2), round(max(wl, 0.0), 2), arr))
    gross = round(sum(x.scan_margin for x in per), 2)
    intra = 0.0
    by_comm = {}
    for x in per:
        by_comm.setdefault(x.commodity, []).append(x)
    for items in by_comm.values():
        longs = sum(i.scan_margin for i in items if i.quantity > 0)
        shorts = sum(i.scan_margin for i in items if i.quantity < 0)
        if longs > 0 and shorts > 0:
            intra += 0.20 * min(longs, shorts)
    intra = round(intra, 2)
    totals = sorted([sum(i.scan_margin for i in v) for v in by_comm.values()], reverse=True)
    inter = round(0.10 * totals[1], 2) if len(totals) >= 2 else 0.0
    portfolio_margin = round(max(gross - intra - inter, 0.0), 2)
    stress = {}
    shocks = stress_shocks or {"-15% price": -0.15, "-10% price": -0.10, "+10% price": 0.10, "+15% price": 0.15}
    breaches = []
    for name, shock in shocks.items():
        pnl = 0.0
        for pos in positions:
            inst = instruments[pos.symbol]
            d = inst.price * shock
            pnl += pos.quantity * (inst.delta * d + 0.5 * inst.gamma * d * d)
        pnl = round(pnl, 2)
        stress[name] = pnl
        if pnl < -portfolio_margin:
            breaches.append(name)
    return PortfolioResult(per, gross, intra, inter, portfolio_margin, stress, breaches)

def to_dict(result):
    return {"per_instrument": [{"symbol": x.symbol, "commodity": x.commodity, "quantity": x.quantity, "price": x.price, "worst_loss": x.worst_loss, "scan_margin": x.scan_margin} for x in result.per_instrument], "gross_margin": result.gross_margin, "intra_commodity_credit": result.intra_credit, "inter_commodity_offset": result.inter_offset, "portfolio_margin": result.portfolio_margin, "stress_pnl": result.stress, "breaches": result.breaches}
