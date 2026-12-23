"""Exports (Excel, PDF) and chart builders."""

import io
import re

import openpyxl
import pytest

import charts
import engine
import report
from engine import Target


@pytest.fixture
def results(harbor_view, hv_assumptions):
    targets = {
        "Baseline": Target("baseline"),
        "Safety cushion": Target("cushion", cushion=100_000),
        "Funding goal": Target("threshold", min_percent=0.30),
    }
    return {n: engine.solve_plan(harbor_view, hv_assumptions, t) for n, t in targets.items()}


def test_excel_has_sheets_and_units(results, harbor_view, hv_assumptions):
    today = engine.summary_today(harbor_view, hv_assumptions)
    sheets = {
        "Summary": report.summary_table(results, 30),
        "Assumptions": report.assumptions_table(hv_assumptions, {"x": "y"}, today),
        "Baseline": report.plan_table(results["Baseline"]),
    }
    wb = openpyxl.load_workbook(io.BytesIO(report.excel_bytes(sheets)))
    assert wb.sheetnames == ["Summary", "Assumptions", "Baseline"]
    headers = [c.value for c in wb["Baseline"][1]]
    assert "Ending balance ($)" in headers and "Percent funded (%)" in headers
    # year 1 contribution in the sheet equals the solved value
    col = headers.index("Contribution ($)") + 1
    assert wb["Baseline"].cell(row=3, column=col).value == pytest.approx(151_188, abs=1)


def test_summary_table_values(results):
    s = report.summary_table(results, 30)
    assert list(s["Plan"]) == ["Baseline", "Safety cushion", "Funding goal"]
    assert s.loc[1, "Year 1 contribution ($)"] == pytest.approx(166_279, abs=1)
    assert s.loc[1, "Tightest year"] == "6"
    assert {"Funded, year 1 (%)", "Funded, year 30 (%)"} <= set(s.columns)
    assert list(s.columns[2:5]) == ["Year 1 contribution ($)", "Total contributions, years 1-30 ($)",
                                    "Total interest, years 1-30 ($)"]
    assert s.loc[0, "Total contributions, years 1-30 ($)"] == pytest.approx(151_188.23 * (1.03**30 - 1) / 0.03, abs=1)
    assert (s["Check"] == "passed").all()


def test_pdf_is_one_page(results, harbor_view, hv_assumptions):
    today = engine.summary_today(harbor_view, hv_assumptions)
    pdf = report.pdf_summary("Harbor View", "test", hv_assumptions, today, results)
    assert pdf[:4] == b"%PDF"
    pages = re.findall(rb"/Type\s*/Page(?![s\w])", pdf)
    assert len(pages) == 1


@pytest.mark.parametrize("builder", ["balance", "percent", "compare", "spending"])
def test_charts_use_one_y_axis(results, builder):
    t = results["Baseline"].table
    fig = {
        "balance": lambda: charts.balance_chart(t, "Target", 6),
        "percent": lambda: charts.percent_chart(t, None, None),
        "compare": lambda: charts.compare_balance_chart({n: r.table for n, r in results.items()}),
        "spending": lambda: charts.spending_chart(t),
    }[builder]()
    assert "yaxis2" not in fig.to_dict()["layout"]


def test_balance_chart_colors(results):
    fig = charts.balance_chart(results["Safety cushion"].table, "Target", 6)
    balance, target = fig.data[0], fig.data[1]
    assert balance.line.color == charts.BLUE
    assert target.line.color == charts.GRAY and target.line.dash == "dash"


def test_full_funding_target_line_is_split(harbor_view, hv_assumptions):
    r = engine.solve_plan(harbor_view, hv_assumptions, Target("full", full_funding_year=10))
    fig = charts.balance_chart(r.table, "Target", r.tightest_year, break_at=10)
    y = list(fig.data[1].y)
    assert any(v != v for v in y)  # a NaN gap separates the $0 and 100% FFB segments


def test_chart_series_toggle(results):
    t = results["Baseline"].table
    names = lambda show: [d.name for d in charts.balance_chart(t, "T", 6, show=show).data]
    assert names(None) == ["Ending balance", "Contributions", "Expenditures"] or "Contributions" in names(None)
    assert names(["Reserve expenditures"]) == ["Expenditures"]
    assert names([]) == []


def test_auto_cost_today():
    import pandas as pd
    import ui
    old = pd.DataFrame({"quantity": [None, 5.0], "unit_cost": [None, 10.0], "cost_today": [None, 999.0]})
    new = pd.DataFrame({"quantity": [4.0, 5.0], "unit_cost": [25.0, 10.0], "cost_today": [None, 999.0]})
    out = ui.auto_cost_today(old, new)
    assert out["cost_today"].tolist() == [100.0, 999.0]  # untouched row keeps its typed value
    typed = new.assign(quantity=[None, 5.0], unit_cost=[None, 10.0], cost_today=[70.0, 999.0])
    assert ui.auto_cost_today(old, typed) is typed       # no quantity/unit cost: left as typed
