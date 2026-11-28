"""Charts (PNG + interactive HTML) and the interactive calculator (dashboard.html)."""
from __future__ import annotations

import json

import plotly.graph_objects as go

import model as Mo

ROOT = Mo.ROOT
CH = ROOT / "outputs" / "charts"
NAVY, GOLD, INK, MUTED, GRID, GREEN, RED = "#1E2761", "#C9A227", "#1F2430", "#5B6475", "#E3E7EE", "#1E7F5C", "#B3412E"
PC = {"bank_loan": NAVY, "leveraged_loan": GOLD, "investment_grade": GREEN}


def layout(fig, title, h=640, w=1150):
    fig.update_layout(title=dict(text=title, font=dict(size=19, color=INK), x=0.02), paper_bgcolor="white",
                      plot_bgcolor="white", font=dict(color=MUTED, family="Calibri, Arial", size=13), height=h, width=w,
                      margin=dict(l=90, r=40, t=100, b=60), legend=dict(orientation="h", y=1.07, x=0))
    fig.update_xaxes(gridcolor=GRID, zerolinecolor="#9AA3B2")
    fig.update_yaxes(gridcolor=GRID, zerolinecolor="#9AA3B2")
    return fig


def save(fig, name):
    CH.mkdir(parents=True, exist_ok=True)
    fig.write_html(CH / f"{name}.html", include_plotlyjs="cdn")
    fig.write_image(CH / f"{name}.png", scale=2)


def dumbbell(M):
    mod = sorted([r for r in M["companies"] if r["status"] == "modelled"],
                 key=lambda r: r["packages"]["leveraged_loan"]["leverage"] - r["current"]["leverage"])
    y = [r["ticker"] for r in mod]
    fig = go.Figure()
    for pk, p in Mo.PACKAGES.items():
        fig.add_trace(go.Scatter(x=[r["packages"][pk]["leverage"] for r in mod], y=y, mode="markers", name=p["label"],
                                 marker=dict(color=PC[pk], size=9, symbol="line-ns-open" if pk == "bank_loan" else "circle")))
    fig.add_trace(go.Scatter(x=[min(r["current"]["leverage"], 8) for r in mod], y=y, mode="markers", name="Debt today",
                             marker=dict(color=RED, size=10, symbol="x")))
    layout(fig, "Debt capacity vs. debt today, x EBITDA (57 companies; today capped at 8x for display)", h=1300, w=1100)
    fig.update_xaxes(title="Debt / EBITDA", range=[-0.2, 8.3])
    fig.update_layout(margin=dict(t=150), legend=dict(y=1.04))
    fig.update_yaxes(tickfont=dict(size=10))
    save(fig, "capacity_vs_today")


def surface(M, r):
    co = {"ebitda": r["ebitda"], "ebit": r["ebit"], "capex": r["capex"], "tax": r["tax"]}
    es = [x / 100 for x in range(-50, 21, 5)]
    rs = [x / 10000 for x in range(-100, 401, 25)]
    fig = go.Figure()
    for pk, cs, op in (("leveraged_loan", [[0, "#B3412E"], [0.5, "#F2E3A9"], [1, "#1E7F5C"]], 1.0), ("bank_loan", "Blues", 0.55)):
        z = [[Mo.capacity(co, Mo.PACKAGES[pk], r["base_rate"], e, s)[0] / 1e9 for e in es] for s in rs]
        fig.add_trace(go.Surface(x=[e * 100 for e in es], y=[s * 1e4 for s in rs], z=z, colorscale=cs, opacity=op,
                                 showscale=pk == "leveraged_loan", name=Mo.PACKAGES[pk]["label"],
                                 colorbar=dict(title=f"{r['currency']} bn") if pk == "leveraged_loan" else None,
                                 hovertemplate=f"{Mo.PACKAGES[pk]['label']}<br>EBITDA shock %{{x:.0f}}%<br>rate shock %{{y:.0f}}bp"
                                               f"<br>capacity %{{z:,.1f}}bn<extra></extra>"))
    layout(fig, f"{r['name']}: debt capacity under an EBITDA shock x a rate shock (leveraged loan, and bank loan below)", h=760)
    fig.update_layout(scene=dict(xaxis_title="EBITDA shock %", yaxis_title="Rate shock (bp)",
                                 zaxis_title=f"Debt capacity ({r['currency']} bn)", camera=dict(eye=dict(x=1.6, y=-1.6, z=0.9))))
    save(fig, "capacity_surface_3d")


def ceilings(M, r):
    co = {"ebitda": r["ebitda"], "ebit": r["ebit"], "capex": r["capex"], "tax": r["tax"]}
    fig = go.Figure()
    labs = list(Mo.PACKAGES)
    tests = ["debt / EBITDA", "interest cover", "debt service cover", "rate step / rating floor"]
    vals = {t: [] for t in tests}
    for pk in labs:
        p = Mo.PACKAGES[pk]
        q = r["packages"][pk]
        rate = q["rate"]
        cfads = r["cfads"]
        vals["debt / EBITDA"].append(p["max_leverage"] * r["ebitda"] / 1e9 if p["max_leverage"] else None)
        vals["interest cover"].append(r["ebitda"] / (p["min_icr"] * rate) / 1e9 if p["min_icr"] else None)
        vals["debt service cover"].append(cfads / (p["min_dscr"] * (rate + 1 / Mo.AMORT_YEARS)) / 1e9 if p["min_dscr"] else None)
        b = next(x for x in Mo.RAT if x["rating"] == q["rating"])
        vals["rate step / rating floor"].append(r["ebit"] / (b["lo"] * rate) / 1e9)
    cols = [NAVY, "#4A5A8C", "#7F8FB8", GOLD]
    for t, col in zip(tests, cols):
        fig.add_trace(go.Bar(x=[Mo.PACKAGES[pk]["label"] for pk in labs], y=vals[t], name=t, marker_color=col,
                             text=[None if v is None else f"{v:,.0f}" for v in vals[t]], textposition="outside"))
    fig.add_trace(go.Scatter(x=[Mo.PACKAGES[pk]["label"] for pk in labs], y=[r["packages"][pk]["capacity"] / 1e9 for pk in labs],
                             mode="markers+text", name="Capacity (lowest ceiling)", marker=dict(color=RED, size=14, symbol="diamond"),
                             text=[f"{r['packages'][pk]['capacity'] / 1e9:,.1f}" for pk in labs], textposition="middle right"))
    fig.add_hline(y=r["debt"] / 1e9, line=dict(color=MUTED, dash="dash"), annotation_text=f"Debt today {r['debt'] / 1e9:,.1f}bn")
    layout(fig, f"{r['name']}: each covenant's ceiling at the capacity rating ({r['currency']} bn)", h=600)
    fig.update_layout(barmode="group")
    save(fig, "ceilings_featured")


def binding(M):
    mod = [r for r in M["companies"] if r["status"] == "modelled"]
    tests = ["debt / EBITDA", "interest cover", "debt service cover", "rate step", "rating floor", "no feasible debt"]
    cols = [NAVY, "#4A5A8C", "#7F8FB8", GOLD, GREEN, RED]
    fig = go.Figure()
    for t, col in zip(tests, cols):
        fig.add_trace(go.Bar(y=[p["label"] for p in Mo.PACKAGES.values()],
                             x=[sum(r["packages"][pk]["binding"] == t for r in mod) for pk in Mo.PACKAGES], name=t,
                             orientation="h", marker_color=col))
    layout(fig, "Which covenant sets the limit (57 companies)", h=460)
    fig.update_layout(barmode="stack", margin=dict(l=240))
    save(fig, "binding_constraints")


def dashboard(M):
    rows = []
    for r in M["companies"]:
        if r["status"] != "modelled":
            rows.append({"t": r["ticker"], "n": r["name"], "s": "x", "reason": r["reason"]})
            continue
        rows.append({"t": r["ticker"], "n": r["name"], "s": "m", "cur": r["currency"], "fx": r["fx_per_usd"],
                     "ebitda": r["ebitda"], "ebit": r["ebit"], "capex": r["capex"], "tax": r["tax"], "debt": r["debt"],
                     "br": r["base_rate"], "cap": {pk: r["packages"][pk]["capacity"] for pk in Mo.PACKAGES},
                     "rating": r["current"]["rating"]})
    data = {"rows": rows, "rat": M["ratings_table"], "pk": Mo.PACKAGES, "T": Mo.AMORT_YEARS, "featured": M["summary"]["featured"]}
    html = (ROOT / "src" / "dashboard_template.html").read_text(encoding="utf-8")
    (ROOT / "dashboard.html").write_text(html.replace("__DATA__", json.dumps(data)), encoding="utf-8")


def run():
    M = json.load(open(ROOT / "outputs" / "metrics.json", encoding="utf-8"))
    f = next(r for r in M["companies"] if r["ticker"] == M["summary"]["featured"])
    dumbbell(M)
    surface(M, f)
    ceilings(M, f)
    binding(M)
    dashboard(M)
    print("charts + dashboard")


if __name__ == "__main__":
    run()
