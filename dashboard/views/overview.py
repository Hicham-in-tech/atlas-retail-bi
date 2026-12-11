"""Page 1 – Vue exécutive. Owner: Hicham. Day 2 shell: KPI cards; trends arrive on Day 9."""

from __future__ import annotations

import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics.kpis import Metric, compute_kpis


def _show(metric: Metric) -> str:
    if metric.value is None:
        return "N/A"
    suffix = {"MAD": " MAD", "%": " %", "count": ""}[metric.unit]
    return f"{metric.value}{suffix}"  # Fatim-Ezzehra's formatting.py replaces this


def render(ctx: PageContext) -> None:
    st.title("Vue exécutive")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
    kpis = compute_kpis(ctx.frame)
    order = ("net_revenue", "gross_profit", "gross_margin_pct", "orders",
             "aov", "units", "active_customers", "repeat_rate_pct")
    for row in (order[:4], order[4:]):
        for col, key in zip(st.columns(4), row, strict=True):
            col.metric(kpis[key].label, _show(kpis[key]))
