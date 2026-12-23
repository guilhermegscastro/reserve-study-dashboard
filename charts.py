"""Plotly figure builders (no Streamlit). One y-axis per chart, calm palette.

Colors: a single blue for the balance line, gray for targets and context.
The Compare chart needs three identities and uses the first three slots of a
colorblind-validated categorical order (blue, orange, aqua), always paired with
a legend and direct end labels so identity is never color alone.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go

BLUE = "#257de0"
GRAY = "#8c8c8c"          # readable on light and dark surfaces
GRAY_LIGHT = "#b5b5b5"
PLAN_COLORS = ["#257de0", "#f47230", "#00b894"]

FONT = "system-ui, -apple-system, 'Segoe UI', sans-serif"


SERIES = ["Reserve balance", "Recommended contributions", "Reserve expenditures"]
GREEN = "#2e9e5b"
RED = "#c0392b"


def x_values(table: pd.DataFrame) -> tuple[pd.Series, str]:
    if "calendar_year" in table.columns:
        return table["calendar_year"], "Fiscal year (year-end)"
    return table["year"], "Projection year"


def _base_layout(fig: go.Figure, y_title: str, x_title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=8, r=8, t=36, b=8),
        hovermode="x unified",
        font=dict(family=FONT, size=13),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, title=None),
        showlegend=True,
    )
    fig.update_xaxes(title=x_title, showgrid=False, ticks="outside", ticklen=4, zeroline=False)
    fig.update_yaxes(title=y_title, gridcolor="rgba(128,128,128,0.18)", zeroline=False)
    return fig


def _mark_year(fig: go.Figure, x, text: str) -> None:
    fig.add_vline(x=x, line=dict(color=GRAY, width=1, dash="dot"))
    fig.add_annotation(
        x=x, y=1, yref="paper", text=text, showarrow=False, xanchor="left", yanchor="top",
        xshift=4, font=dict(color=GRAY, size=12),
    )


def balance_chart(
    table: pd.DataFrame, target_label: str, tightest_year: int | None, break_at: int | None = None,
    show: list[str] | None = None,
) -> go.Figure:
    """break_at: first year of a new target regime (full funding); the dashed
    target line is split there instead of drawing a false diagonal.
    show: which of SERIES to draw (default all); spending is drawn below zero."""
    show = SERIES if show is None else show
    x, x_title = x_values(table)
    fig = go.Figure()
    if "Reserve balance" in show:
        fig.add_trace(
            go.Scatter(
                x=x, y=table["ending_balance"], name="Ending balance", mode="lines+markers",
                line=dict(color=BLUE, width=2.5), marker=dict(size=5, color=BLUE),
                hovertemplate="$%{y:,.0f}",
            )
        )
    if "Reserve balance" in show and "target_balance" in table.columns:
        tx = x.to_numpy(dtype=float)[1:]
        ty = table["target_balance"].to_numpy(dtype=float)[1:]
        if break_at is not None and 1 < break_at < len(table):
            # a NaN between year break_at-1 and break_at splits the line
            tx = np.insert(tx, break_at - 1, np.nan)
            ty = np.insert(ty, break_at - 1, np.nan)
        fig.add_trace(
            go.Scatter(
                x=tx, y=ty, name=target_label, mode="lines",
                line=dict(color=GRAY, width=2, dash="dash"), connectgaps=False,
                hovertemplate="$%{y:,.0f}",
            )
        )
    bars = table.iloc[1:]
    if "Recommended contributions" in show:
        fig.add_trace(go.Bar(
            x=x.iloc[1:], y=bars["contribution"], name="Contributions", marker=dict(color=GREEN, line=dict(width=0)),
            opacity=0.85, hovertemplate="$%{y:,.0f}",
        ))
    if "Reserve expenditures" in show:
        fig.add_trace(go.Bar(
            x=x.iloc[1:], y=-bars["spending"], name="Expenditures", marker=dict(color=RED, line=dict(width=0)),
            opacity=0.85, hovertemplate="-$%{customdata:,.0f}", customdata=bars["spending"],
        ))
    fig.update_layout(barmode="relative", bargap=0.2)
    if tightest_year is not None and "Reserve balance" in show:
        _mark_year(fig, x.iloc[tightest_year], "Tightest year")
    fig.add_hline(y=0, line=dict(color=GRAY_LIGHT, width=1))
    _base_layout(fig, "Dollars ($)", x_title, height=400)
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    return fig


def percent_chart(table: pd.DataFrame, target_pct: pd.Series | None, target_label: str | None) -> go.Figure:
    """Percent funded at year end. target_pct: required % by year (NaN where none)."""
    x, x_title = x_values(table)
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=x, y=table["percent_funded"] * 100, name="Percent funded", mode="lines+markers",
            line=dict(color=BLUE, width=2.5), marker=dict(size=5, color=BLUE),
            hovertemplate="%{y:.1f}%",
        )
    )
    if target_pct is not None:
        fig.add_trace(
            go.Scatter(
                x=x, y=target_pct * 100, name=target_label, mode="lines",
                line=dict(color=GRAY, width=2, dash="dash"), hovertemplate="%{y:.1f}%",
                connectgaps=False,
            )
        )
    else:
        fig.add_hline(
            y=100, line=dict(color=GRAY_LIGHT, width=1, dash="dot"),
            annotation_text="100% funded (reference)", annotation_position="top left",
            annotation_font=dict(color=GRAY, size=12),
        )
    _base_layout(fig, "Percent funded (%)", x_title)
    fig.update_yaxes(ticksuffix="%", rangemode="tozero")
    return fig


def compare_balance_chart(tables: dict[str, pd.DataFrame]) -> go.Figure:
    fig = go.Figure()
    x_title = "Projection year"
    for (name, table), color in zip(tables.items(), PLAN_COLORS):
        x, x_title = x_values(table)
        fig.add_trace(
            go.Scatter(
                x=x, y=table["ending_balance"], name=name, mode="lines",
                line=dict(color=color, width=2.5), hovertemplate="$%{y:,.0f}",
            )
        )
        fig.add_annotation(
            x=x.iloc[-1], y=table["ending_balance"].iloc[-1], text=name.split(" (")[0],
            showarrow=False, xanchor="left", xshift=6, font=dict(size=12, color=GRAY),
        )
    fig.add_hline(y=0, line=dict(color=GRAY_LIGHT, width=1))
    _base_layout(fig, "Reserve balance ($)", x_title, height=400)
    fig.update_layout(margin=dict(r=110))
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    return fig


def spending_chart(table: pd.DataFrame) -> go.Figure:
    x, x_title = x_values(table)
    t = table.iloc[1:]
    fig = go.Figure(
        go.Bar(
            x=x.iloc[1:], y=t["spending"], name="Reserve spending", marker=dict(color=GRAY, line=dict(width=0)),
            hovertemplate="$%{y:,.0f}",
        )
    )
    _base_layout(fig, "Spending, inflated ($)", x_title, height=320)
    fig.update_layout(showlegend=False, bargap=0.25)
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    return fig
