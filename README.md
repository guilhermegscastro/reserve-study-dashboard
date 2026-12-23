# Reserve Study Dashboard

**Live demo:** [reserve-study-dashboard on Streamlit Cloud](https://reserve-study-dashboard-mqr28qkg7mxtc3gslvcdkr.streamlit.app/) (if it shows a sleeping page, click the wake-up button and give it a few seconds)

A Streamlit dashboard that models a condominium reserve fund over 30 years. For three funding goals
it solves the **smallest year 1 contribution** that keeps the reserve healthy in every year, with a
small, tested Python engine behind it.

![Baseline plan: reserve balance, contributions and expenditures](docs/screenshots/baseline.png)

> **Educational model, not a certified reserve study.** It was not prepared by a credentialed reserve
> specialist, must not be used to set an association's budget, and makes no claim of compliance with
> CAI's Reserve Study Standards or any statute (including Florida SIRS).

## The featured case

**Sample Waterfront Condominium:** 47 components, about $6.2M of replacement cost, 30.4% funded today.
The data is transcribed from a published sample reserve study (illustrative costs, not a real
association). Starting balance $1,000,000, 3.3% inflation, 2.7% interest.

| Plan | Goal | Year 1 contribution | 30-year total |
|---|---|---|---|
| Baseline | balance never below $0 | **$513,743** | $25.7M |
| Safety cushion | balance never below $50,000 | **$515,288** | $25.7M |
| Funding goal | 100% funded by year 30 | **$577,037** | $28.8M |

Baseline and the cushion are set by the same year (the big projects around 2044), so the cushion costs
almost nothing extra. Full funding asks for about 12% more per year and ends at 100% funded, against
about 40% for baseline.

| Components | Compare |
|---|---|
| ![Components](docs/screenshots/components.png) | ![Compare](docs/screenshots/compare.png) |

## What it does

- **Plans:** baseline, safety cushion, and funding goal (minimum percent funded, or full funding by a year).
- **One chart, your choice:** reserve balance, recommended contributions and expenditures together, each switchable.
- **Your own data:** edit components in a table (enter quantity and unit cost and cost today is
  calculated, or type it directly), or paste from Excel.
- **Checks built in:** every plan shows a pass/fail that the target is met in every year.
- **Export:** year-by-year tables to Excel and a one-page PDF summary.

## What I built

- **Direct solve, no guessing.** The year-end balance is linear in the year 1 contribution, so each
  plan is one formula, not a search. An independently written loop model confirms it to the cent.
- **78 automated tests**, including a reproduction of the worked example in CAI's published guide.
- **Engine separate from the interface** (`engine.py` has no Streamlit code), so it can be tested alone.
- Method terms follow *An Explanation of CAI's Reserve Study Standards* (2025), with page citations.

More detail: [method, assumptions, limits and tests](docs/method.md) · [data source](docs/data_source.md).

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Opens at http://localhost:8501.

## About

Built as a portfolio project by a civil engineer (EIT track) moving into property condition
assessments and reserve studies.
