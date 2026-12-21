"""Excel and one-page PDF exports (no Streamlit, so they can be tested)."""

from __future__ import annotations

import io
import math
from datetime import date

import pandas as pd
from fpdf import FPDF
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import engine

DISCLAIMER = (
    "Educational model, not a certified reserve study. Results depend on the inputs and "
    "simplifying assumptions shown here and must not be used to set an association's budget "
    "or to show compliance with CAI standards or any statute (for example Florida SIRS)."
)


# --------------------------------------------------------------------------
# Tables with export-friendly headers (units in every header)
# --------------------------------------------------------------------------
def plan_table(res: engine.PlanResult) -> pd.DataFrame:
    t = res.table
    out = pd.DataFrame({"Year": t["year"]})
    if "calendar_year" in t:
        out["Fiscal year"] = t["calendar_year"]
    out["Contribution ($)"] = t["contribution"]
    out["Interest ($)"] = t["interest"]
    out["Spending ($)"] = t["spending"]
    out["Ending balance ($)"] = t["ending_balance"]
    out["Target balance ($)"] = t["target_balance"]
    out["Fully funded balance ($)"] = t["ffb"]
    out["Percent funded (%)"] = t["percent_funded"] * 100
    out["A_y ($)"] = t["A"]
    out["B_y (multiplier)"] = t["B"]
    return out


def summary_table(results: dict[str, engine.PlanResult], years: int) -> pd.DataFrame:
    marks = [y for y in (1, 10, 20, 30) if y <= years]
    rows = []
    for name, r in results.items():
        t = r.table
        row = {
            "Plan": name,
            "Target": r.target.description,
            "Year 1 contribution ($)": r.contribution_year1,
            f"Total contributions, years 1-{years} ($)": r.total_contributions,
            f"Total interest, years 1-{years} ($)": r.total_interest,
            "Tightest year": _year_label(r.tightest_year, t) if r.tightest_year else "none",
            "Lowest balance ($)": r.lowest_balance,
            "Lowest balance year": _year_label(r.lowest_balance_year, t),
        }
        for y in marks:
            row[f"Funded, year {y} (%)"] = r.percent_funded_in(y) * 100
        row["Check"] = "passed" if r.check_passed else "FAILED"
        rows.append(row)
    return pd.DataFrame(rows)


def _year_label(y: int | None, table: pd.DataFrame) -> str:
    if y is None:
        return "none"
    if "calendar_year" in table:
        return f"{y} ({int(table['calendar_year'].iloc[y])})"
    return str(y)


def assumptions_table(a: engine.Assumptions, targets: dict[str, str], today: dict) -> pd.DataFrame:
    rows = [
        ("Starting balance, end of year 0", f"${a.starting_balance:,.0f}"),
        ("Inflation", f"{a.inflation:.1%} per year"),
        ("Interest on reserves", f"{a.interest:.1%} per year, on last year's ending balance"),
        ("Contribution increase", f"{a.contribution_increase:.1%} per year"),
        ("Study length", f"{a.years} years"),
    ]
    if a.first_calendar_year is not None:
        rows.append(("Year 1", f"fiscal year {a.first_calendar_year}"))
    rows += [
        ("Total cost today", f"${today['total_cost_today']:,.0f}"),
        ("Total fully funded balance today", f"${today['total_ffb_today']:,.0f}"),
        ("Percent funded today", f"{today['percent_funded_today']:.1%}"),
    ]
    rows += [(f"Target: {k}", v) for k, v in targets.items()]
    return pd.DataFrame(rows, columns=["Item", "Value"])


# --------------------------------------------------------------------------
# Excel
# --------------------------------------------------------------------------
def excel_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    """Workbook with one sheet per table; formats by header unit."""
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            sheet = name[:31]
            df.to_excel(xw, sheet_name=sheet, index=False)
            ws = xw.sheets[sheet]
            ws.freeze_panes = "A2"
            for j, col in enumerate(df.columns, start=1):
                cell = ws.cell(row=1, column=j)
                cell.font = Font(bold=True)
                cell.fill = PatternFill("solid", fgColor="EEF1F5")
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                fmt = None
                if "($)" in str(col):
                    fmt = "#,##0"
                elif "(%)" in str(col):
                    fmt = "0.0"
                elif "multiplier" in str(col):
                    fmt = "0.0000"
                if fmt:
                    for i in range(2, len(df) + 2):
                        ws.cell(row=i, column=j).number_format = fmt
                width = max(len(str(col)), *(len(f"{v:,.0f}") if isinstance(v, float) and not math.isnan(v) else len(str(v)) for v in df[col].head(200))) if len(df) else len(str(col))
                ws.column_dimensions[get_column_letter(j)].width = min(max(10, width + 2), 60)
            ws.row_dimensions[1].height = 32
    return buf.getvalue()


# --------------------------------------------------------------------------
# One-page PDF
# --------------------------------------------------------------------------
_PDF_COLORS = [(37, 125, 224), (244, 114, 48), (0, 184, 148)]
_INK = (25, 25, 25)
_MUTED = (102, 102, 102)
_RULE = (210, 210, 210)


def _latin1(s: str) -> str:
    return (
        s.replace("\u2265", ">=").replace("\u2264", "<=").replace("\u2014", "-").replace("\u2013", "-")
        .replace("\u00b7", "-").encode("latin-1", "replace").decode("latin-1")
    )


def _nice_step(span: float, n: int = 5) -> float:
    raw = span / n
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    for m in (1, 2, 2.5, 5, 10):
        if raw <= m * mag:
            return m * mag
    return 10 * mag


def _money(v: float) -> str:
    v = round(float(v))
    return f"-${abs(v):,.0f}" if v < 0 else f"${v:,.0f}"


def _money_short(v: float) -> str:
    a = abs(v)
    if a >= 1e6:
        s = f"${a / 1e6:.1f}M"
    elif a >= 1e3:
        s = f"${a / 1e3:.0f}k"
    else:
        s = f"${a:.0f}"
    return ("-" if v < 0 else "") + s


def pdf_summary(
    title: str,
    subtitle: str,
    a: engine.Assumptions,
    today: dict,
    results: dict[str, engine.PlanResult],
) -> bytes:
    pdf = FPDF(orientation="L", unit="mm", format="Letter")
    pdf.set_auto_page_break(False)
    pdf.set_margins(14, 12, 14)
    pdf.add_page()
    W = pdf.w - 28

    # Header
    pdf.set_text_color(*_INK)
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(W, 8, _latin1(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(*_MUTED)
    pdf.cell(W, 5, _latin1(f"{subtitle}  |  generated {date.today():%B %d, %Y}"), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2)

    # Disclaimer box
    pdf.set_fill_color(240, 242, 245)
    pdf.set_draw_color(*_RULE)
    pdf.set_text_color(*_INK)
    pdf.set_font("Helvetica", "B", 9)
    y0 = pdf.get_y()
    pdf.multi_cell(W, 4.6, _latin1(DISCLAIMER), border=1, fill=True, padding=2)
    pdf.set_y(max(pdf.get_y(), y0) + 3)

    # Assumptions (left) and plan table (right)
    top = pdf.get_y()
    left_w = 82
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(left_w, 6, "Assumptions", new_x="LMARGIN", new_y="NEXT")
    rows = [
        ("Starting balance (year 0)", f"${a.starting_balance:,.0f}"),
        ("Inflation", f"{a.inflation:.1%} / yr"),
        ("Interest", f"{a.interest:.1%} / yr"),
        ("Contribution increase", f"{a.contribution_increase:.1%} / yr"),
        ("Study length", f"{a.years} years"),
        ("Total cost today", f"${today['total_cost_today']:,.0f}"),
        ("Fully funded balance today", f"${today['total_ffb_today']:,.0f}"),
        ("Percent funded today", f"{today['percent_funded_today']:.1%}"),
    ]
    if a.first_calendar_year is not None:
        rows.insert(5, ("Year 1", f"FY {a.first_calendar_year}"))
    pdf.set_font("Helvetica", "", 9)
    for k, v in rows:
        pdf.set_text_color(*_MUTED)
        pdf.cell(48, 5.2, _latin1(k))
        pdf.set_text_color(*_INK)
        pdf.cell(left_w - 48, 5.2, _latin1(v), align="R", new_x="LMARGIN", new_y="NEXT")
    left_bottom = pdf.get_y()

    x0 = 14 + left_w + 8
    tw = W - left_w - 8
    pdf.set_xy(x0, top)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(tw, 6, "Funding plans (cash flow method)", new_x="LEFT", new_y="NEXT")
    marks = [y for y in (1, 10, 20, 30) if y <= a.years]
    head = ["Plan", "Year 1 ($)", "Total ($)", "Tightest yr", "Lowest ($)"] + [f"Yr {y}" for y in marks] + ["Check"]
    widths = [34, 21, 24, 20, 21] + [15] * len(marks) + [13]
    scale = tw / sum(widths)
    widths = [w * scale for w in widths]
    pdf.set_font("Helvetica", "B", 8)
    pdf.set_text_color(*_MUTED)
    pdf.set_x(x0)
    for h, w in zip(head, widths):
        pdf.cell(w, 6, h, border="B", align="L" if h == "Plan" else "R")
    pdf.ln()
    pdf.set_font("Helvetica", "", 8.5)
    for i, (name, r) in enumerate(results.items()):
        pdf.set_x(x0)
        pdf.set_text_color(*_PDF_COLORS[i % 3])
        pdf.cell(3, 6, "")
        pdf.set_fill_color(*_PDF_COLORS[i % 3])
        pdf.rect(pdf.get_x() - 3, pdf.get_y() + 2, 2, 2, style="F")
        pdf.set_text_color(*_INK)
        cells = [
            _latin1(name)[:42],
            _money(r.contribution_year1),
            _money(r.total_contributions),
            _year_label(r.tightest_year, r.table) if r.tightest_year else "none",
            _money(r.lowest_balance),
        ] + [f"{r.percent_funded_in(y):.1%}" for y in marks] + ["passed" if r.check_passed else "FAILED"]
        for j, (c, w) in enumerate(zip(cells, widths)):
            if j == len(cells) - 1:
                pdf.set_text_color(0, 138, 23) if r.check_passed else pdf.set_text_color(220, 60, 61)
            pdf.cell(w - (3 if j == 0 else 0), 6, c, border="B", align="L" if j == 0 else "R")
            pdf.set_text_color(*_INK)
        pdf.ln()
    pdf.set_x(x0)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*_MUTED)
    lines = [f"{name}: {r.target.description}" for name, r in results.items()]
    pdf.multi_cell(tw, 4, _latin1(f"Total: contributions over years 1-{a.years}, nominal dollars (not discounted). "
                                  "Yr columns: percent funded at the end of that projection year. Targets - "
                                  + "; ".join(lines) + "."))

    # Chart: ending balance of each plan
    cy = max(left_bottom, pdf.get_y()) + 6
    _balance_chart(pdf, 14, cy, W, pdf.h - cy - 20, results)

    # Footer
    pdf.set_xy(14, pdf.h - 14)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*_MUTED)
    pdf.multi_cell(
        W, 3.6,
        _latin1(
            "Method: pooled cash flow; year 1 contribution solved directly from balance_y = A_y + c1 x B_y. "
            "FFB = cost x (1 + inflation)^y x effective age / useful life (terminology per CAI, 'An Explanation of "
            "CAI's Reserve Study Standards', 2025, pp. 9-15). Educational model; not a CAI- or SIRS-compliant work product."
        ),
    )
    return bytes(pdf.output())


def _balance_chart(pdf: FPDF, x: float, y: float, w: float, h: float, results: dict[str, engine.PlanResult]) -> None:
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*_INK)
    pdf.set_xy(x, y)
    pdf.cell(w, 6, "Reserve balance at year end ($)")
    y += 9
    h -= 9
    tables = [r.table for r in results.values()]
    vals = pd.concat([t["ending_balance"] for t in tables])
    vmin = float(vals.min())
    lo, hi = (vmin if vmin < -0.5 else 0.0), float(vals.max())
    step = _nice_step(hi - lo if hi > lo else 1.0)
    lo = math.floor(lo / step) * step
    hi = math.ceil(hi / step) * step
    left = x + 18
    pw = w - 18 - 30
    t0 = tables[0]
    xs = t0["calendar_year"] if "calendar_year" in t0 else t0["year"]
    xmin, xmax = float(xs.iloc[0]), float(xs.iloc[-1])

    def px(v):
        return left + (v - xmin) / (xmax - xmin) * pw

    def py(v):
        return y + h - (v - lo) / (hi - lo) * h

    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_line_width(0.15)
    v = lo
    while v <= hi + 1e-9:
        pdf.set_draw_color(*(_RULE if abs(v) > 1e-9 else (150, 150, 150)))
        pdf.line(left, py(v), left + pw, py(v))
        pdf.set_text_color(*_MUTED)
        pdf.set_xy(x, py(v) - 2)
        pdf.cell(16, 4, _money_short(v), align="R")
        v += step
    span = int(xmax - xmin)
    tick = 5 if span > 15 else 1
    for k in range(0, span + 1, tick):
        pdf.set_xy(px(xmin + k) - 6, y + h + 1)
        pdf.cell(12, 4, str(int(xmin + k)), align="C")
    pdf.set_line_width(0.6)
    for i, (name, r) in enumerate(results.items()):
        col = _PDF_COLORS[i % 3]
        pdf.set_draw_color(*col)
        b = r.table["ending_balance"].to_numpy()
        for k in range(1, len(b)):
            pdf.line(px(float(xs.iloc[k - 1])), py(b[k - 1]), px(float(xs.iloc[k])), py(b[k]))
        pdf.set_text_color(*col)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.set_xy(px(xmax) + 1.5, py(b[-1]) - 2 + (i - 1) * 3.2)
        pdf.cell(28, 4, _latin1(name.split(" (")[0])[:20])
        pdf.set_font("Helvetica", "", 7.5)
    pdf.set_line_width(0.2)
