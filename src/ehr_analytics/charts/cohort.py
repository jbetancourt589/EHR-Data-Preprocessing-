"""Cohort Explorer charts: the cohort beside all admissions (inputs are already protected)."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from ehr_analytics.charts.theme import base_layout, empty_figure, get_theme


def composition_bars(df: pd.DataFrame, *, mode: str = "light") -> go.Figure:
    """Two horizontal bars per category: % of the cohort and % of all admissions."""
    theme = get_theme(mode)
    data = df.dropna(subset=["cohort_pct"]) if not df.empty else df
    if data.empty:
        return empty_figure(theme)
    fig = go.Figure()
    fig.add_bar(name="This cohort", x=data["cohort_pct"], y=data["label"], orientation="h",
                marker_color=theme.series,
                hovertemplate="<b>%{y}</b><br>Cohort: %{x:.1f}%<extra></extra>")
    fig.add_bar(name="All admissions", x=data["all_pct"], y=data["label"], orientation="h",
                marker_color=theme.series_2,
                hovertemplate="<b>%{y}</b><br>All admissions: %{x:.1f}%<extra></extra>")
    fig.update_layout(**base_layout(theme, height=max(200, 52 * len(data) + 110)), barmode="group")
    fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
    fig.update_yaxes(autorange="reversed", showgrid=False, title=None)
    fig.update_xaxes(title=dict(text="% of admissions"), ticksuffix="%")
    return fig


def los_comparison(df: pd.DataFrame, *, mode: str = "light") -> go.Figure:
    """Share of valid stays by length-of-stay day, cohort vs all admissions."""
    theme = get_theme(mode)
    data = df.dropna(subset=["cohort_pct"]) if not df.empty else df
    if data.empty:
        return empty_figure(theme)
    fig = go.Figure()
    fig.add_bar(name="This cohort", x=data["bin_label"], y=data["cohort_pct"], marker_color=theme.series,
                hovertemplate="%{x} days<br>Cohort: %{y:.1f}%<extra></extra>")
    fig.add_scatter(name="All admissions", x=data["bin_label"], y=data["all_pct"], mode="lines",
                    line=dict(color=theme.series_2, width=2.5),
                    hovertemplate="%{x} days<br>All admissions: %{y:.1f}%<extra></extra>")
    fig.update_layout(**base_layout(theme, height=360))
    fig.update_layout(legend=dict(orientation="h", y=1.12, x=0))
    fig.update_xaxes(title=dict(text="Length of stay (days)"), type="category")
    fig.update_yaxes(title=dict(text="% of valid stays"), ticksuffix="%")
    return fig
