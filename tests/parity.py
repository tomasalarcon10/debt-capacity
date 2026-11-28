"""Excel vs Python: the recalculated debt capacity calculators against outputs/metrics.json."""
import json
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
M = json.load(open(ROOT / "outputs/metrics.json"))
cells = json.load(open(ROOT / "outputs/excel_cells.json"))
n = bad = 0
worst = 0.0


def chk(xl, py, what, scale=1.0):
    global n, bad, worst
    n += 1
    if isinstance(py, str) or py is None:
        xl = None if xl in ("", "none") else xl
        if xl != py:
            bad += 1
            print("MISMATCH", what, xl, py)
        return
    if not isinstance(xl, (int, float)):
        bad += 1
        print("NONNUM", what, xl, py)
        return
    gap = abs(xl * scale - py) / max(1.0, abs(py))
    worst = max(worst, gap)
    if gap > 1e-9:
        bad += 1
        print("MISMATCH", what, xl * scale, py)


for r in M["companies"]:
    if r["status"] != "modelled":
        continue
    t = r["ticker"]
    wb = load_workbook(ROOT / f"excel/DebtCapacity_{t.replace('.', '_').replace('-', '_')}.xlsx", data_only=True)
    g = lambda ref: wb[ref.split("!")[0].strip("'")][ref.split("!")[1]].value
    c = cells[t]
    for pk, q in r["packages"].items():
        chk(g(c[pk]["capacity"]), q["capacity"], f"{t} {pk} capacity", 1e6)
        chk(g(c[pk]["headroom"]), q["headroom"], f"{t} {pk} headroom", 1e6)
        chk(g(c[pk]["rating"]), q["rating"], f"{t} {pk} rating")
        chk(g(c[pk]["binding"]), q["binding"], f"{t} {pk} binding")
        if q["rate"] is not None:
            chk(g(c[pk]["rate"]), q["rate"], f"{t} {pk} rate")
    chk(g(c["current"]["rating"]), r["current"]["rating"], f"{t} current rating")
    chk(g(c["current"]["rate"]), r["current"]["rate"], f"{t} current rate")
    chk(g(c["current"]["leverage"]), r["current"]["leverage"], f"{t} current leverage")
# shock test: set the EBITDA shock or the rate shock in a copy of a workbook, recalculate, compare with Python
import shutil
import subprocess
import tempfile

for t, cell, val, key, label in (("KO", "B13", -0.2, "sens_ebitda", "-20%"), ("XOM", "B13", -0.4, "sens_ebitda", "-40%"),
                                 ("NVDA", "B14", 0.02, "sens_rate", "+200bp"), ("AMZN", "B14", 0.01, "sens_rate", "+100bp")):
    r = next(x for x in M["companies"] if x["ticker"] == t)
    tmp = Path(tempfile.mkdtemp()) / "shock.xlsx"
    shutil.copy(ROOT / f"excel/DebtCapacity_{t}.xlsx", tmp)
    wbw = load_workbook(tmp)
    wbw["Inputs"][cell] = val
    wbw.save(tmp)
    subprocess.run([sys.executable, "/mnt/skills/public/xlsx/scripts/recalc.py", str(tmp), "90"], capture_output=True)
    wb = load_workbook(tmp, data_only=True)
    for pk, q in r["packages"].items():
        ref = cells[t][pk]["capacity"]
        chk(wb[ref.split("!")[0].strip("'")][ref.split("!")[1]].value, q[key][label], f"{t} {pk} shock {label}", 1e6)
print(f"checked {n} values, mismatches {bad}, worst gap {worst:.1e}")
sys.exit(1 if bad else 0)
