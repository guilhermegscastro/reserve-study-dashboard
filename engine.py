"""Reserve study cash-flow engine.

Pure Python / NumPy / pandas, no Streamlit, so every number in the app can be
tested on its own (see tests/).

Educational model, not a certified reserve study.

Methodology reference: CAI, "An Explanation of CAI's Reserve Study Standards"
(2025). Page numbers below refer to that document.

Conventions
-----------
* Year 0 is the end of the current fiscal year. Its ending balance is the
  starting balance; no contribution, interest or spending is modelled in it.
  Years 1..N are projected (N = 30 by default; CAI p.6 and p.15 require at
  least a 30-year projection).
* ``years_left`` is the remaining useful life (RUL) counted from year 0. CAI
  p.6: RUL is never negative. A component with ``years_left = 0`` is treated
  as replaced in year 0, already paid from the starting balance, so its next
  replacement is in year ``useful_life``.
* Costs are current costs (CAI p.6); inflation is applied only in the
  projection.
* Fully funded balance (FFB) and percent funded are measured at the END of
  each fiscal year, after that year's replacements (CAI p.9 allows the first
  or last day of the year, if disclosed). A component replaced in year y has
  effective age 0 at the end of year y.
* Cash flow ("pooling") method (CAI pp.14-15): one pooled balance, and the
  contribution is set so a funding objective is met in every year.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("component", "cost_today", "useful_life", "years_left")

MAX_RATE = 0.20          # rates must be within 0% .. 20%
MAX_MIN_PERCENT = 2.0    # a % funded threshold may exceed 100% (CAI p.12)
TOL = 1e-6               # dollars; float tolerance for target checks

PLAN_KINDS = ("baseline", "cushion", "threshold", "full")


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Assumptions:
    """Global assumptions shared by every plan."""

    starting_balance: float
    inflation: float              # e.g. 0.03 for 3%
    interest: float               # earned on last year's ending balance
    contribution_increase: float  # yearly growth of the contribution
    years: int = 30               # projection length (CAI p.6: >= 30)
    first_calendar_year: int | None = None  # calendar label of year 1


@dataclass(frozen=True)
class Target:
    """A funding objective. The kind sets the minimum balance in each year.

    baseline   balance >= $0 every year (CAI p.12, "Baseline Funding")
    cushion    balance >= a dollar amount every year
               (CAI p.12, "Threshold Funding", dollar form)
    threshold  balance >= min_percent x FFB every year, and >= $0
               (CAI p.12, "Threshold Funding", percent-funded form)
    full       balance >= $0 before full_funding_year, then >= 100% x FFB
               from that year on (CAI p.13, "Full Funding": reach about 100%
               within the years projected, then maintain it)
    """

    kind: str
    cushion: float = 0.0
    min_percent: float = 0.0
    full_funding_year: int | None = None

    @property
    def description(self) -> str:
        """Short statement of the target, for tables."""
        if self.kind == "baseline":
            return "balance \u2265 $0 every year"
        if self.kind == "cushion":
            return f"balance \u2265 ${self.cushion:,.0f} every year"
        if self.kind == "threshold":
            return f"\u2265 {self.min_percent:.0%} funded every year"
        if self.kind == "full":
            return f"\u2265 $0, then 100% funded from year {self.full_funding_year}"
        return self.kind

    @property
    def label(self) -> str:
        if self.kind == "baseline":
            return "Baseline (balance >= $0)"
        if self.kind == "cushion":
            return f"Safety cushion (balance >= ${self.cushion:,.0f})"
        if self.kind == "threshold":
            return f"Threshold (>= {self.min_percent:.0%} funded every year)"
        if self.kind == "full":
            return f"Full funding (100% funded from year {self.full_funding_year})"
        return self.kind


# --------------------------------------------------------------------------
# Validation: return plain-language messages; an empty list means valid.
# --------------------------------------------------------------------------
def _is_whole(x) -> bool:
    return bool(np.isfinite(x)) and float(x) == int(x)


def validate_assumptions(a: Assumptions) -> list[str]:
    errors = []
    for name, value in (
        ("Inflation", a.inflation),
        ("Interest", a.interest),
        ("Contribution increase", a.contribution_increase),
    ):
        if not (0.0 <= value <= MAX_RATE):
            errors.append(f"{name} must be between 0% and 20% (got {value:.2%}).")
    if a.starting_balance < 0:
        errors.append("Starting balance cannot be negative.")
    if not _is_whole(a.years) or not (1 <= a.years <= 100):
        errors.append("Study length must be a whole number of years from 1 to 100.")
    return errors


def validate_target(t: Target, years: int) -> list[str]:
    errors = []
    if t.kind not in PLAN_KINDS:
        errors.append(f"Unknown plan type '{t.kind}'.")
    if t.kind == "cushion" and t.cushion < 0:
        errors.append("Cushion amount cannot be negative (CAI p.12).")
    if t.kind == "threshold" and not (0 <= t.min_percent <= MAX_MIN_PERCENT):
        errors.append("Minimum percent funded must be between 0% and 200%.")
    if t.kind == "full":
        y = t.full_funding_year
        if y is None or not _is_whole(y) or not (1 <= y <= years):
            errors.append(f"Full-funding target year must be a whole number from 1 to {years}.")
    return errors


def validate_components(df: pd.DataFrame) -> list[str]:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        return [f"Missing column(s): {', '.join(missing)}."]
    if len(df) == 0:
        return ["The component table is empty."]

    errors = []
    for i, row in df.reset_index(drop=True).iterrows():
        name = str(row["component"]).strip() if pd.notna(row["component"]) else ""
        where = f"Row {i + 1}" + (f" ({name})" if name else "")
        if not name:
            errors.append(f"{where}: component name is blank.")
        vals = {}
        for col, label in (
            ("cost_today", "cost today"),
            ("useful_life", "useful life"),
            ("years_left", "years left"),
        ):
            v = pd.to_numeric(row[col], errors="coerce")
            if pd.isna(v):
                errors.append(f"{where}: {label} is blank or not a number.")
            vals[col] = v
        cost, ul, yl = vals["cost_today"], vals["useful_life"], vals["years_left"]
        if pd.notna(cost) and cost < 0:
            errors.append(f"{where}: cost today cannot be negative.")
        if pd.notna(ul):
            if not _is_whole(ul):
                errors.append(f"{where}: useful life must be a whole number of years (got {ul}).")
            elif ul < 1:
                errors.append(f"{where}: useful life must be at least 1 year.")
        if pd.notna(yl):
            if not _is_whole(yl):
                errors.append(f"{where}: years left must be a whole number (got {yl}).")
            elif yl < 0:
                errors.append(f"{where}: years left cannot be negative (CAI p.6).")
        if pd.notna(ul) and pd.notna(yl) and yl > ul:
            errors.append(f"{where}: years left ({yl:g}) is above useful life ({ul:g}).")
    return errors


def _arrays(df: pd.DataFrame):
    cost = pd.to_numeric(df["cost_today"]).to_numpy(dtype=float)
    ul = pd.to_numeric(df["useful_life"]).to_numpy(dtype=int)
    yl = pd.to_numeric(df["years_left"]).to_numpy(dtype=int)
    return cost, ul, yl


def _check_inputs(df: pd.DataFrame, a: Assumptions) -> None:
    errors = validate_components(df) + validate_assumptions(a)
    if errors:
        raise ValueError("Invalid inputs:\n- " + "\n- ".join(errors))


# --------------------------------------------------------------------------
# Component schedules (rows = years 0..N, columns = components)
# --------------------------------------------------------------------------
def replacement_matrix(df: pd.DataFrame, years: int) -> np.ndarray:
    """True where a component is replaced in year y (y = 1..N).

    Replaced in year y if y >= years_left and (y - years_left) % useful_life == 0.
    Year 0 is never a spending year (see module conventions; CAI p.6 RUL = 0).
    """
    _, ul, yl = _arrays(df)
    y = np.arange(years + 1)[:, None]
    mask = (y >= yl) & ((y - yl) % ul == 0)
    mask[0, :] = False
    return mask


def inflation_factors(a: Assumptions) -> np.ndarray:
    """(1 + inflation)^y for y = 0..N; costs are current costs (CAI p.6)."""
    return (1.0 + a.inflation) ** np.arange(a.years + 1)


def spending_matrix(df: pd.DataFrame, a: Assumptions) -> np.ndarray:
    """Spending by year and component: cost today x (1 + inflation)^y."""
    cost, _, _ = _arrays(df)
    return replacement_matrix(df, a.years) * cost[None, :] * inflation_factors(a)[:, None]


def effective_age_matrix(df: pd.DataFrame, years: int) -> np.ndarray:
    """Effective age at the end of year y.

    CAI p.9-10: effective age = useful life - remaining useful life.
    Before the first replacement: useful_life - (years_left - y).
    From the first replacement on: (y - years_left) % useful_life
    (0 at the end of a replacement year).
    """
    _, ul, yl = _arrays(df)
    y = np.arange(years + 1)[:, None]
    return np.where(y < yl, ul - (yl - y), (y - yl) % ul)


def ffb_matrix(df: pd.DataFrame, a: Assumptions) -> np.ndarray:
    """Fully funded balance by year and component.

    CAI p.9: FFB = current cost x effective age / useful life.
    CAI p.10-11 (Figs. 4-5): future-year FFB uses that year's inflated cost
    and that year's effective age.
    """
    cost, ul, _ = _arrays(df)
    return cost[None, :] * inflation_factors(a)[:, None] * effective_age_matrix(df, a.years) / ul[None, :]


# --------------------------------------------------------------------------
# Linear form of the balance and the direct solve
# --------------------------------------------------------------------------
def linear_coefficients(spending: np.ndarray, a: Assumptions) -> tuple[np.ndarray, np.ndarray]:
    """Ending balance in year y is A_y + c1 x B_y, where c1 is the year 1 contribution.

    A_0 = starting balance, A_y = A_(y-1) x (1 + interest) - spending_y
    B_0 = 0,                B_y = B_(y-1) x (1 + interest) + (1 + increase)^(y-1)
    """
    n = a.years
    A = np.zeros(n + 1)
    B = np.zeros(n + 1)
    A[0] = a.starting_balance
    for y in range(1, n + 1):
        A[y] = A[y - 1] * (1 + a.interest) - spending[y]
        B[y] = B[y - 1] * (1 + a.interest) + (1 + a.contribution_increase) ** (y - 1)
    return A, B


def target_balances(t: Target, ffb_total: np.ndarray, years: int) -> np.ndarray:
    """Minimum ending balance required in each year (index 0 = year 0, not constrained)."""
    y = np.arange(years + 1)
    if t.kind == "baseline":
        T = np.zeros(years + 1)
    elif t.kind == "cushion":
        T = np.full(years + 1, float(t.cushion))
    elif t.kind == "threshold":
        # Needed balance = target percent x FFB_y; never below $0 (CAI p.12).
        T = np.maximum(t.min_percent * ffb_total, 0.0)
    elif t.kind == "full":
        # $0 floor until the target year, then 100% of FFB (CAI p.13).
        T = np.where(y >= t.full_funding_year, ffb_total, 0.0)
    else:
        raise ValueError(f"Unknown plan type '{t.kind}'.")
    T = T.astype(float)
    T[0] = np.nan
    return T


def solve_contribution(A: np.ndarray, B: np.ndarray, T: np.ndarray) -> tuple[float, int | None, float]:
    """Smallest c1 with A_y + c1 x B_y >= T_y for every year y >= 1.

    B_y > 0 for y >= 1, so the condition is c1 >= (T_y - A_y) / B_y; the answer
    is the maximum of that ratio over the years, and the year where it is
    reached is the tightest year. Solved directly, no trial and error.

    Contributions cannot be negative: if the target is met without any
    contribution, c1 is 0 and the tightest year is None. Also returns the
    unclamped value for reference.
    """
    ratios = (T[1:] - A[1:]) / B[1:]
    k = int(np.argmax(ratios))
    raw = float(ratios[k])
    if raw <= 0:
        return 0.0, None, raw
    return raw, k + 1, raw


# --------------------------------------------------------------------------
# Projection and plan results
# --------------------------------------------------------------------------
def project(df: pd.DataFrame, a: Assumptions, c1: float, target: Target | None = None) -> pd.DataFrame:
    """Year-by-year table, simulated forward year by year (independent of A and B).

    Interest in year y      = last year's ending balance x interest rate
    Contribution in year y  = c1 x (1 + contribution increase)^(y - 1)
    Ending balance in year y = last balance + contribution + interest - spending
    """
    _check_inputs(df, a)
    n = a.years
    spend = spending_matrix(df, a).sum(axis=1)
    ffb = ffb_matrix(df, a).sum(axis=1)
    A, B = linear_coefficients(spend, a)

    contrib = np.zeros(n + 1)
    interest = np.zeros(n + 1)
    balance = np.zeros(n + 1)
    balance[0] = a.starting_balance
    for y in range(1, n + 1):
        contrib[y] = c1 * (1 + a.contribution_increase) ** (y - 1)
        interest[y] = balance[y - 1] * a.interest
        balance[y] = balance[y - 1] + contrib[y] + interest[y] - spend[y]

    with np.errstate(divide="ignore", invalid="ignore"):
        pct = np.where(ffb > 0, balance / ffb, np.nan)  # CAI p.9 step 3

    table = pd.DataFrame(
        {
            "year": np.arange(n + 1),
            "contribution": contrib,
            "interest": interest,
            "spending": spend,
            "ending_balance": balance,
            "ffb": ffb,
            "percent_funded": pct,
            "A": A,
            "B": B,
        }
    )
    if a.first_calendar_year is not None:
        table.insert(1, "calendar_year", a.first_calendar_year - 1 + table["year"])
    if target is not None:
        table["target_balance"] = target_balances(target, ffb, n)
    return table


@dataclass
class PlanResult:
    target: Target
    contribution_year1: float
    tightest_year: int | None
    unclamped_contribution: float
    table: pd.DataFrame
    percent_funded_today: float
    lowest_balance: float
    lowest_balance_year: int
    target_met: bool
    linear_ok: bool
    max_linear_error: float
    messages: list[str] = field(default_factory=list)

    @property
    def check_passed(self) -> bool:
        return self.target_met and self.linear_ok

    def percent_funded_in(self, year: int) -> float:
        t = self.table
        return float(t.loc[t["year"] == year, "percent_funded"].iloc[0]) if year in set(t["year"]) else float("nan")

    # Totals over years 1..N in nominal (as-paid) dollars: dollars of different
    # years are added without discounting. They satisfy
    # starting balance + contributions + interest - spending = final balance.
    def _total(self, col: str) -> float:
        return float(self.table.loc[self.table["year"] >= 1, col].sum())

    @property
    def total_contributions(self) -> float:
        return self._total("contribution")

    @property
    def total_interest(self) -> float:
        return self._total("interest")

    @property
    def total_spending(self) -> float:
        return self._total("spending")


def solve_plan(df: pd.DataFrame, a: Assumptions, target: Target) -> PlanResult:
    """Solve one plan. All plans share this function; only the target differs."""
    _check_inputs(df, a)
    t_errors = validate_target(target, a.years)
    if t_errors:
        raise ValueError("Invalid target:\n- " + "\n- ".join(t_errors))

    spend = spending_matrix(df, a).sum(axis=1)
    ffb = ffb_matrix(df, a).sum(axis=1)
    A, B = linear_coefficients(spend, a)
    T = target_balances(target, ffb, a.years)
    c1, tightest, raw = solve_contribution(A, B, T)

    table = project(df, a, c1, target)
    bal = table["ending_balance"].to_numpy()

    # Check 1: target met in every projected year.
    shortfall = T[1:] - bal[1:]
    target_met = bool(np.all(shortfall <= TOL * max(1.0, np.nanmax(np.abs(T[1:])))))
    # Check 2: the simulated balance equals A_y + c1 x B_y.
    lin_err = float(np.max(np.abs(bal - (A + c1 * B))))
    linear_ok = lin_err <= 0.01

    k = int(np.argmin(bal[1:])) + 1
    messages = []
    if tightest is None:
        messages.append("The starting balance meets this target with no contributions; year 1 contribution set to $0.")
    if ffb[0] == 0:
        messages.append("Total FFB today is $0, so percent funded today is undefined.")

    return PlanResult(
        target=target,
        contribution_year1=c1,
        tightest_year=tightest,
        unclamped_contribution=raw,
        table=table,
        percent_funded_today=float(table["percent_funded"].iloc[0]),
        lowest_balance=float(bal[k]),
        lowest_balance_year=k,
        target_met=target_met,
        linear_ok=linear_ok,
        max_linear_error=lin_err,
        messages=messages,
    )


def component_schedule(df: pd.DataFrame, a: Assumptions) -> pd.DataFrame:
    """Inflated spending by component (rows) and year (columns 1..N)."""
    m = spending_matrix(df, a)[1:].T
    cols = list(range(1, a.years + 1))
    out = pd.DataFrame(m, columns=cols)
    out.insert(0, "component", df["component"].to_numpy())
    return out


def summary_today(df: pd.DataFrame, a: Assumptions) -> dict:
    """Totals at year 0: cost today, FFB, percent funded (CAI p.9)."""
    _check_inputs(df, a)
    ffb0 = float(ffb_matrix(df, a)[0].sum())
    cost = float(pd.to_numeric(df["cost_today"]).sum())
    return {
        "total_cost_today": cost,
        "total_ffb_today": ffb0,
        "percent_funded_today": a.starting_balance / ffb0 if ffb0 > 0 else float("nan"),
    }
