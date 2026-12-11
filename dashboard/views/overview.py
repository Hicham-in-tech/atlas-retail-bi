"""Page 1 – Vue exécutive. Owner: Hicham.

Reading order: finding title → 8 KPI cards with prior-period deltas → key takeaways → trend by category
(+ city ranking) → month-over-month growth → store detail table (CSV export) → definitions.
"""

from __future__ import annotations

from decimal import Decimal

import components.theme as theme
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import ui
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.analytics.kpis import compute_kpis
from retail_bi.analytics.timeseries import monthly_series, period_delta_pct, prior_period

MEASURES = {"Chiffre d'affaires net": "net_revenue_cents", "Marge brute": "gross_profit_cents"}
NO_DELTA_KEYS = ("gross_margin_pct", "repeat_rate_pct")  # ratios: a % change of a % is misleading


def _prior_frame(ctx: PageContext) -> pd.DataFrame:
    """Same filters, previous window of equal length (only the date range changes)."""
    start, end = prior_period(ctx.spec.date_from, ctx.spec.date_to)
    prior = FilterSpec(start, end, ctx.spec.store_cities, ctx.spec.categories, ctx.spec.segments)
    return apply_filters(ctx.full_frame, prior)


def _by(frame: pd.DataFrame, column: str, measure: str) -> pd.Series:
    return frame.groupby(column)[measure].sum().sort_values(ascending=False)


def _finding(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "Vue exécutive"
    cities = _by(frame, "store_city", "net_revenue_cents")
    share = Decimal(int(cities.iloc[0])) * 100 / Decimal(int(cities.sum()))
    return f"{cities.index[0]} génère {ui.fr_pct(share)} du chiffre d'affaires"


def _takeaways(frame: pd.DataFrame, series: pd.DataFrame) -> list[str]:
    notes: list[str] = []
    full = series[~series["partial"]]
    if len(full) >= 2 and full["net_revenue_cents"].max() > 0:
        best = full.loc[full["net_revenue_cents"].idxmax()]
        notes.append(f"<b>Meilleur mois</b> : {best['month']} avec {ui.fr_compact(Decimal(int(best['net_revenue_cents'])) / 100)}.")
    cats = frame.groupby("category")[["net_revenue_cents", "gross_profit_cents"]].sum()
    cats = cats[cats["net_revenue_cents"] > 0]
    if len(cats) >= 2:
        margin = (cats["gross_profit_cents"] * 100 / cats["net_revenue_cents"]).sort_values(ascending=False)
        notes.append(f"<b>Catégorie la plus rentable</b> : {margin.index[0]} ({ui.fr_pct(margin.iloc[0])} de marge), "
                     f"la moins rentable : {margin.index[-1]} ({ui.fr_pct(margin.iloc[-1])}).")
    seg = _by(frame, "segment", "net_revenue_cents")
    if len(seg) >= 2:
        notes.append(f"<b>Segment moteur</b> : {seg.index[0]} réalise "
                     f"{ui.fr_pct(Decimal(int(seg.iloc[0])) * 100 / Decimal(int(seg.sum())))} du chiffre d'affaires.")
    return notes


def _category_chart(frame: pd.DataFrame, measure: str, label: str) -> go.Figure:
    frame = frame.assign(month=frame["date"].dt.to_period("M").astype(str))
    pivot = frame.pivot_table(index="month", columns="category", values=measure, aggfunc="sum", fill_value=0)
    fig = go.Figure()
    for category in theme.CATEGORY_ORDER:
        if category in pivot:
            fig.add_bar(x=pivot.index, y=pivot[category] / 100, name=category, marker_color=theme.CATEGORY_COLORS[category],
                        hovertemplate=f"{category}<br>%{{x}} : %{{y:,.0f}} MAD<extra></extra>")
    fig.update_layout(title=f"{label} par mois et par catégorie", barmode="stack", yaxis_title="MAD", height=380)
    return fig


def _city_chart(frame: pd.DataFrame, measure: str, label: str) -> go.Figure:
    cities = _by(frame, "store_city", measure).iloc[::-1]
    total = cities.sum()
    text = [f"{ui.fr_compact(Decimal(int(v)) / 100)} ({ui.fr_pct(Decimal(int(v)) * 100 / Decimal(int(total)))})"
            for v in cities] if total else []
    fig = go.Figure(go.Bar(x=cities / 100, y=cities.index, orientation="h", marker_color=theme.SINGLE, text=text,
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y} : %{x:,.0f} MAD<extra></extra>"))
    fig.update_layout(title=f"{label} par ville", xaxis_title="MAD", showlegend=False, height=380,
                      margin=dict(l=8, r=90, t=48, b=8))
    return fig


def _mom_chart(series: pd.DataFrame) -> go.Figure:
    values = [None if v is None else float(v) for v in series["mom_pct"]]
    colors = [theme.POSITIVE if (v or 0) >= 0 else theme.NEGATIVE for v in values]
    labels = [f"{m}{' (partiel)' if p else ''}" for m, p in zip(series["month"].astype(str), series["partial"], strict=True)]
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors, name="Croissance m/m",
                           hovertemplate="%{x} : %{y:+.1f} %<extra></extra>"))
    fig.update_layout(title="Croissance mensuelle du chiffre d'affaires", yaxis_title="%", showlegend=False, height=300)
    return fig


def _store_table(frame: pd.DataFrame) -> pd.DataFrame:
    grouped = frame.groupby(["store_name", "store_city"]).agg(
        revenue=("net_revenue_cents", "sum"), profit=("gross_profit_cents", "sum"),
        orders=("order_id", "nunique"), units=("quantity", "sum")).reset_index()
    total = grouped["revenue"].sum() or 1
    grouped["Marge (%)"] = (grouped["profit"] * 100 / grouped["revenue"].where(grouped["revenue"] > 0)).round(1)
    grouped["Part du CA (%)"] = (grouped["revenue"] * 100 / total).round(1)
    grouped["Panier moyen (MAD)"] = (grouped["revenue"] / grouped["orders"].where(grouped["orders"] > 0) / 100).round(2)
    grouped["Chiffre d'affaires (MAD)"] = (grouped["revenue"] / 100).round(2)
    return grouped.rename(columns={"store_name": "Magasin", "store_city": "Ville", "orders": "Commandes",
                                   "units": "Unités"}).sort_values("Chiffre d'affaires (MAD)", ascending=False)[
        ["Magasin", "Ville", "Chiffre d'affaires (MAD)", "Part du CA (%)", "Marge (%)", "Commandes", "Unités",
         "Panier moyen (MAD)"]]


def render(ctx: PageContext) -> None:
    ui.page_header(_finding(ctx.frame), ctx.spec.describe())
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
    kpis = compute_kpis(ctx.frame)
    prior = compute_kpis(_prior_frame(ctx))
    layout = (("net_revenue", "gross_profit", "gross_margin_pct", "orders"),
              ("aov", "units", "active_customers", "repeat_rate_pct"))
    labels = {"net_revenue": "Chiffre d'affaires net", "gross_profit": "Marge brute", "gross_margin_pct": "Taux de marge",
              "orders": "Commandes", "aov": "Panier moyen", "units": "Unités vendues",
              "active_customers": "Clients actifs", "repeat_rate_pct": "Taux de réachat"}
    for row in layout:
        for col, key in zip(st.columns(4), row, strict=True):
            now, before = kpis[key].value, prior[key].value
            delta = None
            if now is not None and before is not None and key not in NO_DELTA_KEYS:
                pct = period_delta_pct(int(Decimal(now) * 100), int(Decimal(before) * 100))
                delta = None if pct is None else f"{ui.fr_pct(pct, signed=True)} vs période précédente"
            ui.kpi_card(col, labels[key], ui.fr_metric(kpis[key]), delta, ui.NO_PRIOR)
    if ctx.is_empty:
        ui.definitions_expander()
        return

    series = monthly_series(ctx.frame, ctx.spec.date_from, ctx.spec.date_to)
    st.subheader("À retenir")
    for note in _takeaways(ctx.frame, series):
        ui.insight(note)

    label = st.radio("Indicateur", list(MEASURES), horizontal=True, key="ov_measure")
    measure = MEASURES[label]
    left, right = st.columns([2, 1])
    with left:
        st.plotly_chart(_category_chart(ctx.frame, measure, label), config=theme.PLOTLY_CONFIG, width="stretch")
    with right:
        st.plotly_chart(_city_chart(ctx.frame, measure, label), config=theme.PLOTLY_CONFIG, width="stretch")
    st.plotly_chart(_mom_chart(series), config=theme.PLOTLY_CONFIG, width="stretch")
    if series["partial"].any():
        st.caption("Mois partiel : exclu du calcul de croissance mensuelle.")

    st.subheader("Détail par magasin")
    table = _store_table(ctx.frame)
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("Exporter le tableau (CSV)", table.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       file_name=f"magasins_{ctx.spec.date_from:%Y%m%d}_{ctx.spec.date_to:%Y%m%d}.csv", mime="text/csv")
    ui.definitions_expander()
