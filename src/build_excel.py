"""Debt capacity calculator in Excel, all live formulas.

excel/DebtCapacity_<ticker>.xlsx
- Inputs       statements, rates, an EBITDA shock and a rate shock (blue): change them and every sheet recalculates
- Ratings      Damodaran's coverage -> rating -> spread table (blue)
- <package>    one sheet per covenant package: the covenant limits (blue) and the 15-row closed-form solution
               (rate, each ceiling, whether it lands inside its rating bracket), capacity, binding test and headroom
- Current      the synthetic rating, rate and covers at today's debt
excel/DebtCapacity_Database.xlsx: every company, capacity under each package, headroom, binding test.
Blue = inputs, black = formulas, green = links, yellow = key outputs.
"""
from __future__ import annotations

import json

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter as L

import model as Mo

ROOT = Mo.ROOT
XL = ROOT / "excel"
A = "Arial"
F_IN, F_CALC, F_LINK = (Font(name=A, color="0000FF", size=10), Font(name=A, color="000000", size=10),
                        Font(name=A, color="008000", size=10))
F_B, F_T, F_S = Font(name=A, bold=True, size=10), Font(name=A, bold=True, size=14), Font(name=A, italic=True, size=9,
                                                                                         color="555555")
F_H = Font(name=A, bold=True, size=10, color="FFFFFF")
FILL_H, FILL_KEY = PatternFill("solid", fgColor="1E2761"), PatternFill("solid", fgColor="FFF2CC")
PCT, X2, NUM = "0.00%", '0.00"x"', '#,##0;(#,##0);"-"'
SC = 1e6
SHEET = {"bank_loan": "Bank loan", "leveraged_loan": "Leveraged loan", "investment_grade": "Investment grade"}


def put(ws, ref, v, font=F_IN, fmt=None, fill=None):
    c = ws[ref]
    c.value, c.font = v, font
    if fmt:
        c.number_format = fmt
    if fill:
        c.fill = fill


def lab(ws, ref, t, font=F_B):
    ws[ref] = t
    ws[ref].font = font


def head(ws, row, labels, widths=None):
    for j, h in enumerate(labels, 1):
        c = ws.cell(row, j, h)
        c.font, c.fill = F_H, FILL_H
        if widths:
            ws.column_dimensions[L(j)].width = widths[j - 1]


I = "Inputs!"


def inputs(ws, r, M):
    lab(ws, "A1", f"{r['name']} ({r['ticker']}): debt capacity calculator, {r['currency']} millions", F_T)
    lab(ws, "A2", "Change any blue cell (including the shocks) and every package sheet recalculates.", F_S)
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 50, 16
    rows = [(4, f"EBITDA, fiscal {r['fy'][:4]}", r["ebitda"] / SC, NUM), (5, "EBIT", r["ebit"] / SC, NUM),
            (6, "Capex", r["capex"] / SC, NUM), (7, "Tax rate (cash taxes on EBIT)", r["tax"], PCT),
            (8, "Total debt today", r["debt"] / SC, NUM), (9, "Cash today", r["cash"] / SC, NUM),
            (10, "Risk-free rate (US 10-year)", M["risk_free_rate"], PCT), (11, "Country risk premium", r["crp"], PCT),
            (12, "Amortisation period for debt service (years)", M["amort_years"], "0"),
            (13, "EBITDA shock (e.g. -20%)", 0.0, "0%"), (14, "Rate shock (e.g. 0.01 = +100bp)", 0.0, PCT),
            (15, "FX: units per USD", r["fx_per_usd"], "0.0000")]
    for row, t, v, fmt in rows:
        lab(ws, f"A{row}", t)
        put(ws, f"B{row}", v, F_IN, fmt)
    calc = [(17, "Shocked EBITDA", "=B4*(1+B13)", NUM), (18, "Shocked EBIT (shock hits EBIT one for one)", "=B5+B4*B13", NUM),
            (19, "Cash flow available for debt service (CFADS)", "=B17-B6-B7*MAX(B18,0)", NUM),
            (20, "Base rate (risk-free + country premium + shock)", "=B10+B11+B14", PCT)]
    for row, t, f, fmt in calc:
        lab(ws, f"A{row}", t)
        put(ws, f"B{row}", f, F_CALC, fmt)
    if r.get("da_note"):
        lab(ws, "A22", r["da_note"], F_S)


def ratings_sheet(ws, M):
    lab(ws, "A1", "Synthetic rating table: EBIT / interest -> rating -> default spread", F_T)
    lab(ws, "A2", M["ratings_source"], F_S)
    head(ws, 4, ["Coverage from", "Coverage to", "Rating", "Spread"], [14, 14, 14, 10])
    for i, b in enumerate(M["ratings_table"], 5):
        put(ws, f"A{i}", b["lo"], F_IN, "0.00")
        put(ws, f"B{i}", b["hi"], F_IN, "0.00")
        put(ws, f"C{i}", b["rating"], F_IN)
        put(ws, f"D{i}", b["spread"], F_IN, PCT)


def package_sheet(ws, pk, p, M):
    lab(ws, "A1", f"{p['label']}: maximum debt ({SHEET[pk]})", F_T)
    lab(ws, "A2", p["note"], F_S)
    ws.column_dimensions["A"].width = 30
    lim = [(4, "Max debt / EBITDA (blank = none)", p["max_leverage"], X2),
           (5, "Min EBITDA / interest (blank = none)", p["min_icr"], X2),
           (6, "Min debt service cover (blank = none)", p["min_dscr"], X2),
           (7, "Rating floor (blank = none)", p["floor"], None)]
    for row, t, v, fmt in lim:
        lab(ws, f"A{row}", t)
        put(ws, f"B{row}", v, F_IN, fmt)
    put(ws, "C7", '=IF(B7="",1,MATCH(B7,Ratings!$C$5:$C$19,0))', F_CALC, "0")
    cols = ["Rating", "Coverage from", "Coverage to", "Rate", "Rate-step ceiling", "Leverage ceiling", "Interest-cover ceiling",
            "Debt-service ceiling", "Ceiling", "Bracket floor", "Valid debt", "Binding test"]
    head(ws, 9, cols, [30, 12, 12, 9, 14, 14, 15, 15, 14, 13, 14, 18])
    for j in range(15):  # best rating first, so MATCH picks the better rating when two give the same debt
        i = 10 + j
        rr = 19 - j
        k = 14 - j
        put(ws, f"A{i}", f"=Ratings!C{rr}", F_LINK)
        put(ws, f"B{i}", f"=Ratings!A{rr}", F_LINK, "0.00")
        put(ws, f"C{i}", f"=Ratings!B{rr}", F_LINK, "0.00")
        put(ws, f"D{i}", f"={I}$B$20+Ratings!D{rr}", F_CALC, PCT)
        put(ws, f"E{i}", f'=IF(B{i}<=0,"",{I}$B$18/(B{i}*D{i}))', F_CALC, NUM)
        put(ws, f"F{i}", f'=IF($B$4="","",$B$4*{I}$B$17)', F_CALC, NUM)
        put(ws, f"G{i}", f'=IF($B$5="","",{I}$B$17/($B$5*D{i}))', F_CALC, NUM)
        put(ws, f"H{i}", f'=IF($B$6="","",MAX({I}$B$19,0)/($B$6*(D{i}+1/{I}$B$12)))', F_CALC, NUM)
        put(ws, f"I{i}", f'=IF(E{i}="","",MIN(E{i}:H{i}))', F_CALC, NUM)
        put(ws, f"J{i}", f"={I}$B$18/(C{i}*D{i})", F_CALC, NUM)
        put(ws, f"K{i}", f'=IF(OR(E{i}="",{I}$B$18<=0,{k + 1}<$C$7),0,IF(I{i}>J{i},I{i},0))', F_CALC, NUM)
        put(ws, f"L{i}", f'=IF(K{i}=0,"",IF(I{i}=F{i},"debt / EBITDA",IF(I{i}=G{i},"interest cover",'
                         f'IF(I{i}=H{i},"debt service cover",IF(AND($B$7<>"",{k + 1}=$C$7),"rating floor","rate step")))))',
            F_CALC)
    out = [(27, "Debt capacity", "=MAX(K10:K24)", NUM), (28, "Debt capacity / EBITDA", f"=B27/{I}B4", X2),
           (29, "Rating at capacity", '=IF(B27=0,"none",INDEX(A10:A24,MATCH(B27,K10:K24,0)))', None),
           (30, "Rate at capacity", '=IF(B27=0,"",INDEX(D10:D24,MATCH(B27,K10:K24,0)))', PCT),
           (31, "Binding test", '=IF(B27=0,"no feasible debt",INDEX(L10:L24,MATCH(B27,K10:K24,0)))', None),
           (32, "Headroom vs today's debt (negative = over capacity)", f"=B27-{I}B8", NUM),
           (33, "Capacity in USD bn", f"=B27/{I}B15/1000", "#,##0.0")]
    for row, t, f, fmt in out:
        lab(ws, f"A{row}", t)
        put(ws, f"B{row}", f, F_CALC, fmt, FILL_KEY)
    return {"capacity": f"'{SHEET[pk]}'!B27", "rating": f"'{SHEET[pk]}'!B29", "rate": f"'{SHEET[pk]}'!B30",
            "binding": f"'{SHEET[pk]}'!B31", "headroom": f"'{SHEET[pk]}'!B32"}


def current_sheet(ws):
    lab(ws, "A1", "Today: synthetic rating, rate and covers at current debt", F_T)
    lab(ws, "A2", "Best rating whose own rate still gives an EBIT cover inside its bracket (searched from AAA down).", F_S)
    head(ws, 4, ["Rating", "Coverage from", "Rate", "EBIT / interest at that rate", "Consistent"], [14, 13, 10, 22, 12])
    for k in range(15):
        i, rr = 5 + k, 19 - k  # AAA first
        put(ws, f"A{i}", f"=Ratings!C{rr}", F_LINK)
        put(ws, f"B{i}", f"=Ratings!A{rr}", F_LINK, "0.00")
        put(ws, f"C{i}", f"={I}$B$10+{I}$B$11+Ratings!D{rr}", F_CALC, PCT)
        put(ws, f"D{i}", f"={I}$B$5/({I}$B$8*C{i})", F_CALC, "0.00")
        put(ws, f"E{i}", f"=IF(D{i}>=B{i},1,0)", F_CALC, "0")
    out = [(21, "Synthetic rating today", '=IFERROR(INDEX(A5:A19,MATCH(1,E5:E19,0)),A19)'),
           (22, "Rate today", '=IFERROR(INDEX(C5:C19,MATCH(1,E5:E19,0)),C19)'),
           (23, "Debt / EBITDA today", f"={I}B8/{I}B4"), (24, "EBITDA / interest today", f"={I}B4/({I}B8*B22)")]
    for row, t, f in out:
        lab(ws, f"A{row}", t)
        put(ws, f"B{row}", f, F_CALC, PCT if row == 22 else (X2 if row > 22 else None), FILL_KEY)
    return {"rating": "Current!B21", "rate": "Current!B22", "leverage": "Current!B23"}


def run():
    M = json.load(open(ROOT / "outputs" / "metrics.json", encoding="utf-8"))
    XL.mkdir(exist_ok=True)
    cells = {}
    for r in M["companies"]:
        fname = XL / f"DebtCapacity_{r['ticker'].replace('.', '_').replace('-', '_')}.xlsx"
        wb = Workbook()
        ws = wb.active
        if r["status"] != "modelled":
            ws.title = "Not modelled"
            lab(ws, "A1", f"{r['name']} ({r['ticker']})", F_T)
            lab(ws, "A3", r["reason"], F_CALC)
            ws.column_dimensions["A"].width = 110
            wb.save(fname)
            continue
        ws.title = "Inputs"
        inputs(ws, r, M)
        ratings_sheet(wb.create_sheet("Ratings"), M)
        cx = {pk: package_sheet(wb.create_sheet(SHEET[pk]), pk, p, M) for pk, p in Mo.PACKAGES.items()}
        cx["current"] = current_sheet(wb.create_sheet("Current"))
        wb.save(fname)
        cells[r["ticker"]] = cx
    wb = Workbook()
    ws = wb.active
    ws.title = "Database"
    cols = ["Ticker", "Company", "Status", "Currency", "EBITDA (m)", "Debt today (m)", "Debt / EBITDA today",
            "Synthetic rating today"]
    for p in Mo.PACKAGES.values():
        cols += [f"{p['label']}: capacity (m)", "x EBITDA", "headroom (m)", "binding"]
    cols += ["Reason"]
    head(ws, 1, cols, [10, 28, 11, 9, 14, 14, 12, 14] + [16, 9, 14, 18] * 3 + [80])
    for i, r in enumerate(M["companies"], 2):
        vals = [r["ticker"], r["name"], r["status"]]
        if r["status"] == "modelled":
            vals += [r["currency"], r["ebitda"] / SC, r["debt"] / SC, r["current"]["leverage"], r["current"]["rating"]]
            for pk in Mo.PACKAGES:
                q = r["packages"][pk]
                vals += [q["capacity"] / SC, q["leverage"], q["headroom"] / SC, q["binding"]]
            vals += [""]
        else:
            vals += [""] * 5 + [""] * 12 + [r["reason"]]
        for j, v in enumerate(vals, 1):
            c = ws.cell(i, j, v)
            c.font = F_IN
            if isinstance(v, float):
                c.number_format = X2 if cols[j - 1] in ("x EBITDA", "Debt / EBITDA today") else NUM
    ws.freeze_panes = "C2"
    wb.save(XL / "DebtCapacity_Database.xlsx")
    json.dump(cells, open(ROOT / "outputs" / "excel_cells.json", "w"), indent=1)
    print("workbooks", len(M["companies"]) + 1)


if __name__ == "__main__":
    run()
