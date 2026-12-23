# Method, tests and limits

Details moved out of the README. Back to the [README](../README.md).

## Method

The terms follow *An Explanation of CAI's Reserve Study Standards* (Community Associations Institute, 2025).
Page citations are in `engine.py` and on the Notes page. That document is copyrighted and is not
included in this repository.

| Quantity | Rule |
|---|---|
| Replacement year | year *y* where *y* >= years left and (*y* - years left) is a multiple of the useful life |
| Spending, year *y* | cost today x (1 + inflation)^*y*, summed over components replaced that year |
| Interest, year *y* | last year's ending balance x interest rate |
| Contribution, year *y* | c1 x (1 + contribution increase)^(*y* - 1) |
| Ending balance, year *y* | last balance + contribution + interest - spending (year 0 = starting balance) |
| Fully funded balance | cost today x (1 + inflation)^*y* x effective age / useful life (CAI guide p.9) |
| Percent funded | ending balance / total FFB at fiscal year end (CAI guide p.9) |

**Direct solve, no trial and error.** The ending balance is linear in the year 1 contribution c1:
`balance_y = A_y + c1 * B_y`, where

```
A_0 = starting balance     A_y = A_(y-1) * (1 + interest) - spending_y
B_0 = 0                    B_y = B_(y-1) * (1 + interest) + (1 + increase)^(y-1)
```

The smallest c1 that keeps the balance at or above a target `T_y` in every year is `max over y of (T_y - A_y) / B_y`.
The year of that maximum is the tightest year. All three plans use the same function, `engine.solve_plan()`;
only `T_y` changes:

| Plan | Target T_y | CAI term |
|---|---|---|
| Baseline | $0 | Baseline funding (p.12) |
| Safety cushion | cushion amount | Threshold funding, dollars (p.12) |
| Funding goal, minimum % | minimum % x FFB_y | Threshold funding, percent funded (p.12) |
| Funding goal, full funding | $0 before the target year, then FFB_y | Full funding (p.13) |

## Assumptions

- Year 0 is the end of the current fiscal year, and its balance is the starting balance. A component with
  0 years left counts as already replaced and paid in year 0 (CAI guide p.6: remaining life is never negative).
- Percent funded is measured at year end, after that year's replacements (CAI guide p.9 allows the first or
  last day of the year, if disclosed).
- A single inflation rate, interest rate and contribution growth rate apply to every year. Contributions can't be negative.

## Limits

- **One year sets the whole plan.** With a single contribution growth rate, a tight early year (for example a
  large project in year 1) can force a contribution that overfunds the reserves later. Real studies use
  stepped or variable contributions.
- Costs and lives are inputs; there is no condition assessment, no component-level risk, and no taxes on interest.
- The component method (CAI guide p.14) is not implemented, only the cash flow method.
- Results are deterministic; there is no sensitivity or probabilistic analysis.

## Tests

```bash
python -m pytest
```

78 tests:

- **Engine** (`tests/test_engine.py`), against the Harbor View fixture:
  - Total cost $1,944,000, FFB today $1,469,202 and 20.4% funded.
  - Spending of $297,052 in year 2 and $515,831 in year 6.
  - Baseline $151,188; $100k cushion $166,279 with tightest year 6; 30% threshold $206,590.
  - Full funding by year 10: $214,466.
  - For every plan: the target is met in every year, $1 less breaks it, and the balance equals `A_y + c1 * B_y`.
  - Totals: contributions equal the geometric-series sum, and start + contributions + interest - spending
    equals the final balance.
- **Independent check** (`tests/reference_model.py`): a separately written loop model finds each
  contribution by bisection. It matches the direct solve to within $0.01.
- **CAI example**: the one-year FFB projection from the CAI guide (Fig. 5) is reproduced for every
  component not replaced that year.
- **Validation, exports and charts**: input messages, the Excel sheets, a one-page PDF, and one y-axis per chart.
- **App** (`tests/test_app.py`): every page renders for each dataset; saving, reopening and deleting a
  dataset (in a temporary folder); built-in datasets hidden and restored.

## Project structure

```
app.py            Streamlit entry point and navigation
ui.py             shared UI: sidebar, tiles, plan page renderer, export section
views/            one small file per page
engine.py         calculations (no Streamlit), with CAI page citations
charts.py         Plotly figures (no Streamlit)
report.py         Excel and one-page PDF export (no Streamlit)
data/             component inventory (CSV)
docs/             data source notes and screenshots
tests/            pytest suite, fixture and reference model
tools/            screenshot script (dev only)
```

## Deploying a public demo

Streamlit Community Cloud runs the app straight from a public GitHub repository (`app.py`, with
`requirements.txt`). Set the environment variable `RESERVE_PUBLIC=1` (in the app's Secrets, as
`RESERVE_PUBLIC = "1"`). In that mode the app always lists the two built-in datasets, never reads or
writes `data/user/`, and replaces the save section with a note, because visitors would share one disk.
Locally, leave the variable unset and saving works as described above.

