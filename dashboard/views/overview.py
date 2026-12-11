"""Page 1 – Vue exécutive. Owner: Hicham. KPI cards, prior-period deltas, monthly trend and MoM growth."""

from __future__ import annotations

import components.theme as theme
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.analytics.kpis import Metric, compute_kpis
from retail_bi.analytics.timeseries import monthly_series, period_delta_pct, prior_period


def _show(metric: Metric) -> str:
    if metric.value is None:
        return "N/A"
    suffix = {"MAD": " MAD", "%": " %", "count": ""}[metric.unit]
    return f"{metric.value}{suffix}"  # Fatim-Ezzehra's formatting.py replaces this


def _prior_frame(ctx: PageContext) -> pd.DataFrame:
    """Same filters, previous window of equal length (only the date range changes)."""
    start, end = prior_period(ctx.spec.date_from, ctx.spec.date_to)
    prior = FilterSpec(start, end, ctx.spec.store_cities, ctx.spec.categories, ctx.spec.segments)
    return apply_filters(ctx.full_frame, prior)


def _trend_chart(series: pd.DataFrame) -> go.Figure:
    labels = [f"{m}{' *' if p else ''}" for m, p in zip(series["month"].astype(str), series["partial"], strict=True)]
    fig = go.Figure()
    fig.add_bar(x=labels, y=series["net_revenue_cents"] / 100, name="Chiffre d'affaires net", marker_color=theme.SINGLE)
    fig.add_bar(x=labels, y=series["gross_profit_cents"] / 100, name="Marge brute", marker_color=theme.SECOND)
    fig.update_layout(title="Chiffre d'affaires et marge par mois (MAD)", barmode="group", yaxis_title="MAD")
    return fig


def _mom_chart(series: pd.DataFrame) -> go.Figure:
    values = [None if v is None else float(v) for v in series["mom_pct"]]
    colors = [theme.POSITIVE if (v or 0) >= 0 else theme.NEGATIVE for v in values]
    fig = go.Figure(go.Bar(x=series["month"].astype(str), y=values, marker_color=colors, name="Croissance m/m"))
    fig.update_layout(title="Croissance mensuelle du chiffre d'affaires (%)", yaxis_title="%", showlegend=False)
    return fig


def render(ctx: PageContext) -> None:
    st.title("Vue exécutive")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
    kpis = compute_kpis(ctx.frame)
    prior = compute_kpis(_prior_frame(ctx))
    order = ("net_revenue", "gross_profit", "gross_margin_pct", "orders",
             "aov", "units", "active_customers", "repeat_rate_pct")
    for row in (order[:4], order[4:]):
        for col, key in zip(st.columns(4), row, strict=True):
            now, before = kpis[key].value, prior[key].value
            delta = None
            if now is not None and before is not None and key not in ("gross_margin_pct", "repeat_rate_pct"):
                pct = period_delta_pct(int(now * 100), int(before * 100))
                delta = None if pct is None else f"{pct} % vs période précédente"
            col.metric(kpis[key].label, _show(kpis[key]), delta)

    series = monthly_series(ctx.frame, ctx.spec.date_from, ctx.spec.date_to)
    if series.empty or ctx.is_empty:
        return
    st.plotly_chart(_trend_chart(series), config=theme.PLOTLY_CONFIG, width="stretch")
    st.plotly_chart(_mom_chart(series), config=theme.PLOTLY_CONFIG, width="stretch")
    if series["partial"].any():
        st.caption("* Mois partiel : exclu du calcul de croissance mensuelle.")
