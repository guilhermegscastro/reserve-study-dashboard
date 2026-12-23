"""Shared Streamlit UI for the Reserve Study Dashboard: state, sidebar,
formatting and the plan-page renderer. Calculations live in engine.py.
Educational model, not a certified reserve study."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

import charts
import engine
import report

ROOT = Path(__file__).resolve().parent

# --------------------------------------------------------------------------
# Datasets and their default assumptions
# --------------------------------------------------------------------------
DATASETS = {
    "Sample Waterfront Condominium": dict(
        path=ROOT / "data" / "components.csv",
        source="48 components adapted from a published sample reserve study (see docs/data_source.md).",
        starting_balance=1_004_709, inflation=3.3, interest=2.7, contribution_increase=3.3,
        years=30, first_year=2026, cushion=500_000, goal_type="Full funding by a target year",
        min_percent=30.0, full_funding_year=20,
    ),
    "Harbor View Condominium (invented test fixture)": dict(
        path=ROOT / "tests" / "fixtures" / "harbor_view.csv",
        source="Invented 9-component fixture used by the test suite.",
        starting_balance=300_000, inflation=3.0, interest=1.0, contribution_increase=3.0,
        years=30, first_year=2026, cushion=100_000, goal_type="Minimum percent funded every year",
        min_percent=30.0, full_funding_year=10,
    ),
}
GOAL_TYPES = ["Minimum percent funded every year", "Full funding by a target year"]
WIDGET_KEYS = [
    "starting_balance", "inflation", "interest", "contribution_increase", "years", "first_year",
    "cushion", "goal_type", "min_percent", "full_funding_year",
]
NEW_DATASET = "New dataset (blank)"
# Assumptions a blank dataset starts with (all editable in the sidebar).
DEFAULT_SETTINGS = dict(
    starting_balance=0, inflation=3.0, interest=1.0, contribution_increase=3.0, years=30,
    first_year=date.today().year + 1, cushion=100_000, goal_type="Full funding by a target year",
    min_percent=30.0, full_funding_year=20,
)
BLANK_COLUMNS = {
    "line_item": "object", "category": "object", "component": "object", "quantity": "float64",
    "unit": "object", "unit_cost": "float64", "cost_today": "float64", "useful_life": "float64",
    "years_left": "float64", "notes": "object",
}
_BAD_NAME_CHARS = set('<>:"/\\|?*')

ss = st.session_state


# --------------------------------------------------------------------------
# User datasets: one CSV (components) + one JSON (sidebar settings) per dataset,
# saved in data/user/ (git-ignored: it may hold a real association's data).
# --------------------------------------------------------------------------
def user_dir() -> Path:
    return Path(os.environ.get("RESERVE_DASHBOARD_USER_DIR", ROOT / "data" / "user"))


def user_datasets() -> list[str]:
    d = user_dir()
    return sorted((p.stem for p in d.glob("*.csv")), key=str.lower) if d.is_dir() else []


# Built-in datasets are part of the project (the tests and README use their
# files), so deleting one only hides it from the list; the files stay.
def _hidden_file() -> Path:
    return user_dir() / "hidden_builtins.txt"  # .txt: can never clash with a dataset's .csv/.json


def hidden_builtins() -> list[str]:
    if PUBLIC_MODE:
        return []
    p = _hidden_file()
    if not p.exists():
        return []
    names = {ln.strip() for ln in p.read_text(encoding="utf-8").splitlines()}
    return [n for n in DATASETS if n in names]


def _write_hidden(names: list[str]) -> None:
    p = _hidden_file()
    if names:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(names) + "\n", encoding="utf-8")
    else:
        p.unlink(missing_ok=True)


# Set RESERVE_PUBLIC=1 on a shared deployment: nothing is written to or read from data/user/, because
# visitors would share one disk. Edits still work in the session; they just can't be saved.
PUBLIC_MODE = os.environ.get("RESERVE_PUBLIC", "").lower() in ("1", "true", "yes")


def dataset_options() -> list[str]:
    hidden = hidden_builtins()
    users = [] if PUBLIC_MODE else user_datasets()
    return [n for n in DATASETS if n not in hidden] + users + [NEW_DATASET]


def is_user_dataset(name: str) -> bool:
    return name not in DATASETS and name != NEW_DATASET


TEXT_COLUMNS = ["line_item", "category", "component", "unit", "notes", "useful_life_printed",
                "remaining_life_printed"]
NUMBER_COLUMNS = ["quantity", "unit_cost", "cost_today", "useful_life", "years_left"]


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Give every known column the type its editor column expects. A text column
    saved blank reads back from CSV as numbers (all NaN), which the editor rejects."""
    df = df.copy()
    for c in TEXT_COLUMNS:
        if c in df.columns and df[c].dtype != object:
            df[c] = df[c].astype("string")
    for c in NUMBER_COLUMNS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def dataset_name_error(name: str) -> str | None:
    if not name:
        return "Type a name for the dataset."
    if name in DATASETS or name == NEW_DATASET:
        return f"\"{name}\" is a built-in name. Pick another name."
    if any(ch in _BAD_NAME_CHARS for ch in name) or name.endswith((".", " ")) or len(name) > 80:
        return 'Names cannot contain < > : " / \\ | ? *, end with a dot or space, or exceed 80 characters.'
    return None


def save_dataset(name: str, components: pd.DataFrame, settings: dict) -> Path:
    """Write <name>.csv and <name>.json to the user folder; return the CSV path."""
    err = dataset_name_error(name)
    if err:
        raise ValueError(err)
    d = user_dir()
    d.mkdir(parents=True, exist_ok=True)
    csv_path = d / f"{name}.csv"
    components.to_csv(csv_path, index=False)
    clean = {k: (v.item() if hasattr(v, "item") else v) for k, v in settings.items() if k in WIDGET_KEYS}
    (d / f"{name}.json").write_text(json.dumps(clean, indent=2), encoding="utf-8")
    return csv_path


def delete_dataset(name: str) -> None:
    for ext in (".csv", ".json"):
        (user_dir() / f"{name}{ext}").unlink(missing_ok=True)


def _user_settings(name: str) -> dict:
    out = dict(DEFAULT_SETTINGS)
    p = user_dir() / f"{name}.json"
    if p.exists():
        try:
            saved = json.loads(p.read_text(encoding="utf-8"))
            out.update({k: v for k, v in saved.items() if k in WIDGET_KEYS})
        except (ValueError, OSError):
            pass  # unreadable settings: fall back to defaults, keep the components
    try:  # widgets need exact types: whole dollars and years as int, rates as float
        for k in ("starting_balance", "cushion", "years", "first_year", "full_funding_year"):
            out[k] = int(round(float(out[k])))
        for k in ("inflation", "interest", "contribution_increase", "min_percent"):
            out[k] = float(out[k])
    except (TypeError, ValueError):
        out = dict(DEFAULT_SETTINGS)
    if out["goal_type"] not in GOAL_TYPES:
        out["goal_type"] = DEFAULT_SETTINGS["goal_type"]
    return out


def blank_components() -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in BLANK_COLUMNS.items()})


def load_dataset(name: str) -> None:
    if name in DATASETS:
        spec = DATASETS[name]
        df = pd.read_csv(spec["path"], dtype={"line_item": str})
    elif name == NEW_DATASET:
        spec, df = DEFAULT_SETTINGS, blank_components()
    else:
        spec = _user_settings(name)
        df = pd.read_csv(user_dir() / f"{name}.csv", dtype={"line_item": str})
    df = normalize_columns(df)
    for k in WIDGET_KEYS:
        ss[k] = spec[k]
    ss.components = df
    ss.editor_base = df
    ss.editor_version = ss.get("editor_version", 0) + 1
    ss.loaded_dataset = name
    ss.save_name = name if is_user_dataset(name) else ""


def on_save() -> None:
    name = str(ss.get("save_name", "")).strip()
    err = dataset_name_error(name)
    if not err and name in user_datasets() and name != ss.dataset:
        err = f"A saved dataset named \"{name}\" already exists. Open it from the Dataset list, or pick another name."
    if err:
        ss._flash = ("error", err)
        return
    save_dataset(name, ss.components, {k: ss[k] for k in WIDGET_KEYS})
    replaced = name == ss.dataset
    ss.dataset = name
    ss.loaded_dataset = name  # already on screen: keep the editor and its edits
    ss.save_name = name
    ss._flash = ("success", f"{'Saved changes to' if replaced else 'Saved'} \"{name}\" "
                            f"({len(ss.components)} components) in data/user/.")


def on_delete() -> None:
    name = ss.dataset
    if name in DATASETS:
        _write_hidden(hidden_builtins() + [name])
        msg = f"Removed \"{name}\" from the list. Use Restore built-in datasets to bring it back."
    else:
        delete_dataset(name)
        msg = f"Deleted \"{name}\"."
    ss.dataset = dataset_options()[0]
    load_dataset(ss.dataset)
    ss._flash = ("success", msg)


def on_restore_builtins() -> None:
    names = hidden_builtins()
    _write_hidden([])
    ss._flash = ("success", "Restored: " + ", ".join(f"\"{n}\"" for n in names) + ".")


def on_dataset_change() -> None:
    load_dataset(ss.dataset)


def on_reset() -> None:
    load_dataset(ss.dataset)


def setup() -> None:
    """Run on every script run: state, styling, sidebar, current assumptions."""
    if "dataset" not in ss or ss.dataset not in dataset_options():
        ss.dataset = dataset_options()[0]
    if ss.get("loaded_dataset") != ss.dataset:
        load_dataset(ss.dataset)

    # --------------------------------------------------------------------------
    # Styling (theme colors come from .streamlit/config.toml; this only sets layout)
    # --------------------------------------------------------------------------
    st.markdown(
        """
    <style>
    .block-container {padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1280px;}
    h1 {letter-spacing: -0.01em; margin-bottom: 0.1rem;}
    h3 {margin-top: 1.4rem;}
    .rs-sub {opacity: .72; margin: 0 0 .9rem 0; font-size: .95rem;}
    .rs-banner {border-left: 3px solid #8c8c8c; background: rgba(140,140,140,.10); padding: .55rem .85rem;
                border-radius: 6px; font-size: .86rem; margin: 0 0 1.1rem 0; line-height: 1.45;}
    /* one row of tiles; on narrow screens an even split (3 + 3, then 2 + 2 + 2), never a lone tile */
    .rs-tiles-wrap {container-type: inline-size;}
    .rs-tiles {display: grid; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 12px;
               margin: .2rem 0 .6rem 0;}
    @container (max-width: 860px) {.rs-tiles {grid-auto-flow: row; grid-template-columns: repeat(3, minmax(0, 1fr));}}
    @container (max-width: 480px) {.rs-tiles {grid-template-columns: repeat(2, minmax(0, 1fr));}
                                   .rs-tile:last-child:nth-child(odd) {grid-column: span 2;}}
    /* each tile is a size container: the value shrinks with the tile instead of wrapping */
    .rs-tile {container-type: inline-size; min-width: 0;
              border: 1px solid rgba(140,140,140,.30); border-radius: 10px; padding: .75rem .8rem;
              background: rgba(140,140,140,.05);}
    .rs-tile .lab {font-size: .78rem; opacity: .72;}
    .rs-tile .val {font-size: min(1.45rem, 15cqi); white-space: nowrap; font-weight: 600; line-height: 1.3; margin-top: .15rem;
                   font-variant-numeric: tabular-nums;}
    .rs-tile .sub {font-size: .78rem; opacity: .65; margin-top: .1rem;}
    .rs-pass {color: #0a9a22;} .rs-fail {color: #dc3c3d;}
    </style>
    """,
        unsafe_allow_html=True,
    )

    # --------------------------------------------------------------------------
    # Sidebar: dataset and global assumptions
    # --------------------------------------------------------------------------
    with st.sidebar:
        st.markdown("**Reserve Study Dashboard**")
        st.caption("Educational cash-flow model")
        st.selectbox("Dataset", dataset_options(), key="dataset", on_change=on_dataset_change,
                     help="Your saved datasets are listed after the two built-in ones. Choose "
                          f"\"{NEW_DATASET}\" to start one; save it on the Components page.")

        st.markdown("##### Assumptions")
        st.number_input("Starting balance, end of year 0 ($)", step=10_000, format="%d", key="starting_balance",
                        min_value=-10**9, max_value=10**10)
        c1, c2 = st.columns(2)
        c1.number_input("Inflation (%/yr)", step=0.1, format="%.1f", key="inflation", min_value=-50.0, max_value=50.0)
        c2.number_input("Interest (%/yr)", step=0.1, format="%.1f", key="interest", min_value=-50.0, max_value=50.0,
                        help="Earned on last year's ending balance.")
        c1.number_input("Contribution increase (%/yr)", step=0.1, format="%.1f", key="contribution_increase",
                        min_value=-50.0, max_value=50.0)
        c2.number_input("Study length (years)", step=1, key="years", min_value=1, max_value=100,
                        help="CAI standards require at least 30 years (guide p.6).")
        st.number_input("Year 1 is fiscal year", step=1, key="first_year", min_value=1900, max_value=2200)

        st.markdown("##### Plan targets")
        st.number_input("Safety cushion ($)", step=25_000, format="%d", key="cushion",
                        min_value=-10**9, max_value=10**10)
        st.radio("Funding goal", GOAL_TYPES, key="goal_type")
        c3, c4 = st.columns(2)
        c3.number_input("Minimum funded (%)", step=5.0, format="%.0f", key="min_percent", min_value=0.0,
                        max_value=500.0, disabled=ss.goal_type != GOAL_TYPES[0])
        c4.number_input("Full-funding year", step=1, key="full_funding_year", min_value=1, max_value=100,
                        disabled=ss.goal_type != GOAL_TYPES[1], help="Projection year (1 = first projected year).")
        st.button("Reset to dataset defaults", on_click=on_reset, width="stretch")

    ss["_A"] = engine.Assumptions(
        starting_balance=float(ss.starting_balance),
        inflation=ss.inflation / 100,
        interest=ss.interest / 100,
        contribution_increase=ss.contribution_increase / 100,
        years=int(ss.years),
        first_calendar_year=int(ss.first_year),
    )
    ss["_targets"] = {
        "baseline": engine.Target("baseline"),
        "cushion": engine.Target("cushion", cushion=float(ss.cushion)),
        "goal": (
            engine.Target("threshold", min_percent=ss.min_percent / 100)
            if ss.goal_type == GOAL_TYPES[0]
            else engine.Target("full", full_funding_year=int(ss.full_funding_year))
        ),
    }


def current() -> tuple[engine.Assumptions, dict[str, engine.Target]]:
    """Assumptions and targets for this session (set by setup())."""
    return ss["_A"], ss["_targets"]


PLAN_NAMES = {"baseline": "Baseline", "cushion": "Safety cushion", "goal": "Funding goal"}


def input_errors() -> list[str]:
    A, TARGETS = current()
    errs = engine.validate_components(ss.components) + engine.validate_assumptions(A)
    for t in TARGETS.values():
        errs += engine.validate_target(t, A.years)
    return list(dict.fromkeys(errs))


# --------------------------------------------------------------------------
# Formatting and shared pieces
# --------------------------------------------------------------------------
def money(v: float) -> str:
    v = round(float(v))
    return f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"


def pct(v: float) -> str:
    return "n/a" if v is None or not np.isfinite(v) else f"{v:.1%}"  # CAI p.10: one decimal


def year_label(y: int | None) -> str:
    A, TARGETS = current()
    if y is None:
        return "none"
    return f"Year {y} (FY {A.first_calendar_year - 1 + y})"


def header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f"<p class='rs-sub'>{subtitle}</p>", unsafe_allow_html=True)
    st.markdown(
        "<div class='rs-banner'><b>Educational model, not a certified reserve study.</b> "
        "Results depend on the inputs and simplifying assumptions on the Notes page. Do not use them to set "
        "an association's budget or to show compliance with CAI standards or any statute.</div>",
        unsafe_allow_html=True,
    )


def tiles(items: list[tuple[str, str, str, str | None]]) -> None:
    """items: (label, value, sub, css class for value)."""
    html = "".join(
        f"<div class='rs-tile'><div class='lab'>{lab}</div>"
        f"<div class='val {cls or ''}'>{val}</div><div class='sub'>{sub}</div></div>"
        for lab, val, sub, cls in items
    )
    st.markdown(f"<div class='rs-tiles-wrap'><div class='rs-tiles'>{html}</div></div>", unsafe_allow_html=True)


def stop_if_invalid() -> None:
    errs = input_errors()
    if errs:
        st.error("The plan cannot be calculated until these inputs are fixed:\n\n" + "\n".join(f"- {e}" for e in errs))
        st.page_link("views/components.py", label="Go to Components")
        st.stop()


def all_results() -> dict[str, engine.PlanResult]:
    A, TARGETS = current()
    return {PLAN_NAMES[k]: engine.solve_plan(ss.components, A, t) for k, t in TARGETS.items()}


MONEY_FMT = st.column_config.NumberColumn(format="$%,d")


def year_table(res: engine.PlanResult, show_solver: bool) -> None:
    t = report.plan_table(res)
    if not show_solver:
        t = t.drop(columns=["A_y ($)", "B_y (multiplier)"])
    cfg = {}
    for col in t.columns:
        if "($)" in col:
            t[col] = t[col].round(0)
            cfg[col] = st.column_config.NumberColumn(col, format="$%,d")
        elif "(%)" in col:
            cfg[col] = st.column_config.NumberColumn(col, format="%.1f%%")
        elif "multiplier" in col:
            cfg[col] = st.column_config.NumberColumn(col, format="%.4f")
        else:
            cfg[col] = st.column_config.NumberColumn(col, format="%d")
    st.dataframe(t, hide_index=True, column_config=cfg, width="stretch", height=min(38 * (len(t) + 1), 640))


def export_section(single: tuple[str, engine.PlanResult] | None = None) -> None:
    A, TARGETS = current()
    st.subheader("Export")
    results = all_results()
    today = engine.summary_today(ss.components, A)
    targets = {n: r.target.label for n, r in results.items()}
    sheets = {"Summary": report.summary_table(results, A.years),
              "Assumptions": report.assumptions_table(A, targets, today)}
    if single:
        sheets[single[0]] = report.plan_table(single[1])
    else:
        for n, r in results.items():
            sheets[n] = report.plan_table(r)
    comp = ss.components.copy()
    sheets["Components"] = comp
    sched = engine.component_schedule(ss.components, A)
    sched.columns = ["Component"] + [f"FY {A.first_calendar_year - 1 + y} ($)" for y in sched.columns[1:]]
    sheets["Spending by component"] = sched

    slug = "".join(ch for ch in ss.dataset.lower() if ch.isalnum() or ch == " ").split(" (")[0].replace(" ", "-")
    c1, c2, _ = st.columns([1, 1, 2])
    c1.download_button(
        "Year-by-year table (Excel)",
        data=report.excel_bytes(sheets),
        file_name=f"{slug}-{(single[0] if single else 'all-plans').lower().replace(' ', '-')}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        on_click="ignore", width="stretch",
    )
    c2.download_button(
        "One-page summary (PDF)",
        data=report.pdf_summary(
            f"Reserve funding plans: {ss.dataset}",
            "Educational reserve study model, cash flow method",
            A, today, results,
        ),
        file_name=f"{slug}-summary.pdf", mime="application/pdf", on_click="ignore", width="stretch",
    )
    st.caption("The workbook includes the summary, assumptions, components, the year-by-year table(s) "
               "and spending by component. The PDF covers all three plans on one page.")


# --------------------------------------------------------------------------
# Page: Components
# --------------------------------------------------------------------------
COLUMN_LABELS = {
    "component": st.column_config.TextColumn("Component", width="medium", required=True),
    "quantity": st.column_config.NumberColumn("Quantity", format="%,.0f"),
    "unit": st.column_config.TextColumn("Unit"),
    "unit_cost": st.column_config.NumberColumn("Unit cost ($)", format="$%,.2f", min_value=0),
    "cost_today": st.column_config.NumberColumn("Cost today ($)", format="$%,d", required=True),
    "useful_life": st.column_config.NumberColumn("Useful life (yr)", format="%d", required=True),
    "years_left": st.column_config.NumberColumn("Years left (yr)", format="%d", required=True),
    "line_item": st.column_config.TextColumn("Line", width="small"),
    "useful_life_printed": st.column_config.TextColumn("Life as printed", disabled=True),
    "remaining_life_printed": st.column_config.TextColumn("Remaining as printed", disabled=True),
    "category": st.column_config.TextColumn("Category"),
    "notes": st.column_config.TextColumn("Notes", width="large"),
}


def auto_cost_today(old: pd.DataFrame, new: pd.DataFrame) -> pd.DataFrame:
    """Cost today = quantity x unit cost, for rows where either of them was just edited and both are filled.
    Rows with only Cost today typed in are left alone, as are untouched rows."""
    if not {"quantity", "unit_cost", "cost_today"} <= set(new.columns) or not {"quantity", "unit_cost"} <= set(old.columns):
        return new
    q = pd.to_numeric(new["quantity"], errors="coerce")
    u = pd.to_numeric(new["unit_cost"], errors="coerce")
    n_old = len(old)
    if len(new) < n_old:
        return new  # rows deleted: nothing was edited in place
    oq = pd.to_numeric(old["quantity"], errors="coerce").reindex(new.index)
    ou = pd.to_numeric(old["unit_cost"], errors="coerce").reindex(new.index)
    changed = ~((q == oq) | (q.isna() & oq.isna())) | ~((u == ou) | (u.isna() & ou.isna()))
    target = changed & q.notna() & u.notna()
    if not target.any():
        return new
    calc = (q * u).round(2)
    cur = pd.to_numeric(new["cost_today"], errors="coerce")
    target &= ~((cur - calc).abs() < 0.005)
    if not target.any():
        return new
    out = new.copy()
    out.loc[target, "cost_today"] = calc[target]
    return out


def page_components() -> None:
    A, TARGETS = current()
    header("Components", "The component inventory and the global assumptions every plan shares. Edit any cell; "
           "all pages update immediately.")
    flash = ss.pop("_flash", None)
    if flash:
        (st.success if flash[0] == "success" else st.error)(flash[1])
    if ss.dataset == NEW_DATASET:
        st.info("**New dataset.** Click the empty row of the table (or the + in its toolbar, top right) to add a "
                "component, or copy rows from Excel and paste them into the first cell. Required for each row: Component, Cost today, Useful life and Years "
                "left. Set the assumptions in the sidebar, then save the dataset at the bottom of this page.")
    summary = st.container()  # filled after the editor so it reflects this run's edits

    # A fresh editor (after visiting another page) starts from the latest edits.
    key = f"editor_{ss.editor_version}"
    if key not in ss:
        ss.editor_base = ss.components
    st.subheader("Component inventory")
    edited = st.data_editor(
        ss.editor_base, key=key, num_rows="dynamic", hide_index=True, width="stretch", height=520,
        column_config={c: v for c, v in COLUMN_LABELS.items() if c in ss.editor_base.columns},
        column_order=[c for c in COLUMN_LABELS if c in ss.editor_base.columns],
    )
    edited = edited.reset_index(drop=True)
    filled = auto_cost_today(ss.components, edited)
    ss.components = filled
    if filled is not edited:  # Cost today was filled in: show it in the table
        ss.editor_base = filled
        ss.editor_version += 1
        st.rerun()

    errs = input_errors()
    with summary:
        if errs:
            st.error(f"{len(errs)} input problem(s) to fix:\n\n" + "\n".join(f"- {e}" for e in errs))
            tiles([
                ("Components", f"{len(ss.components)}", "rows in the inventory", None),
                ("Total cost today", money(pd.to_numeric(ss.components.get("cost_today"), errors="coerce").sum()),
                 "current cost, all components", None),
                ("Fully funded balance today", "n/a", "fix inputs first", None),
                ("Percent funded today", "n/a", "fix inputs first", None),
                ("Input check", "Failed", f"{len(errs)} problem(s) listed above", "rs-fail"),
            ])
        else:
            today = engine.summary_today(ss.components, A)
            tiles([
                ("Components", f"{len(ss.components)}", "rows in the inventory", None),
                ("Total cost today", money(today["total_cost_today"]), "current cost, all components", None),
                ("Fully funded balance today", money(today["total_ffb_today"]), "cost x effective age / life", None),
                ("Percent funded today", pct(today["percent_funded_today"]), "starting balance / FFB", None),
                ("Input check", "Passed", "lives whole, years left within life", "rs-pass"),
            ])
    st.caption("The model uses Cost today, Useful life and Years left. Enter Quantity and Unit cost and Cost today "
               "is calculated for you (quantity x unit cost); or leave them blank and type Cost today directly "
               "(CAI guide p.8 requires measurements to be disclosed). Years left = 0 means the "
               "component was replaced in year 0 and is already paid from the starting balance.")
    st.download_button("Download table (CSV)", ss.components.to_csv(index=False).encode(), "components.csv",
                       "text/csv", on_click="ignore")
    save_section(errs)


def save_section(errs: list[str]) -> None:
    if PUBLIC_MODE:
        st.caption("This is a public demo, so datasets can't be saved here. Your edits last for this session; "
                   "use Download table (CSV) to keep them, or run the app locally to save datasets.")
        return
    st.subheader("Save or delete dataset")
    st.caption("Saves the component table and the sidebar assumptions to data/user/ on this computer. Saved "
               "datasets appear in the Dataset list next time you open the dashboard. The folder is excluded "
               "from git, so your data is never committed.")
    if "save_name" not in ss:  # widget state is dropped while another page is shown
        ss.save_name = ss.dataset if is_user_dataset(ss.dataset) else ""
    c1, c2, c3 = st.columns([2, 1, 1], vertical_alignment="bottom")
    c1.text_input("Dataset name", key="save_name", max_chars=80, placeholder="e.g. Oak Ridge Townhomes")
    label = "Save changes" if is_user_dataset(ss.dataset) and ss.get("save_name", "").strip() == ss.dataset \
        else "Save as new dataset"
    c2.button(label, on_click=on_save, type="primary", width="stretch")
    if ss.dataset != NEW_DATASET:
        with c3.popover("Delete dataset", width="stretch"):
            if ss.dataset in DATASETS:
                st.markdown(f"Remove **{ss.dataset}** from the Dataset list? It comes with the dashboard, so "
                            "its file is kept and you can bring it back with **Restore built-in datasets**.")
            else:
                st.markdown(f"Delete **{ss.dataset}** and its saved file? This cannot be undone.")
            st.button("Yes, delete it", on_click=on_delete, key="confirm_delete")
    if errs:
        st.caption("You can save now and finish later; the plans are calculated once the input problems "
                   "above are fixed.")
    hidden = hidden_builtins()
    if hidden:
        st.button(f"Restore built-in datasets ({len(hidden)} removed)", on_click=on_restore_builtins)


# --------------------------------------------------------------------------
# Plan pages (one renderer; plans differ only in the target)
# --------------------------------------------------------------------------
def plan_page(key: str) -> None:
    A, TARGETS = current()
    t = TARGETS[key]
    if key == "baseline":
        header("Baseline", "Smallest year 1 contribution that keeps the year-end reserve balance at or above $0 "
               "in every year (CAI guide p.12, baseline funding).")
    elif key == "cushion":
        header("Safety cushion", f"Smallest year 1 contribution that keeps the balance at or above "
               f"{money(t.cushion)} in every year (CAI guide p.12, threshold funding in dollars).")
    elif t.kind == "threshold":
        header("Funding goal", f"Smallest year 1 contribution that keeps percent funded at or above "
               f"{t.min_percent:.0%} at the end of every year, with the balance never below $0 "
               f"(CAI guide p.12, threshold funding in percent funded).")
    else:
        header("Funding goal", f"Smallest year 1 contribution that keeps the balance at or above $0 until "
               f"{year_label(t.full_funding_year)}, then at or above 100% of the fully funded balance in every "
               f"later year (CAI guide p.13, full funding).")
    stop_if_invalid()

    res = engine.solve_plan(ss.components, A, t)
    tab = res.table
    status_sub = (f"target met in all {A.years} years"
                  if res.check_passed else "see details below")
    tiles([
        ("Year 1 contribution", money(res.contribution_year1),
         f"then +{A.contribution_increase:.1%} per year", None),
        ("Total contributions", money(res.total_contributions),
         f"years 1–{A.years}, nominal $", None),
        ("Tightest year", year_label(res.tightest_year).split(" (")[0] if res.tightest_year else "none",
         f"FY {A.first_calendar_year - 1 + res.tightest_year} sets the contribution" if res.tightest_year
         else "no contribution needed", None),
        ("Percent funded today", pct(res.percent_funded_today), "year 0, fiscal year end", None),
        ("Lowest balance", money(res.lowest_balance), year_label(res.lowest_balance_year), None),
        ("Check status", "Passed" if res.check_passed else "Failed", status_sub,
         "rs-pass" if res.check_passed else "rs-fail"),
    ])
    for m in res.messages:
        st.info(m)

    target_name = {"baseline": "Target: $0", "cushion": f"Target: {money(t.cushion)}",
                   "threshold": f"Target: {t.min_percent:.0%} of FFB", "full": "Target: $0, then 100% of FFB"}[t.kind]
    st.subheader("Reserve balance, contributions and expenditures ($)")
    shown = st.pills("Show on chart", charts.SERIES, selection_mode="multi", default=charts.SERIES,
                     key=f"series_{key}")
    st.plotly_chart(
        charts.balance_chart(tab, target_name, res.tightest_year,
                             break_at=t.full_funding_year if t.kind == "full" else None, show=shown),
        width="stretch", theme="streamlit",
    )
    if not shown:
        st.caption("Pick at least one series above to draw the chart.")

    st.subheader("Percent funded at year end (%)")
    if t.kind == "threshold":
        tp = pd.Series(np.where(tab["year"] >= 1, t.min_percent, np.nan))
        label = f"Minimum {t.min_percent:.0%}"
    elif t.kind == "full":
        tp = pd.Series(np.where(tab["year"] >= t.full_funding_year, 1.0, np.nan))
        label = "100% from target year"
    else:
        tp, label = None, None
    st.plotly_chart(charts.percent_chart(tab, tp, label), width="stretch", theme="streamlit")

    with st.expander("Year-by-year table", expanded=False):
        show_solver = st.toggle("Show solver columns (A_y, B_y)", value=False, key=f"solver_{key}")
        year_table(res, show_solver)
        st.caption(
            f"Check: the simulated ending balance equals A_y + c1 x B_y in every year (largest difference "
            f"{money(res.max_linear_error) if res.max_linear_error >= 0.5 else '< $0.01'}). "
            f"c1 = max over years of (target_y - A_y) / B_y"
            + (f", reached in year {res.tightest_year}." if res.tightest_year else "; below $0, so set to $0.")
        )
    export_section((PLAN_NAMES[key], res))


def page_baseline() -> None:
    plan_page("baseline")


def page_cushion() -> None:
    plan_page("cushion")


def page_goal() -> None:
    plan_page("goal")


# --------------------------------------------------------------------------
# Page: Compare
# --------------------------------------------------------------------------
def page_compare() -> None:
    A, TARGETS = current()
    header("Compare", "The three plans side by side, on the same components and assumptions.")
    stop_if_invalid()
    results = all_results()
    summary = report.summary_table(results, A.years)
    summary = summary.rename(columns=lambda c: c.replace("Funded, year ", "Yr ").replace("Lowest balance year", "Lowest yr")
                             .replace("Year 1 contribution", "Year 1 contrib."))
    summary = summary.rename(columns={"Tightest year": "Tightest yr",
                                      f"Total contributions, years 1-{A.years} ($)": "Total contrib. ($)",
                                      f"Total interest, years 1-{A.years} ($)": "Total interest ($)",
                                      "Lowest balance ($)": "Lowest ($)"})
    targets_text = "; ".join(f"**{p}**: {t}" for p, t in zip(summary["Plan"], summary["Target"]))
    summary = summary.drop(columns=["Target", "Lowest yr"])  # lowest-balance year: on plan pages and in Excel
    cfg = {}
    for col in summary.columns:
        if "($)" in col:
            summary[col] = summary[col].round(0)
            cfg[col] = st.column_config.NumberColumn(col, format="$%,d")
        elif "(%)" in col:
            cfg[col] = st.column_config.NumberColumn(col, format="%.1f%%", width="small")
        elif col in ("Tightest yr", "Lowest yr", "Check"):
            cfg[col] = st.column_config.TextColumn(col, width="small")
    st.dataframe(summary, hide_index=True, column_config=cfg, width="stretch")
    st.caption(f"Targets: {targets_text}. Totals cover years 1–{A.years} in nominal dollars (not discounted). "
               f"Yr columns show percent funded at the end of that projection year.")

    st.subheader("Reserve balance at year end ($)")
    st.plotly_chart(charts.compare_balance_chart({n: r.table for n, r in results.items()}),
                    width="stretch", theme="streamlit")
    st.subheader("Yearly reserve spending, inflated ($)")
    st.caption("Spending is the same for every plan; only contributions differ.")
    st.plotly_chart(charts.spending_chart(next(iter(results.values())).table),
                    width="stretch", theme="streamlit")
    export_section()


# --------------------------------------------------------------------------
# Page: Notes
# --------------------------------------------------------------------------
def page_notes() -> None:
    A, TARGETS = current()
    header("Notes", "Method, assumptions, limits and references.")
    st.markdown(NOTES.format(
        inflation=f"{A.inflation:.1%}", interest=f"{A.interest:.1%}", incr=f"{A.contribution_increase:.1%}",
        years=A.years, start=money(A.starting_balance), fy1=A.first_calendar_year, fy0=A.first_calendar_year - 1,
    ))


NOTES = r"""
### What this is
An educational, cash-flow reserve funding model built to show the mechanics of a reserve study. It is **not a
certified reserve study** and is not prepared by a credentialed reserve specialist. It makes **no claim of
compliance** with CAI's Reserve Study Standards or with any statute (for example Florida SIRS requirements).

The terms follow *An Explanation of CAI's Reserve Study Standards* (Community Associations Institute, 2025),
cited below as "CAI guide" with page numbers. The guide is copyrighted and is not included in this repository.

### Disclosures used in this run
| Item | Value |
|---|---|
| Inflation (applied to current costs) | {inflation} per year (CAI guide p.14 requires interest and inflation to be disclosed, even if zero) |
| Interest on reserves | {interest} per year, earned on last year's ending balance |
| Contribution increase | {incr} per year |
| Projection length | {years} years (CAI guide p.6 and p.15: at least 30 years) |
| Starting balance | {start} at the end of year 0 (FY {fy0}); year 1 = FY {fy1} |
| Percent funded timing | End of each fiscal year, after that year's replacements (CAI guide p.9: state first or last day) |
| Measurements and quantities | Shown in the Components table (CAI guide p.8, disclosure #10) |

### Method (cash flow method, CAI guide pp.14-15)
All plans pool the reserves into one balance and use the same equations; they differ only in the target.

- **Replacement year.** A component is replaced in year *y* if *y* >= years left and (*y* - years left) is a
  multiple of its useful life. Year 0 has no spending: years left = 0 means the component was replaced in year 0
  and is already paid from the starting balance (CAI guide p.6: RUL 0 is the current budget year; RUL is never negative).
- **Spending** in year *y* = cost today x (1 + inflation)^*y*, summed over components replaced that year.
  Costs in the inventory are current costs (CAI guide p.6).
- **Interest** in year *y* = last year's ending balance x interest rate.
- **Contribution** in year *y* = year 1 contribution x (1 + contribution increase)^(*y* - 1).
- **Ending balance** in year *y* = last year's ending balance + contribution + interest - spending.
- **Fully funded balance (FFB)** of a component = cost today x (1 + inflation)^*y* x effective age / useful life
  (CAI guide p.9, and pp.10-11 for future years). Effective age = useful life - (years left - *y*) before the first
  replacement, then (*y* - years left) mod useful life, so it is 0 at the end of a replacement year.
- **Percent funded** = ending balance / total FFB at year end (CAI guide p.9), shown to one decimal (p.10).

### Solving the year 1 contribution directly
The ending balance is linear in the year 1 contribution *c1*: balance_y = A_y + c1 x B_y, with
A_0 = starting balance, A_y = A_(y-1) x (1 + interest) - spending_y, B_0 = 0 and
B_y = B_(y-1) x (1 + interest) + (1 + contribution increase)^(y-1). The smallest *c1* that keeps the balance at
or above a target T_y in every year is the **maximum over years of (T_y - A_y) / B_y**; the year where that
maximum occurs is the **tightest year**. No trial and error is used. If the maximum is below zero the
starting balance already meets the target and the contribution is set to $0.

Each plan page runs two checks: the target is met in every year, and the simulated balance equals A_y + c1 x B_y.

### Funding goals (CAI guide pp.12-13)
| Plan | Target T_y | CAI term |
|---|---|---|
| Baseline | $0 in every year | Baseline funding (p.12) |
| Safety cushion | the cushion amount in every year | Threshold funding, dollar form (p.12) |
| Funding goal, minimum percent | minimum % x FFB_y in every year (and never below $0) | Threshold funding, percent-funded form (p.12) |
| Funding goal, full funding | $0 before the target year, 100% x FFB_y from the target year on | Full funding (p.13) |

CAI describes full funding as drawing the reserves "smoothly to the 100 percent level within the years projected"
(p.13), so this model reaches 100% by a target year rather than in year 1. A percent threshold of exactly 100% in
every year would be called full funding by CAI (p.12).

### Assumptions and limits
- One inflation rate and one interest rate for all years and all components; no taxes on interest.
- Contributions grow at one fixed rate; real plans often use uneven steps. Because one year sets the whole
  plan, a tight early year (for example a large project in year 1) can force a contribution that overfunds
  the reserves later. Compare the tightest year with the rest of the percent funded line before reading a plan.
- Costs, lives and remaining lives are taken as given; no condition assessment is modelled.
- Percent funded is measured at year end, after replacements. CAI's worked figures use the start of the year,
  so a component due that year shows full FFB there and $0 here (both are allowed with disclosure, p.9).
- Components with lives longer than the projection contribute to FFB but have no spending inside it (CAI guide p.8, note 2).
- The component method (CAI guide pp.14-15) is not implemented.
- The sample data is adapted from a published sample report whose unit costs are illustrative only;
  see `docs/data_source.md` for how it was transcribed and checked.

### References
- Community Associations Institute, *An Explanation of CAI's Reserve Study Standards* (2025): component selection
  (p.5), useful and remaining life (p.6), percent funded and FFB (pp.9-11), funding goals (pp.12-13),
  component and cash flow methods (pp.14-15).
- Source code: `engine.py` (calculations, with the same page citations in comments) and `tests/` (pytest).
"""

