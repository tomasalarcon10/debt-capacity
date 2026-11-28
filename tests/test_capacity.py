import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import model as Mo  # noqa: E402

M = json.load(open(ROOT / "outputs" / "metrics.json"))
MOD = [r for r in M["companies"] if r["status"] == "modelled"]


def co(r):
    return {k: r[k] for k in ("ebitda", "ebit", "capex", "tax")}


def holds(r, pkg, d, base_rate):
    """Brute-force check: is debt d allowed? Uses the synthetic rating that d itself produces."""
    rating, rate, cov = Mo.synthetic_rating(r["ebit"], d, base_rate)
    k = Mo.RANK[rating]
    if pkg["floor"] and k < Mo.RANK[pkg["floor"]]:
        return False
    cfads = r["ebitda"] - r["capex"] - r["tax"] * max(r["ebit"], 0)
    ok = True
    if pkg["max_leverage"] is not None:
        ok &= d <= pkg["max_leverage"] * r["ebitda"] * (1 + 1e-12)
    if pkg["min_icr"] is not None:
        ok &= r["ebitda"] / (d * rate) >= pkg["min_icr"] * (1 - 1e-12)
    if pkg["min_dscr"] is not None:
        ok &= cfads / (d * (rate + 1 / Mo.AMORT_YEARS)) >= pkg["min_dscr"] * (1 - 1e-12)
    return ok


def test_universe():
    assert len(M["companies"]) == 85 and len(MOD) == 57
    assert all(r["reason"] for r in M["companies"] if r["status"] == "excluded")


def test_ratings_table_is_damodaran_jan_2026():
    t = M["ratings_table"]
    assert len(t) == 15 and t[0]["rating"] == "D2/D" and t[-1]["rating"] == "Aaa/AAA"
    assert [b["hi"] for b in t[:-1]] == [b["lo"] for b in t[1:]]          # contiguous bands
    assert [b["spread"] for b in t] == sorted([b["spread"] for b in t], reverse=True)
    assert next(b for b in t if b["rating"] == "Baa2/BBB")["spread"] == 0.0111


@pytest.mark.parametrize("r", MOD, ids=lambda r: r["ticker"])
def test_capacity_is_feasible_and_maximal(r):
    for pk, p in Mo.PACKAGES.items():
        cap = r["packages"][pk]["capacity"]
        if cap == 0:
            assert not holds(r, p, r["ebitda"] * 0.01, r["base_rate"])
            continue
        # synthetic rating at the capacity is at least as good as the rating reported
        assert holds(r, p, cap * (1 - 1e-9), r["base_rate"])
        # nothing above it works: scan a fine grid up to 3x the capacity
        for f in [1.0005, 1.002, 1.01, 1.05, 1.1, 1.25, 1.5, 2.0, 3.0]:
            assert not holds(r, p, cap * f, r["base_rate"]), (pk, f)


@pytest.mark.parametrize("r", MOD, ids=lambda r: r["ticker"])
def test_monotone_in_shocks(r):
    for pk in Mo.PACKAGES:
        e = list(r["packages"][pk]["sens_ebitda"].values())
        assert e == sorted(e)                       # more EBITDA, more capacity
        s = list(r["packages"][pk]["sens_rate"].values())
        assert s == sorted(s, reverse=True)         # higher rates, less capacity
        assert r["packages"][pk]["headroom"] == pytest.approx(r["packages"][pk]["capacity"] - r["debt"])


def test_hand_example():
    c = {"ebitda": 100.0, "ebit": 80.0, "capex": 20.0, "tax": 0.25}
    base = 0.05
    p = {"max_leverage": 3.0, "min_icr": None, "min_dscr": None, "floor": None}
    d, rating, bind, rate = Mo.capacity(c, p, base)
    assert d == pytest.approx(300.0) and bind == "debt / EBITDA"
    # at 300 of debt, EBIT/interest = 80 / (300 x rate); rating must be consistent with its own rate
    rt = base + next(b for b in Mo.RAT if b["rating"] == rating)["spread"]
    band = next(b for b in Mo.RAT if b["rating"] == rating)
    assert band["lo"] <= 80 / (300 * rt) < band["hi"]
    ig = Mo.capacity(c, {"max_leverage": None, "min_icr": None, "min_dscr": None, "floor": "Baa2/BBB"}, base)
    assert ig[0] == pytest.approx(80 / (2.5 * (base + 0.0111))) and ig[2] == "rating floor"


def test_current_rating_consistent():
    for r in MOD:
        cur = r["current"]
        b = next(x for x in Mo.RAT if x["rating"] == cur["rating"])
        if cur["ebit_cover"] is not None and b["rating"] != "D2/D":
            assert cur["ebit_cover"] >= b["lo"]


def test_excel_files():
    assert len(list((ROOT / "excel").glob("DebtCapacity_*.xlsx"))) == 86
