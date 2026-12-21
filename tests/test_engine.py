"""Engine tests against the invented Harbor View Condominium fixture.

Expected values come from an independent run supplied with the project brief.
Tolerance: $1 (and 0.05 percentage points for percent funded).
"""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

import engine
from engine import Assumptions, Target
from tests import reference_model as ref
from tests.conftest import ROOT

TOL = 1.0

PLANS = {
    "baseline": Target("baseline"),
    "cushion": Target("cushion", cushion=100_000),
    "threshold": Target("threshold", min_percent=0.30),
    "full_y10": Target("full", full_funding_year=10),
    "full_y20": Target("full", full_funding_year=20),
}


def _ref_kwargs(t: Target) -> dict:
    return {
        "baseline": {},
        "cushion": {"cushion": t.cushion},
        "threshold": {"min_percent": t.min_percent},
        "full": {"full_year": t.full_funding_year},
    }[t.kind]


# ---------------------------------------------------------------- today
def test_totals_today(harbor_view, hv_assumptions):
    s = engine.summary_today(harbor_view, hv_assumptions)
    assert s["total_cost_today"] == pytest.approx(1_944_000, abs=TOL)
    assert s["total_ffb_today"] == pytest.approx(1_469_202, abs=TOL)
    assert s["percent_funded_today"] == pytest.approx(0.204, abs=0.0005)


def test_spending_years_2_and_6(harbor_view, hv_assumptions):
    spend = engine.spending_matrix(harbor_view, hv_assumptions).sum(axis=1)
    assert spend[0] == 0  # year 0 is the starting balance only
    assert spend[2] == pytest.approx(297_052, abs=TOL)
    assert spend[6] == pytest.approx(515_831, abs=TOL)


# ---------------------------------------------------------------- the three plans
def test_baseline_contribution(harbor_view, hv_assumptions):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS["baseline"])
    assert r.contribution_year1 == pytest.approx(151_188, abs=TOL)


def test_cushion_contribution_and_tightest_year(harbor_view, hv_assumptions):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS["cushion"])
    assert r.contribution_year1 == pytest.approx(166_279, abs=TOL)
    assert r.tightest_year == 6


def test_threshold_30_percent(harbor_view, hv_assumptions):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS["threshold"])
    assert r.contribution_year1 == pytest.approx(206_590, abs=TOL)


def test_full_funding_year_10(harbor_view, hv_assumptions):
    """Computed by this engine; verified by the independent bisection model below
    and by the binding-year check (balance equals FFB in the tightest year)."""
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS["full_y10"])
    assert r.contribution_year1 == pytest.approx(214_466, abs=TOL)
    assert r.tightest_year == 10
    row = r.table.loc[r.table.year == 10].iloc[0]
    assert row.ending_balance == pytest.approx(row.ffb, abs=0.01)
    assert (r.table.loc[r.table.year >= 10, "percent_funded"] >= 1 - 1e-9).all()


def test_full_funding_year_20_not_binding(harbor_view, hv_assumptions):
    """With 3% contribution growth the baseline plan already passes 100% funded by
    year 20, so a year-20 full-funding target is set by the year-6 cash need."""
    base = engine.solve_plan(harbor_view, hv_assumptions, PLANS["baseline"])
    full = engine.solve_plan(harbor_view, hv_assumptions, PLANS["full_y20"])
    assert full.contribution_year1 == pytest.approx(base.contribution_year1, abs=1e-6)
    assert full.tightest_year == 6
    assert base.percent_funded_in(20) >= 1.0


@pytest.mark.parametrize("name", list(PLANS))
def test_target_met_every_year(harbor_view, hv_assumptions, name):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS[name])
    t = r.table.iloc[1:]
    assert (t.ending_balance >= t.target_balance - 1e-6).all()
    assert r.target_met and r.linear_ok and r.check_passed


@pytest.mark.parametrize("name", list(PLANS))
def test_one_dollar_less_breaks_target(harbor_view, hv_assumptions, name):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS[name])
    lower = engine.project(harbor_view, hv_assumptions, r.contribution_year1 - 1, PLANS[name])
    t = lower.iloc[1:]
    assert (t.ending_balance < t.target_balance).any()


@pytest.mark.parametrize("name", list(PLANS))
def test_balance_equals_linear_form(harbor_view, hv_assumptions, name):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS[name])
    t = r.table
    np.testing.assert_allclose(t.ending_balance, t.A + r.contribution_year1 * t.B, atol=0.01)


@pytest.mark.parametrize("name", list(PLANS))
def test_matches_independent_bisection(harbor_view, hv_assumptions, name):
    """The direct solve agrees with a separately written bisection model."""
    t = PLANS[name]
    a = hv_assumptions
    comps = harbor_view.to_dict("records")
    c_ref = ref.bisect_contribution(
        comps, a.starting_balance, a.inflation, a.interest, a.contribution_increase, a.years, t.kind, **_ref_kwargs(t)
    )
    r = engine.solve_plan(harbor_view, a, t)
    assert r.contribution_year1 == pytest.approx(c_ref, abs=0.01)


def test_projection_matches_reference_model(harbor_view, hv_assumptions):
    a = hv_assumptions
    c1 = 175_000.0
    bal, ffb = ref.simulate(
        harbor_view.to_dict("records"), a.starting_balance, a.inflation, a.interest, a.contribution_increase, a.years, c1
    )
    t = engine.project(harbor_view, a, c1)
    np.testing.assert_allclose(t.ending_balance, bal, atol=0.01)
    np.testing.assert_allclose(t.ffb, ffb, atol=0.01)


def test_tightest_year_reported(harbor_view, hv_assumptions):
    r = engine.solve_plan(harbor_view, hv_assumptions, PLANS["baseline"])
    assert r.tightest_year == 6
    assert r.lowest_balance == pytest.approx(0, abs=0.01)
    assert r.lowest_balance_year == 6


# ---------------------------------------------------------------- CAI examples
def test_ffb_matches_cai_figure_5():
    """CAI guide pp.10-11, Figs. 1 and 5: one-year projection at 3% inflation.

    The guide's figures use the start-of-year view (a component due that year
    shows full FFB). This engine measures at year end, after replacements
    (allowed by CAI p.9 with disclosure). So every component matches except
    Building - Repaint, which is replaced in year 1 and has FFB 0 here.
    """
    cai = pd.DataFrame(
        [
            ("Pool Furniture - Replace", 4_600, 5, 0, 948),
            ("Pool - Resurface", 10_000, 10, 5, 6_180),
            ("Roof - Replace", 80_000, 20, 18, 12_360),
            ("Asphalt - Seal", 5_000, 5, 2, 4_120),
            ("Asphalt - Resurface", 25_000, 20, 2, 24_463),
            ("Building - Repaint", 50_000, 10, 1, None),
            ("Elevator - Modernize", 80_000, 20, 5, 65_920),
            ("Hallways - Refurbish", 24_000, 8, 6, 9_270),
        ],
        columns=["component", "cost_today", "useful_life", "years_left", "cai_ffb_year1"],
    )
    a = Assumptions(starting_balance=0, inflation=0.03, interest=0, contribution_increase=0, years=1)
    ffb1 = engine.ffb_matrix(cai, a)[1]
    for value, expected, name in zip(ffb1, cai.cai_ffb_year1, cai.component):
        if name == "Building - Repaint":
            assert value == 0
        else:
            assert value == pytest.approx(expected, abs=TOL), name


# ---------------------------------------------------------------- conventions and edge cases
def test_years_left_zero_means_replaced_in_year_0():
    df = pd.DataFrame([{"component": "X", "cost_today": 1000, "useful_life": 5, "years_left": 0}])
    a = Assumptions(0, 0.0, 0.0, 0.0, 12)
    spend = engine.spending_matrix(df, a).sum(axis=1)
    assert list(np.nonzero(spend)[0]) == [5, 10]
    assert engine.ffb_matrix(df, a)[0, 0] == 0


def test_no_contribution_needed_is_clamped_to_zero(harbor_view, hv_assumptions):
    rich = replace(hv_assumptions, starting_balance=50_000_000)
    r = engine.solve_plan(harbor_view, rich, Target("baseline"))
    assert r.contribution_year1 == 0
    assert r.tightest_year is None
    assert r.unclamped_contribution < 0
    assert r.check_passed


def test_calendar_year_label(harbor_view, hv_assumptions):
    a = replace(hv_assumptions, first_calendar_year=2026)
    t = engine.project(harbor_view, a, 0)
    assert t.calendar_year.iloc[0] == 2025 and t.calendar_year.iloc[1] == 2026


# ---------------------------------------------------------------- validation
def test_valid_fixture_has_no_errors(harbor_view, hv_assumptions):
    assert engine.validate_components(harbor_view) == []
    assert engine.validate_assumptions(hv_assumptions) == []


@pytest.mark.parametrize(
    "col,value,fragment",
    [
        ("useful_life", 20.5, "whole number"),
        ("years_left", 2.5, "whole number"),
        ("years_left", 25, "above useful life"),
        ("years_left", -1, "cannot be negative"),
        ("useful_life", 0, "at least 1"),
        ("cost_today", None, "blank"),
        ("cost_today", -5, "cannot be negative"),
    ],
)
def test_component_validation_messages(harbor_view, col, value, fragment):
    df = harbor_view.copy()
    df[col] = df[col].astype(object)
    df.loc[0, col] = value
    errors = engine.validate_components(df)
    assert any(fragment in e and "Row 1 (Roof membrane)" in e for e in errors), errors


@pytest.mark.parametrize("field_name", ["inflation", "interest", "contribution_increase"])
@pytest.mark.parametrize("value", [-0.01, 0.21])
def test_rates_must_be_0_to_20_percent(hv_assumptions, field_name, value):
    a = replace(hv_assumptions, **{field_name: value})
    assert any("between 0% and 20%" in e for e in engine.validate_assumptions(a))


def test_invalid_inputs_raise(harbor_view, hv_assumptions):
    df = harbor_view.copy()
    df.loc[0, "years_left"] = 30
    with pytest.raises(ValueError, match="above useful life"):
        engine.solve_plan(df, hv_assumptions, Target("baseline"))


def test_full_funding_year_must_be_in_range(harbor_view, hv_assumptions):
    with pytest.raises(ValueError, match="target year"):
        engine.solve_plan(harbor_view, hv_assumptions, Target("full", full_funding_year=31))


# ---------------------------------------------------------------- real data file
def test_project_components_csv_is_valid():
    df = pd.read_csv(ROOT / "data" / "components.csv")
    assert engine.validate_components(df) == []
    assert len(df) == 48


@pytest.mark.parametrize("target", [
    engine.Target("baseline"), engine.Target("cushion", cushion=100_000),
    engine.Target("threshold", min_percent=0.30), engine.Target("full", full_funding_year=10),
])
def test_totals_reconcile_with_final_balance(harbor_view, hv_assumptions, target):
    """start + contributions + interest - spending = final balance (nominal dollars)."""
    r = engine.solve_plan(harbor_view, hv_assumptions, target)
    final = r.table["ending_balance"].iloc[-1]
    assert hv_assumptions.starting_balance + r.total_contributions + r.total_interest - r.total_spending \
        == pytest.approx(final, abs=0.01)
    # contributions grow geometrically: c1 * ((1+g)^N - 1) / g
    g, n = hv_assumptions.contribution_increase, hv_assumptions.years
    assert r.total_contributions == pytest.approx(r.contribution_year1 * ((1 + g) ** n - 1) / g, abs=0.01)
