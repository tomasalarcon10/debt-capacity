# Debt Capacity Calculator

**Question:** how much debt can a company carry without breaking its covenants?

This calculator answers that for each company in my 85-company universe and for three typical covenant packages. It tests:

- maximum debt / EBITDA;
- minimum EBITDA / interest cover;
- minimum debt service cover;
- a rating floor.

The interest rate is not fixed. It comes from the synthetic rating that the debt itself implies, using Damodaran's January 2026 table that maps interest cover to a rating and a default spread. So more debt means a lower rating, a higher rate and tighter covers.

All numbers come from `outputs/metrics.json`.

![Dashboard](outputs/dashboard_screenshot.png)

## Key results

**Coverage**

- 57 companies get a full calculation.
- The 26 banks and insurers do not, because their debt is balance-sheet funding, not corporate debt that EBITDA repays. e& and International Holding Company have no annual statements in my source data.
- Each excluded company keeps a workbook saying why.

**Which test binds** depends on the package:
- **Senior bank loan** (3.0x debt / EBITDA, 3.5x interest cover, 1.25x debt service cover over 7 years): debt service binds for 43 companies.
  - Capex-heavy giants can carry far less than 3.0x. Amazon can carry 0.34x and Meta 0.71x.
  - For Oracle, Intel and ACWA Power, cash flow after capex and taxes is negative, so no debt is allowed.
- **Leveraged loan** (5.0x debt / EBITDA, 2.0x interest cover): the leverage limit binds for 33 companies, interest cover for 5 and a rate step for 19.
  - A rate step means one more notch of debt would move the company into a worse rating band, where the higher rate breaks the covenant.
- **Keep an investment-grade rating** (no covenants, synthetic rating of BBB or better): the rating floor binds for all 57.

**Who is over capacity today**
- Senior bank loan: 22 companies.
- Leveraged loan: 3 (Intel, Toyota, ACWA Power).
- Investment-grade test: 6 (Intel, Oracle, Pfizer, Toyota, SABIC, ACWA Power).
- Toyota's debt is mostly its captive car-finance arm. See Limitations.

**Total unused capacity** across the companies with headroom: $2.6tn under the bank-loan package, $9.2tn under the leveraged-loan package and $8.8tn before losing investment grade.

**Featured: Coca-Cola.** 2025 EBITDA of $18.7bn and $45.5bn of debt (2.43x), which gives a synthetic rating of Aa2/AA today.

| Package | Capacity | x EBITDA | Rating at capacity | Binding test |
|---|---|---|---|---|
| Senior bank loan | $52.7bn | 2.82x | A1/A+ | debt service cover |
| Leveraged loan | $93.5bn | 5.00x | A3/A- | debt / EBITDA |
| Investment grade | $108.9bn | 5.83x | Baa2/BBB | rating floor |

- **Bank-loan headroom is thin.** It is only $7.2bn, so an EBITDA fall of about 12% would put today's debt at the limit.
- **Rates move the BBB test.** A 300bp rise in rates cuts the investment-grade capacity from $108.9bn to $74.5bn.

## Charts

![Capacity vs today](outputs/charts/capacity_vs_today.png)
![3D](outputs/charts/capacity_surface_3d.png)
![Ceilings](outputs/charts/ceilings_featured.png)
![Binding](outputs/charts/binding_constraints.png)

## Method

**Inputs** come from each company's latest annual statements, gathered in my LBO project:

- EBITDA = EBIT + D&A (Netflix: EBITDA = EBIT, because its D&A is content amortisation);
- capex;
- an average cash tax rate;
- total debt.

Covenants are tested on total (gross) debt.

**Rate:** the US 10-year yield (5.14% on 13 November 2026) + the country risk premium + the Damodaran spread for the synthetic rating.

**Synthetic rating:** from EBIT / interest, using the large non-financial firms table.

| EBIT / interest | Rating | Spread |
|---|---|---|
| Above 8.5 | AAA | 0.40% |
| 2.5 to 3.0 | BBB | 1.11% |
| 1.25 to 1.5 | B- | 5.09% |

The 15 bands are in `data/damodaran_ratings_large.csv` ([Damodaran Online, ratings](https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ratings.html)).

**Covenant tests**

| Test | Debt D is allowed when |
|---|---|
| Leverage | D / EBITDA is at or below the limit |
| Interest cover | EBITDA / (D x rate) is at or above the minimum |
| Debt service cover | CFADS / (D x rate + D / 7) is at or above the minimum, where CFADS = EBITDA - capex - tax x EBIT |
| Rating floor | The synthetic rating stays at or above the floor |

**Exact solution**

1. Within one rating band the rate is constant, so each test gives a ceiling on debt.
2. The allowed debt for that band is the lowest ceiling, and it counts only if it really produces an EBIT cover inside that band.
3. The capacity is the highest allowed debt across the 15 bands. When two bands give the same debt, the better rating wins.

A brute-force test confirms that no higher debt satisfies the covenants.

**Covenant packages and their sources**

- **Senior bank loan.** Leverage covenants in middle-market senior loans "often have a beginning range of 2.0x – 3.0x" ([Prudential Private Capital](https://www.prudentialprivatecapital.com/posts/senior-debt-covenants-what-to-expect)). Interest cover of 3.5x and debt service cover of 1.25x follow published credit-agreement clauses ([Law Insider](https://lawinsider.com/clause/asset-coverage-ratios)).
- **Leveraged loan (cov-lite).** On most leveraged deals today, lenders "only typically expect to see a maximum leverage covenant based on EBITDA" ([Proskauer](https://www.proskauer.com/alert/private-credit-deep-dives-leverage-covenants-and-auto-resets)). I use 5.0x, the closing leverage S&P uses as its leveraged-buyout example ([S&P Global](https://spglobal.com/ratings/en/research/articles/250423-leveraged-finance-loose-maintenance-covenants-permeate-private-credit-13478611)), plus the 2.0x interest cover I use in my LBO project.
- **Investment grade.** No maintenance covenants. The limit is a BBB synthetic rating.

## Files

| Path | Contents |
|---|---|
| `src/model.py` | Closed-form capacity, synthetic rating and stress tests; writes `outputs/metrics.json` |
| `excel/DebtCapacity_<ticker>.xlsx` | The calculator per company, all live formulas:<br>Inputs: blue cells, including an EBITDA shock and a rate shock.<br>Ratings: the Damodaran table.<br>One sheet per covenant package: the 15-band solution, capacity, rating, rate, binding test and headroom.<br>Current: today's synthetic rating and covers.<br>The 28 excluded companies get a one-sheet workbook with the reason. |
| `excel/DebtCapacity_Database.xlsx` | All companies, all packages |
| `dashboard.html` | The calculator in the browser: choose a company and a package, move each covenant, set a rating floor and stress EBITDA and rates; the 15-band solution table shows how the answer is found |
| `outputs/charts/` | Capacity vs today, 3D capacity surface (EBITDA shock x rate shock), Coca-Cola's ceilings, binding tests (PNG and interactive HTML) |
| `tests/` | 119 pytest checks (`test_capacity.py`) and an Excel/Python parity script (`parity.py`) |

## Reproduce

```bash
pip install -r requirements.txt
cd src
python model.py        # reads ../lbo-model/data/inputs.json and outputs/metrics.json from my LBO project
python build_excel.py  # then recalculate in Excel or LibreOffice
python charts.py
cd .. && pytest -q tests && python tests/parity.py
```

## Verification

- **Excel vs Python.** `tests/parity.py` checks 1,035 values across the 57 recalculated calculators:
  - capacity, headroom, rating, rate and binding test for every package;
  - today's rating, rate and leverage;
  - four stressed copies, where it writes an EBITDA shock or a rate shock into a workbook, recalculates it and compares the result with Python.

  There are no mismatches; the largest gap is 1.1e-14.
- **Pytest (119 checks).**
  - For every company and package, the capacity satisfies every covenant at its own synthetic rating, and no debt above it does. Nine multiples, from 1.0005x to 3x the capacity, are tested.
  - Capacity rises with EBITDA and falls with rates.
  - A hand-worked example is checked.
  - The Damodaran table is contiguous and ordered.
- **Dashboard.** A headless-browser run reproduces all 171 capacities (57 companies x 3 packages) in JavaScript and moves the stress sliders with no script errors.

## Limitations

- **One year of EBITDA and capex.** Cyclical companies can look better or worse than their average year.
- **Captive finance arms.** For Toyota, and to a lesser extent other carmakers and conglomerates, total debt includes debt that funds customer loans. A lender would carve that out, so these companies look over capacity when they are not.
- **The synthetic rating is a simplification.** It uses interest cover only. Real ratings also weigh size, business risk and policy, which is why the model gives 34 companies a AAA rating today.
- **The covenant packages are typical, not company-specific.** Actual credit agreements define EBITDA, debt and the tests in their own way.
- **Illustrative work from public data, not investment advice.**

## Development process and use of AI

I chose the three covenant packages from the sources above, the synthetic-rating approach and the exact band-by-band solution. Claude (Anthropic) was used as a coding assistant: it wrote the model, Excel, chart and dashboard code under my instructions and ran the tests, parity and browser checks. In the process it caught that two bands can give the same capacity, and that the better rating should then be reported. I reviewed the outputs and the wording before publishing.
