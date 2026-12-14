"""Transfers & Patient Journeys charts (pure functions on PROTECTED presenter tables)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ehr_analytics.charts.theme import SEQUENTIAL, base_layout, empty_figure, get_theme


def duration_ranges(df: pd.DataFrame, *, mode: str = "light") -> go.Figure:
    """One row per unit: a dot at the median hours, a line across the interquartile range."""
    theme = get_theme(mode)
    data = df.dropna(subset=["p50"]).reset_index(drop=True) if not df.empty else df
    if data.empty:
        return empty_figure(theme, "Not enough stays to show hours per unit")
    fig = go.Figure()
    for _, r in data.iterrows():
        fig.add_scatter(x=[r["p25"], r["p75"]], y=[r["careunit"]] * 2, mode="lines",
                        line=dict(color=theme.series, width=3), hoverinfo="skip", showlegend=False)
    fig.add_scatter(
        x=data["p50"], y=data["careunit"], mode="markers",
        marker=dict(size=10, color=theme.series, line=dict(width=2, color=theme.surface)),
        customdata=data[["p25", "p75", "n_shown"]].to_numpy(),
        hovertemplate=("<b>%{y}</b><br>Median: %{x:.1f} h<br>IQR: %{customdata[0]:.1f}–%{customdata[1]:.1f} h"
                       "<br>Stays: %{customdata[2]:,.0f}<extra></extra>"),
        showlegend=False,
    )
    fig.update_layout(**base_layout(theme, height=max(180, 30 * len(data) + 90)))
    fig.update_yaxes(autorange="reversed", showgrid=False, title=None, tickfont=dict(size=11))
    fig.update_xaxes(title=dict(text="Hours per stay (dot = median, line = middle 50%)"), type="log",
                     tickformat="~g", ticksuffix=" h")
    return fig


def flow_heatmap(matrix: pd.DataFrame, *, mode: str = "light") -> go.Figure:
    """Row unit -> % of its departures that went to each column unit (or ended)."""
    theme = get_theme(mode)
    if matrix.empty:
        return empty_figure(theme, "No transfers to show for this selection")
    ramp = SEQUENTIAL["dark" if mode == "dark" else "light"]
    fig = go.Figure(
        go.Heatmap(
            z=matrix.to_numpy(), x=list(matrix.columns), y=list(matrix.index),
            colorscale=[[i / (len(ramp) - 1), c] for i, c in enumerate(ramp)],
            zmin=0, zmax=100, xgap=2, ygap=2, hoverongaps=False,
            colorbar=dict(title=dict(text="% of departures<br>from row unit", font=dict(size=11, color=theme.text_secondary)),
                          ticksuffix="%", tickfont=dict(color=theme.text_secondary, size=11),
                          thickness=12, outlinewidth=0),
            hovertemplate="From <b>%{y}</b><br>to <b>%{x}</b>: %{z:.1f}%<extra></extra>",
        )
    )
    fig.update_layout(**base_layout(theme, height=max(420, 34 * len(matrix.index) + 190)))
    fig.update_xaxes(showgrid=False, tickangle=-40, tickfont=dict(size=11), side="bottom")
    fig.update_yaxes(showgrid=False, autorange="reversed", tickfont=dict(size=11))
    return fig
