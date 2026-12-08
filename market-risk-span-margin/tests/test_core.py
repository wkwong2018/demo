from pathlib import Path

from span_margin.core import calculate_portfolio_margin, load_portfolio, risk_array_for

DATA = Path(__file__).resolve().parents[1] / "data"

def test_load():
    inst, pos = load_portfolio(DATA)
    assert len(inst) == 5 and len(pos) == 5

def test_risk_array_length():
    inst, _ = load_portfolio(DATA)
    assert len(risk_array_for(inst["CL_F"], 1)) == 21

def test_zero_position_zero_loss():
    inst, _ = load_portfolio(DATA)
    assert min(x["pnl"] for x in risk_array_for(inst["CL_F"], 0)) == 0

def test_portfolio_margin_nonnegative():
    inst, pos = load_portfolio(DATA)
    r = calculate_portfolio_margin(inst, pos)
    assert r.portfolio_margin >= 0
    assert r.portfolio_margin <= r.gross_margin

def test_intra_credit_applies():
    inst, pos = load_portfolio(DATA)
    r = calculate_portfolio_margin(inst, pos)
    assert r.intra_credit >= 0

def test_stress_keys():
    inst, pos = load_portfolio(DATA)
    r = calculate_portfolio_margin(inst, pos)
    assert set(r.stress) == {"-15% price", "-10% price", "+10% price", "+15% price"}

def test_breach_is_subset_of_stress():
    inst, pos = load_portfolio(DATA)
    r = calculate_portfolio_margin(inst, pos)
    assert set(r.breaches) <= set(r.stress)

def test_deterministic():
    inst, pos = load_portfolio(DATA)
    a = calculate_portfolio_margin(inst, pos)
    b = calculate_portfolio_margin(inst, pos)
    assert a.portfolio_margin == b.portfolio_margin
