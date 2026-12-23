# Reserve Study Dashboard

| Components | Baseline | Safety cushion |
|---|---|---|
| ![Components page](docs/screenshots/components.png) | ![Baseline page](docs/screenshots/baseline.png) | ![Safety cushion page](docs/screenshots/cushion.png) |
| **Funding goal** | **Compare** | **Notes** |
| ![Funding goal page](docs/screenshots/funding-goal.png) | ![Compare page](docs/screenshots/compare.png) | ![Notes page](docs/screenshots/notes.png) |

**Live demo:** _link goes here after the Streamlit Community Cloud deploy_ (opens on the featured case below).

A Streamlit dashboard that models a condominium reserve fund over 30 years with the cash flow method.
It solves the smallest year 1 contribution for three funding goals (baseline, safety cushion, and percent funded or full funding).
The calculations sit in a small, tested Python engine, separate from the user interface.

> **Educational model, not a certified reserve study.** This project shows the mechanics of reserve funding.
> It was not prepared by a credentialed reserve specialist. Its results must not be used to set an
> association's budget, and it makes **no claim of compliance** with CAI's Reserve Study Standards or
> with any statute (including Florida SIRS requirements).

## Featured case: a 48-component condominium

The dashboard opens on **Sample Waterfront Condominium**, a 48-component, 30-year inventory (about
$6.2M of replacement cost today) that I transcribed from a *published sample reserve study* and checked
against that report's printed yearly expenditure totals: all 31 years match within $1.
The sample's unit costs are illustrative, so this is a modelling exercise, not a real association.

Starting from the report's own inputs (starting balance $1,004,709, 3.3% inflation, 2.7% interest,
contributions growing 3.3% a year, 30.5% funded today), the three plans give:

| Plan | Target | Year 1 contribution | Total contributions, 30 yr | Tightest year |
|---|---|---|---|---|
| Baseline | balance >= $0 | $513,714 | $25.7M | Year 19 |
| Safety cushion | balance >= $500,000 | $686,737 | $34.3M | Year 1 |
| Funding goal | $0 until year 20, then 100% funded | $617,175 | $30.8M | Year 20 |

What the case shows: the cushion plan is set entirely by year 1, which has $1.2M of spending, so it
overfunds later years; baseline is set by the large projects around year 19; and a full funding goal
sits between them. Each plan page charts reserve expenditures, recommended contributions and the
year-end balance together, and each series can be switched on or off.

## What it is

A reserve study has two parts: a **physical analysis**, which lists the common components with their
current cost, useful life and remaining life, and a **financial analysis**, which projects the reserve
fund and recommends contributions. This app covers the financial part:

- **Components:** an editable inventory (enter quantity and unit cost and cost today is calculated, or type cost today directly) with global assumptions in the sidebar (starting balance,
  inflation, interest, contribution increase, study length, cushion, funding goal). Inputs are
  validated, with plain-language messages.
- **Baseline:** the smallest year 1 contribution that keeps the year-end balance at or above $0.
- **Safety cushion:** the same, with the balance at or above a dollar cushion.
- **Funding goal:** either percent funded at or above a minimum at the end of every year, or full
  funding (100% of the fully funded balance) from a target year onward.
- **Compare:** the three plans side by side, with balance and spending charts.
- **Notes:** the method, the disclosures, the limits and the references.
- **Export:** the year-by-year tables as Excel, and a one-page PDF summary.

Each plan page shows the year 1 contribution, the **total contributions** over the study (nominal
dollars), the **tightest year** (the year that sets the contribution), percent funded today, the lowest
balance, and a **check status** that confirms the target is met in every year. The Compare page and
the exports add total interest earned; the totals reconcile as starting balance + contributions +
interest - spending = final balance.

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

## Data

| Dataset | Description |
|---|---|
| **Sample Waterfront Condominium** (`data/components.csv`), the featured case | 48 components adapted from a *published sample* reserve study, whose unit costs are illustrative. The transcription was checked against the source's printed yearly expenditure totals: all 31 years match within $1. See [docs/data_source.md](docs/data_source.md). |
| **Harbor View Condominium** (`tests/fixtures/harbor_view.csv`) | An invented 9-component fixture used by the tests. |

You can also start a **new dataset** from the Dataset list, enter components by hand (or paste them
from Excel) and save it from the Components page. Saved datasets go to `data/user/` (one CSV of
components plus a JSON of the sidebar assumptions) and reappear in the list next time. That folder is
git-ignored because it may hold a real association's data. Any dataset can be deleted; the two built-in
ones are only hidden (their files are used by the tests) and can be restored.

Source documents (the sample report PDF and the CAI guide) are git-ignored and never published.

## How to run

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501. Choose a dataset in the sidebar, edit components on the
Components page, and switch pages from the top bar. Light and dark modes both work (Settings menu, top right); see the
[dark mode screenshot](docs/screenshots/baseline-dark.png).

## Deploying a public demo

Streamlit Community Cloud runs the app straight from a public GitHub repository (`app.py`, with
`requirements.txt`). Set the environment variable `RESERVE_PUBLIC=1` (in the app's Secrets, as
`RESERVE_PUBLIC = "1"`). In that mode the app always lists the two built-in datasets, never reads or
writes `data/user/`, and replaces the save section with a note, because visitors would share one disk.
Locally, leave the variable unset and saving works as described above.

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

## About

Built as a portfolio project by a civil engineer (EIT track) moving into property condition assessments
and reserve studies.
