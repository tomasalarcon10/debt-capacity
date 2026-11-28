"""Debt capacity: how much debt can each company carry without breaking typical covenants? (outputs/metrics.json)

For every operating company with statements, and for three covenant packages, the maximum total debt such that
- debt / EBITDA stays at or below the package's leverage limit,
- EBITDA / interest stays at or above its interest-cover minimum,
- cash flow available for debt service / (interest + straight-line amortisation) stays at or above its DSCR minimum,
- the synthetic rating stays at or above its rating floor,
where the interest rate itself depends on the debt: risk-free + country risk premium + the Damodaran default spread for
the synthetic rating implied by EBIT / interest (large non-financial firms table, January 2026).

Because the rate steps with the rating, the solution is exact in closed form: within each rating bracket the rate is
constant, so each constraint gives a ceiling; the capacity is the largest ceiling that still lands inside its bracket.
Banks and insurers are excluded: their debt is funding for the balance sheet, not acquisition or corporate debt
that EBITDA repays.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SIB = ROOT.parent
INF = float("inf")
AMORT_YEARS = 7
PACKAGES = {
    "bank_loan": {"label": "Senior bank loan", "max_leverage": 3.0, "min_icr": 3.5, "min_dscr": 1.25, "floor": None,
                  "note": "Maintenance covenants typical of a senior bank or middle-market loan: leverage 2.0-3.0x, "
                          "interest cover around 3.5x, debt service cover 1.25x."},
    "leveraged_loan": {"label": "Leveraged loan (cov-lite)", "max_leverage": 5.0, "min_icr": 2.0, "min_dscr": None,
                       "floor": None,
                       "note": "Buyout-style financing: a single leverage test at 5.0x plus the 2.0x interest cover "
                               "I use as the serviceability test in my LBO project."},
    "investment_grade": {"label": "Keep an investment-grade rating", "max_leverage": None, "min_icr": None,
                         "min_dscr": None, "floor": "Baa2/BBB",
                         "note": "No maintenance covenants; the limit is the debt at which the synthetic rating would "
                                 "fall below BBB."},
}


def ratings():
    rows = []
    for r in csv.DictReader(open(ROOT / "data" / "damodaran_ratings_large.csv")):
        rows.append({"lo": float(r["coverage_from"]), "hi": float(r["coverage_to"]), "rating": r["rating"],
                     "spread": float(r["spread"])})
    return rows  # ordered from worst (D) to best (AAA)


RAT = ratings()
RANK = {r["rating"]: i for i, r in enumerate(RAT)}


def capacity(c, pkg, base_rate, ebitda_shock=0.0, rate_shock=0.0):
    """Closed-form maximum debt. Returns (debt, bracket, binding constraint, rate)."""
    ebitda = c["ebitda"] * (1 + ebitda_shock)
    ebit = c["ebit"] + c["ebitda"] * ebitda_shock          # the shock hits operating profit one for one
    cfads = ebitda - c["capex"] - c["tax"] * max(ebit, 0.0)
    best = (0.0, None, "no feasible debt", None)
    if ebit <= 0:
        return best
    floor = RANK[pkg["floor"]] if pkg["floor"] else 0
    for k, b in enumerate(RAT):
        if k < floor or b["lo"] <= 0:
            continue
        r = base_rate + b["spread"] + rate_shock
        caps = {"rate step": ebit / (b["lo"] * r)}
        if pkg["max_leverage"] is not None:
            caps["debt / EBITDA"] = pkg["max_leverage"] * ebitda
        if pkg["min_icr"] is not None:
            caps["interest cover"] = ebitda / (pkg["min_icr"] * r)
        if pkg["min_dscr"] is not None:
            caps["debt service cover"] = max(cfads, 0.0) / (pkg["min_dscr"] * (r + 1 / AMORT_YEARS))
        bind = min(caps, key=caps.get)
        d = caps[bind]
        lower = ebit / (b["hi"] * r)                         # coverage must stay below the next bracket
        if d > lower and d > 0 and d >= best[0]:  # ties go to the better rating (later in the loop)
            if bind == "rate step" and k == floor and pkg["floor"]:
                bind = "rating floor"
            best = (d, b["rating"], bind, r)
    return best


def synthetic_rating(ebit, debt, base_rate):
    """Best rating whose own rate gives a coverage inside its bracket (from AAA down)."""
    if debt <= 0:
        return RAT[-1]["rating"], base_rate + RAT[-1]["spread"], INF
    for b in reversed(RAT):
        r = base_rate + b["spread"]
        cov = ebit / (debt * r)
        if cov >= b["lo"]:
            return b["rating"], r, cov
    b = RAT[0]
    return b["rating"], base_rate + b["spread"], ebit / (debt * (base_rate + b["spread"]))


def run():
    inp = json.load(open(SIB / "lbo-model/data/inputs.json", encoding="utf-8"))
    lbo = {r["ticker"]: r for r in json.load(open(SIB / "lbo-model/outputs/metrics.json"))["companies"]}
    rf = inp["risk_free_rate"]
    out = []
    for c in inp["companies"]:
        base = {k: c[k] for k in ("ticker", "name", "country", "peer_group", "layout")}
        L = lbo[c["ticker"]]
        if L["status"] != "modelled":
            reason = ("Bank or insurer: its debt is balance-sheet funding, not corporate debt that EBITDA repays, so "
                      "an EBITDA-based debt capacity does not apply." if c["layout"] == "financial" else L["reason"])
            out.append({**base, "status": "excluded", "reason": reason})
            continue
        fx = c["fx_per_usd"]
        ebit = c["ebit"][-1]
        ebitda = ebit + c["da"][-1]
        d = L["drivers"]
        co = {"ebitda": ebitda, "ebit": ebit, "capex": abs(c["capex"][-1]), "tax": d["tax"]}
        base_rate = rf + c["crp"]
        cur_rating, cur_rate, cur_cov = synthetic_rating(ebit, c["debt"], base_rate)
        res = {}
        for pk, p in PACKAGES.items():
            debt, rating, bind, r = capacity(co, p, base_rate)
            res[pk] = {"capacity": debt, "capacity_usd_bn": debt / fx / 1e9, "rating": rating, "binding": bind,
                       "rate": r, "headroom": debt - c["debt"], "leverage": debt / ebitda,
                       "usage": c["debt"] / debt if debt else None,
                       "sens_ebitda": {f"{s:+.0%}": capacity(co, p, base_rate, ebitda_shock=s)[0]
                                       for s in (-0.4, -0.3, -0.2, -0.1, 0.0, 0.1)},
                       "sens_rate": {f"{s * 1e4:+.0f}bp": capacity(co, p, base_rate, rate_shock=s)[0]
                                     for s in (-0.01, 0.0, 0.01, 0.02, 0.03)}}
        cfads = ebitda - co["capex"] - co["tax"] * ebit
        out.append({**base, "status": "modelled", "currency": c["currency"], "fx_per_usd": fx, "fy": c["fy"][-1],
                    "ebitda": ebitda, "ebit": ebit, "capex": co["capex"], "tax": co["tax"], "cfads": cfads,
                    "debt": c["debt"], "cash": c["cash"], "crp": c["crp"], "base_rate": base_rate,
                    "da_note": c.get("da_note"),
                    "current": {"leverage": c["debt"] / ebitda, "rating": cur_rating, "rate": cur_rate,
                                "ebit_cover": cur_cov if c["debt"] else None,
                                "ebitda_cover": ebitda / (c["debt"] * cur_rate) if c["debt"] else None},
                    "packages": res})
    mod = [r for r in out if r["status"] == "modelled"]
    summary = {"companies": len(out), "modelled": len(mod), "excluded": len(out) - len(mod),
               "over_capacity": {pk: [r["ticker"] for r in mod if r["packages"][pk]["headroom"] < 0] for pk in PACKAGES},
               "binding": {pk: {b: sum(r["packages"][pk]["binding"] == b for r in mod)
                                for b in sorted({r["packages"][pk]["binding"] for r in mod})} for pk in PACKAGES},
               "total_headroom_usd_bn": {pk: sum(max(r["packages"][pk]["headroom"], 0) / r["fx_per_usd"] for r in mod) / 1e9
                                         for pk in PACKAGES},
               "current_ratings": {b["rating"]: sum(r["current"]["rating"] == b["rating"] for r in mod) for b in RAT[::-1]},
               "featured": FEATURED}
    res = {"as_of": inp["as_of"], "risk_free_rate": rf, "risk_free_source": inp["risk_free_source"],
           "ratings_table": RAT, "ratings_source": "Damodaran Online, ratings.html, large non-financial firms, January 2026",
           "amort_years": AMORT_YEARS, "packages": PACKAGES, "summary": summary, "companies": out}
    (ROOT / "outputs").mkdir(exist_ok=True)
    json.dump(res, open(ROOT / "outputs" / "metrics.json", "w", encoding="utf-8"), indent=1, allow_nan=False)
    return res


FEATURED = "KO"

if __name__ == "__main__":
    r = run()
    print(json.dumps(r["summary"], indent=1)[:2500])
