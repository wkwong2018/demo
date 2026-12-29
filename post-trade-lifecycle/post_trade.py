"""Synthetic post-trade lifecycle: confirmation, allocation, clearing,
settlement and break reporting. Standard library only; all data synthetic.
Amounts are Decimal throughout.
"""
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
STATUSES = ("captured", "confirmed", "allocated", "cleared",
            "settled", "failed")


@dataclass
class Trade:
    trade_id: str
    symbol: str
    side: str                       # "buy" or "sell"
    quantity: int
    price: Decimal
    trade_date: date
    allocation_ratios: dict         # account -> Decimal ratio
    settle_fail_reason: str = ""    # synthetic failure injection


@dataclass
class Confirmation:
    trade_id: str
    status: str = "captured"
    history: list = field(default_factory=lambda: ["captured"])

    def advance(self, status):
        assert status in STATUSES
        self.status = status
        self.history.append(status)


@dataclass
class Allocation:
    trade_id: str
    account: str
    quantity: int
    cash: Decimal                   # unsigned consideration


@dataclass
class ClearingEntry:
    account: str
    symbol: str
    securities: int                 # + receive, - deliver
    cash: Decimal                   # + receive, - pay


@dataclass
class Break:
    trade_id: str
    kind: str
    reason: str


@dataclass
class Settlement:
    trade_id: str
    scheduled_date: date            # T+1
    status: str                     # "settled" or "failed"
    reason: str = ""


def next_business_day(d):
    d += timedelta(days=1)
    while d.weekday() >= 5:         # skip Sat/Sun
        d += timedelta(days=1)
    return d


def allocate(trade):
    """Split quantity by ratio (largest-remainder) so parts sum exactly
    to the trade quantity. Returns (allocations, break_or_None)."""
    total_ratio = sum(trade.allocation_ratios.values(), Decimal("0"))
    # Tolerance only absorbs repeating-decimal ratios such as thirds;
    # a genuine shortfall (e.g. 0.9) is still a break.
    if abs(total_ratio - Decimal("1")) > Decimal("0.000000001"):
        return [], Break(trade.trade_id, "allocation_mismatch",
                         f"allocation ratios sum to {total_ratio}, not 1; "
                         f"{trade.quantity} units left unallocated")
    raw = {a: Decimal(trade.quantity) * r
           for a, r in trade.allocation_ratios.items()}
    base = {a: int(v) for a, v in raw.items()}          # floor
    remainder = trade.quantity - sum(base.values())
    by_fraction = sorted(raw, key=lambda a: raw[a] - base[a],
                         reverse=True)
    for account in by_fraction[:remainder]:
        base[account] += 1
    allocations = []
    for account in sorted(base):
        qty = base[account]
        cash = (Decimal(qty) * trade.price).quantize(
            CENT, rounding=ROUND_HALF_UP)
        allocations.append(Allocation(trade.trade_id, account, qty, cash))
    assert sum(a.quantity for a in allocations) == trade.quantity
    return allocations, None


def clearing_entries(trade, allocations):
    """Buy: receive securities, pay cash. Sell: the reverse."""
    sign = 1 if trade.side == "buy" else -1
    return [ClearingEntry(a.account, trade.symbol,
                          sign * a.quantity, -sign * a.cash)
            for a in allocations]


def process(trades):
    """Run every trade through the lifecycle. Breaks are collected and
    reported, never silently skipped."""
    confirmations, allocations, clearing, settlements, breaks = \
        [], [], [], [], []
    for trade in trades:
        conf = Confirmation(trade.trade_id)
        confirmations.append(conf)
        conf.advance("confirmed")
        allocs, brk = allocate(trade)
        if brk is not None:
            breaks.append(brk)
            conf.advance("failed")
            continue
        allocations.extend(allocs)
        conf.advance("allocated")
        clearing.extend(clearing_entries(trade, allocs))
        conf.advance("cleared")
        due = next_business_day(trade.trade_date)       # T+1
        if trade.settle_fail_reason:
            settlements.append(Settlement(trade.trade_id, due, "failed",
                                          trade.settle_fail_reason))
            breaks.append(Break(trade.trade_id, "settlement_failure",
                                trade.settle_fail_reason))
            conf.advance("failed")
        else:
            settlements.append(Settlement(trade.trade_id, due, "settled"))
            conf.advance("settled")
    return {"trades": trades, "confirmations": confirmations,
            "allocations": allocations, "clearing": clearing,
            "settlements": settlements, "breaks": breaks}


def report(result):
    lines = ["POST-TRADE LIFECYCLE REPORT (synthetic data)", ""]
    lines.append("TRADES")
    for t in result["trades"]:
        lines.append(f"  {t.trade_id} {t.side.upper()} {t.quantity} "
                     f"{t.symbol} @ {t.price} on {t.trade_date}")
    lines.append("\nCONFIRMATIONS")
    for c in result["confirmations"]:
        lines.append(f"  {c.trade_id}: {' -> '.join(c.history)}")
    lines.append("\nALLOCATIONS")
    for a in result["allocations"]:
        lines.append(f"  {a.trade_id} -> {a.account}: {a.quantity} units, "
                     f"cash {a.cash}")
    lines.append("\nCLEARING (per account: + receive / - pay or deliver)")
    totals = {}
    for e in result["clearing"]:
        key = (e.account, e.symbol)
        sec, cash = totals.get(key, (0, Decimal("0")))
        totals[key] = (sec + e.securities, cash + e.cash)
    for (account, symbol), (sec, cash) in sorted(totals.items()):
        lines.append(f"  {account} {symbol}: securities {sec:+d}, "
                     f"cash {cash:+}")
    lines.append("\nSETTLEMENT (T+1)")
    for s in result["settlements"]:
        extra = f" - {s.reason}" if s.reason else ""
        lines.append(f"  {s.trade_id}: due {s.scheduled_date}, "
                     f"{s.status}{extra}")
    lines.append("\nBREAKS")
    if result["breaks"]:
        for b in result["breaks"]:
            lines.append(f"  {b.trade_id} [{b.kind}] {b.reason}")
    else:
        lines.append("  none")
    return "\n".join(lines)
