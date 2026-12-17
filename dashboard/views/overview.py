"""Page 1 – Vue exécutive. Owner: Hicham.

Reading order: finding title → 8 KPI cards with deltas against the chosen comparison → alerts → three tabs:
Synthèse (takeaways, trend by category, cities, month-over-month, store table), Comparaison (selection vs
comparison window) and Projection (3-month indication + optional monthly objective) → definitions.
"""

from __future__ import annotations

from decimal import Decimal

import components.theme as theme
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import datasets, ui
from components.context import COMPARE_LABELS, COMPARE_SHORT, EMPTY_MESSAGE, PageContext

from retail_bi.analytics import exports
from retail_bi.analytics.alerts import Thresholds, detect_alerts
from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.analytics.forecast import MIN_MONTHS, forecast_revenue
from retail_bi.analytics.kpis import Metric, compute_kpis
from retail_bi.analytics.timeseries import cumulative_by_day, monthly_series, period_delta_pct

MEASURES = {"Chiffre d'affaires net": "net_revenue_cents", "Marge brute": "gross_profit_cents"}
NO_DELTA_KEYS = ("gross_margin_pct", "repeat_rate_pct")  # ratios: a % change of a % is misleading
LABELS = {"net_revenue": "Chiffre d'affaires net", "gross_profit": "Marge brute", "gross_margin_pct": "Taux de marge",
          "orders": "Commandes", "aov": "Panier moyen", "units": "Unités vendues",
          "active_customers": "Clients actifs", "repeat_rate_pct": "Taux de réachat"}
LAYOUT = (("net_revenue", "gross_profit", "gross_margin_pct", "orders"),
          ("aov", "units", "active_customers", "repeat_rate_pct"))


def _by(frame: pd.DataFrame, column: str, measure: str) -> pd.Series:
    return frame.groupby(column)[measure].sum().sort_values(ascending=False)


def _finding(frame: pd.DataFrame) -> str:
    if frame.empty:
        return "Vue exécutive"
    cities = _by(frame, "store_city", "net_revenue_cents")
    share = Decimal(int(cities.iloc[0])) * 100 / Decimal(int(cities.sum()))
    return f"{cities.index[0]} génère {ui.fr_pct(share)} du chiffre d'affaires"


def takeaways(frame: pd.DataFrame, series: pd.DataFrame) -> list[str]:
    notes: list[str] = []
    full = series[~series["partial"]]
    if len(full) >= 2 and full["net_revenue_cents"].max() > 0:
        best = full.loc[full["net_revenue_cents"].idxmax()]
        notes.append(f"<b>Meilleur mois</b> : {ui.fr_month(best['month'])} avec {ui.fr_compact(Decimal(int(best['net_revenue_cents'])) / 100)}.")
    cats = frame.groupby("category")[["net_revenue_cents", "gross_profit_cents"]].sum()
    cats = cats[cats["net_revenue_cents"] > 0]
    if len(cats) >= 2:
        margin = (cats["gross_profit_cents"] * 100 / cats["net_revenue_cents"]).sort_values(ascending=False)
        notes.append(f"<b>Catégorie la plus rentable</b> : {ui.fr_category(margin.index[0])} ({ui.fr_pct(margin.iloc[0])} de marge), "
                     f"la moins rentable : {ui.fr_category(margin.index[-1])} ({ui.fr_pct(margin.iloc[-1])}).")
    seg = _by(frame, "segment", "net_revenue_cents")
    if len(seg) >= 2:
        notes.append(f"<b>Segment moteur</b> : {ui.fr_segment(seg.index[0])} réalise "
                     f"{ui.fr_pct(Decimal(int(seg.iloc[0])) * 100 / Decimal(int(seg.sum())))} du chiffre d'affaires.")
    return notes


# --- charts ---------------------------------------------------------------------------------------

def _category_chart(frame: pd.DataFrame, measure: str, label: str) -> tuple[go.Figure, pd.DataFrame]:
    frame = frame.assign(month=frame["date"].dt.to_period("M").astype(str))
    pivot = frame.pivot_table(index="month", columns="category", values=measure, aggfunc="sum", fill_value=0)
    months = [ui.fr_month(m, short=True) for m in pivot.index]
    fig = go.Figure()
    for category in theme.CATEGORY_ORDER:
        if category in pivot:
            name = ui.fr_category(category)
            fig.add_bar(x=months, y=pivot[category] / 100, name=name, marker_color=theme.CATEGORY_COLORS[category],
                        hovertemplate=f"{name}<br>%{{x}} : %{{y:,.0f}} MAD<extra></extra>")
    fig.update_layout(title=f"{label} par mois et par catégorie (MAD)", barmode="stack", height=500,
                      xaxis=dict(type="category", tickangle=-45), yaxis=dict(tickformat=".2s"))
    table = (pivot / 100).round(2).rename(columns=ui.fr_category)
    table.insert(0, "Mois", months)
    return fig, table.reset_index(drop=True)


def _city_chart(frame: pd.DataFrame, measure: str, label: str) -> go.Figure:
    cities = _by(frame, "store_city", measure).iloc[::-1]
    total = cities.sum()
    text = [f"{ui.fr_compact(Decimal(int(v)) / 100)} ({ui.fr_pct(Decimal(int(v)) * 100 / Decimal(int(total)))})"
            for v in cities] if total else []
    fig = go.Figure(go.Bar(x=cities / 100, y=cities.index, orientation="h", marker_color=theme.SINGLE, text=text,
                           textposition="outside", cliponaxis=False,
                           hovertemplate="%{y} : %{x:,.0f} MAD<extra></extra>"))
    fig.update_traces(textfont=dict(size=15))
    fig.update_layout(title=f"{label} par ville", xaxis=dict(title="MAD", tickformat=".2s", range=[0, float(cities.max()) / 100 * 1.6]),
                      showlegend=False, height=500, margin=dict(l=8, r=16, t=104, b=8))
    return fig


def _mom_chart(series: pd.DataFrame) -> go.Figure:
    values = [None if v is None else float(v) for v in series["mom_pct"]]
    colors = [theme.POSITIVE if (v or 0) >= 0 else theme.NEGATIVE for v in values]
    labels = [f"{ui.fr_month(m, short=True)}{' (partiel)' if p else ''}"
              for m, p in zip(series["month"].astype(str), series["partial"], strict=True)]
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color=colors, name="Croissance m/m",
                           hovertemplate="%{x} : %{y:+.1f} %<extra></extra>"))
    fig.update_layout(title="Croissance mensuelle du chiffre d'affaires", yaxis_title="%", showlegend=False, height=420,
                      xaxis=dict(type="category", tickangle=-45), margin=dict(l=8, r=8, t=72, b=8))
    return fig


def _cumulative_chart(ctx: PageContext, comparison: pd.DataFrame) -> tuple[go.Figure, pd.DataFrame]:
    window = ctx.comparison_range
    assert window is not None
    now = cumulative_by_day(ctx.frame, ctx.spec.date_from, ctx.spec.date_to)
    before = cumulative_by_day(comparison, window[0], window[1])
    name_now = f"Sélection ({ctx.spec.date_from:%d/%m/%Y} – {ctx.spec.date_to:%d/%m/%Y})"
    name_before = f"{COMPARE_LABELS[ctx.compare]} ({window[0]:%d/%m/%Y} – {window[1]:%d/%m/%Y})"
    fig = go.Figure()
    fig.add_scatter(x=now["day"], y=now["cumulative_cents"] / 100, name=name_now, mode="lines",
                    line=dict(color=theme.SINGLE, width=3), hovertemplate="Jour %{x} : %{y:,.0f} MAD<extra></extra>")
    fig.add_scatter(x=before["day"], y=before["cumulative_cents"] / 100, name=name_before, mode="lines",
                    line=dict(color=theme.INK_2, width=3, dash="dash"), hovertemplate="Jour %{x} : %{y:,.0f} MAD<extra></extra>")
    fig.update_layout(title="Chiffre d'affaires cumulé, jour après jour (MAD)", xaxis_title="Jour de la période",
                      yaxis=dict(tickformat=".2s"), height=460, legend=dict(orientation="h", y=1.0, yanchor="bottom"))
    table = pd.DataFrame({"Jour": now["day"]}).merge(
        now.rename(columns={"cumulative_cents": "Sélection (MAD)"}), left_on="Jour", right_on="day", how="outer").drop(columns="day")
    table = table.merge(before.rename(columns={"day": "Jour", "cumulative_cents": "Comparaison (MAD)"}), on="Jour", how="outer")
    for col in ("Sélection (MAD)", "Comparaison (MAD)"):
        table[col] = (table[col] / 100).round(2)
    return fig, table


def _category_compare_chart(frame: pd.DataFrame, comparison: pd.DataFrame, compare: str) -> tuple[go.Figure, pd.DataFrame]:
    now = _by(frame, "category", "net_revenue_cents").reindex(theme.CATEGORY_ORDER).fillna(0) / 100
    before = _by(comparison, "category", "net_revenue_cents").reindex(theme.CATEGORY_ORDER).fillna(0) / 100
    names = [ui.fr_category(c) for c in theme.CATEGORY_ORDER]
    fig = go.Figure()
    fig.add_bar(x=names, y=now, name="Sélection", marker_color=theme.SINGLE, hovertemplate="%{x} : %{y:,.0f} MAD<extra></extra>")
    fig.add_bar(x=names, y=before, name=COMPARE_LABELS[compare], marker_color=theme.AXIS,
                hovertemplate="%{x} : %{y:,.0f} MAD<extra></extra>")
    fig.update_layout(title="Chiffre d'affaires par catégorie (MAD)", barmode="group", yaxis=dict(tickformat=".2s"), height=420)
    return fig, pd.DataFrame({"Catégorie": names, "Sélection (MAD)": now.round(2).to_numpy(),
                              "Comparaison (MAD)": before.round(2).to_numpy()})


def _forecast_chart(history: pd.DataFrame, projection: pd.DataFrame, target: float) -> tuple[go.Figure, pd.DataFrame]:
    full = history[~history["partial"]]
    x_real = [ui.fr_month(m, short=True) for m in full["month"].astype(str)]
    x_proj = [ui.fr_month(m, short=True) for m in projection["month"].astype(str)]
    fig = go.Figure()
    fig.add_scatter(x=x_proj, y=projection["high_cents"] / 100, mode="lines", line=dict(width=0), showlegend=False, hoverinfo="skip")
    fig.add_scatter(x=x_proj, y=projection["low_cents"] / 100, mode="lines", line=dict(width=0), fill="tonexty",
                    fillcolor="rgba(37,125,224,0.18)", name="Fourchette à 80 %", hoverinfo="skip")
    fig.add_scatter(x=x_real, y=full["net_revenue_cents"] / 100, mode="lines+markers", name="Réel (mois complets)",
                    line=dict(color=theme.SINGLE, width=3), hovertemplate="%{x} : %{y:,.0f} MAD<extra></extra>")
    bridge_x, bridge_y = [x_real[-1], *x_proj], [full["net_revenue_cents"].iloc[-1] / 100, *(projection["forecast_cents"] / 100)]
    fig.add_scatter(x=bridge_x, y=bridge_y, mode="lines+markers", name="Projection", line=dict(color=theme.INK_2, width=3, dash="dash"),
                    marker=dict(symbol="diamond", size=10), hovertemplate="%{x} : %{y:,.0f} MAD<extra></extra>")
    if target > 0:
        fig.add_hline(y=target, line_dash="dot", line_color=theme.NEGATIVE, annotation_text=f"Objectif : {ui.fr_compact(Decimal(str(target)))}",
                      annotation_position="top left", annotation_font_size=14)
    fig.update_layout(title="Chiffre d'affaires mensuel et projection (MAD)", xaxis=dict(type="category", tickangle=-45),
                      yaxis=dict(tickformat=".2s", rangemode="tozero"), height=500)
    table = pd.DataFrame({"Mois": x_proj, "Projection (MAD)": (projection["forecast_cents"] / 100).round(2),
                          "Bas de fourchette (MAD)": (projection["low_cents"] / 100).round(2),
                          "Haut de fourchette (MAD)": (projection["high_cents"] / 100).round(2)})
    return fig, table


# --- sections -------------------------------------------------------------------------------------

def kpi_delta(compare: str, key: str, kpis: dict[str, Metric], prior: dict[str, Metric] | None) -> str | None:
    """Delta text of one KPI against the comparison window (``None`` = not comparable, shown with a tooltip)."""
    if prior is None or key in NO_DELTA_KEYS:
        return None
    now, before = kpis[key].value, prior[key].value
    if now is None or before is None:
        return None
    pct = period_delta_pct(int(Decimal(now) * 100), int(Decimal(before) * 100))
    return None if pct is None else f"{ui.fr_pct(pct, signed=True)} {COMPARE_SHORT[compare]}"


def _kpi_cards(ctx: PageContext, kpis: dict[str, Metric], prior: dict[str, Metric] | None) -> None:
    for row in LAYOUT:
        for col, key in zip(st.columns(4), row, strict=True):
            delta = kpi_delta(ctx.compare, key, kpis, prior)
            hint = "Comparaison désactivée" if prior is None else ui.NO_PRIOR
            ui.kpi_card(col, LABELS[key], ui.fr_metric(kpis[key]), delta, hint, hero=key == "net_revenue")


def _alerts(ctx: PageContext, comparison: pd.DataFrame | None, series: pd.DataFrame) -> list[tuple[str, str, str]]:
    st.subheader("Signaux à surveiller")
    with st.expander("Régler les seuils d'alerte"):
        c1, c2, c3 = st.columns(3)
        drop = c1.number_input("Baisse du CA (%)", 1, 90, 10, key="th_drop", help="Alerte si le CA recule d'au moins ce pourcentage.")
        pts = c2.number_input("Recul de marge (points)", 1, 20, 2, key="th_margin")
        floor = c3.number_input("Marge minimale par catégorie (%)", 1, 80, 20, key="th_floor")
    thresholds = Thresholds(revenue_drop_pct=Decimal(drop), revenue_crash_pct=Decimal(str(max(drop * 2.5, drop + 1))),
                            margin_drop_points=Decimal(pts), category_margin_floor_pct=Decimal(floor))
    found = detect_alerts(ctx.frame, comparison, bool(series["partial"].iloc[-1]), thresholds)
    if comparison is None:
        st.caption("Les alertes de variation sont désactivées : aucune comparaison n'est sélectionnée.")
    if not found:
        ui.insight("<b>Aucun signal</b> : aucun seuil n'est franchi sur cette sélection.")
    for alert in found:
        ui.alert_box(alert.severity, alert.title, alert.detail)
    return [(a.severity, a.title, a.detail) for a in found]


def _tab_summary(ctx: PageContext, series: pd.DataFrame, notes: list[str]) -> None:
    st.subheader("À retenir")
    for note in notes:
        ui.insight(note)
    label = st.radio("Indicateur", list(MEASURES), horizontal=True, key="ov_measure")
    measure = MEASURES[label]
    left, right = st.columns([2, 1])
    with left:
        fig, table = _category_chart(ctx.frame, measure, label)
        ui.chart(fig, data=table, alt=f"{label} mensuel empilé par catégorie, du {ctx.spec.date_from:%d/%m/%Y} au {ctx.spec.date_to:%d/%m/%Y}.")
    with right:
        cities = datasets.city_table(ctx.frame)
        top = cities.iloc[0]
        ui.chart(_city_chart(ctx.frame, measure, label), data=cities,
                 alt=f"{label} par ville ; {top['Ville']} est première avec {top['Part du CA (%)']} % du chiffre d'affaires.")
    ui.chart(_mom_chart(series), data=datasets.monthly_table(series),
             alt="Croissance mensuelle du chiffre d'affaires ; les mois partiels n'ont pas de valeur.")
    if series["partial"].any():
        st.caption("Mois partiel : exclu du calcul de croissance mensuelle.")
    st.subheader("Détail par magasin")
    table = datasets.store_table(ctx.frame)
    st.dataframe(table, hide_index=True, width="stretch")
    st.download_button("Exporter le tableau (CSV)", exports.to_csv_fr(table),
                       file_name=f"magasins_{ctx.spec.date_from:%Y%m%d}_{ctx.spec.date_to:%Y%m%d}.csv", mime="text/csv")


def _tab_compare(ctx: PageContext, comparison: pd.DataFrame | None, kpis: dict[str, Metric], prior: dict[str, Metric] | None) -> None:
    if comparison is None or prior is None:
        st.info("Aucune comparaison sélectionnée. Choisissez « Comparer à » dans la barre latérale.")
        return
    window = ctx.comparison_range
    assert window is not None
    st.caption(f"Comparaison : {COMPARE_LABELS[ctx.compare].lower()} ({window[0]:%d/%m/%Y} – {window[1]:%d/%m/%Y}).")
    if comparison.empty:
        ui.alert_box("info", "Comparaison vide", "la période de comparaison ne contient aucune vente : les écarts ne sont pas calculables (N/A).")
    fig, table = _cumulative_chart(ctx, comparison)
    ui.chart(fig, data=table, alt="Deux courbes cumulées de chiffre d'affaires : la sélection et la période de comparaison.")
    rows = []
    for key, label in LABELS.items():
        now, before = kpis[key], prior[key]
        gap: str
        if now.value is None or before.value is None:
            gap = "N/A"
        elif key in NO_DELTA_KEYS:
            gap = f"{_signed(Decimal(now.value) - Decimal(before.value))} points"
        else:
            pct = period_delta_pct(int(Decimal(now.value) * 100), int(Decimal(before.value) * 100))
            gap = "N/A" if pct is None else ui.fr_pct(pct, signed=True)
        rows.append({"Indicateur": label, "Sélection": ui.fr_metric(now, compact=False),
                     "Comparaison": ui.fr_metric(before, compact=False), "Écart": gap})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    fig2, table2 = _category_compare_chart(ctx.frame, comparison, ctx.compare)
    ui.chart(fig2, data=table2, alt="Chiffre d'affaires par catégorie : sélection contre comparaison.")


def _signed(value: Decimal) -> str:
    return ui.fr_pct(value, signed=True).replace(" %", "")


def _tab_forecast(ctx: PageContext) -> None:
    dims = FilterSpec(ctx.full_frame["date"].min().date(), ctx.full_frame["date"].max().date(),
                      ctx.spec.store_cities, ctx.spec.categories, ctx.spec.segments)
    history_frame = apply_filters(ctx.full_frame, dims)
    history = monthly_series(history_frame, dims.date_from, dims.date_to)
    st.caption("La projection utilise tout l'historique des villes, catégories et segments sélectionnés, quelle que soit la période choisie.")
    projection = forecast_revenue(history)
    if projection is None:
        st.info(f"Il faut au moins {MIN_MONTHS} mois complets d'historique pour proposer une projection.")
        return
    target = float(st.number_input("Objectif mensuel de chiffre d'affaires (MAD, 0 = aucun)", 0, 100_000_000, 0, step=100_000,
                                   key="ov_target"))
    fig, table = _forecast_chart(history, projection, target)
    ui.chart(fig, data=table, alt="Courbe du chiffre d'affaires mensuel réel suivie de trois mois de projection avec une fourchette à 80 %.")
    if target > 0:
        full = history[~history["partial"]]
        reached = int((full["net_revenue_cents"] / 100 >= target).sum())
        c1, c2 = st.columns(2)
        c1.metric("Mois ayant atteint l'objectif", f"{reached} sur {len(full)}")
        nxt = float(projection["forecast_cents"].iloc[0]) / 100
        c2.metric("Projection du prochain mois", ui.fr_compact(Decimal(str(round(nxt, 2)))),
                  f"{'Objectif atteint' if nxt >= target else 'Sous l’objectif'} ({ui.fr_pct(Decimal(str(round(nxt / target * 100 - 100, 1))), signed=True)})",
                  delta_color="normal" if nxt >= target else "inverse")
    ui.alert_box("warning", "Projection indicative", "une tendance linéaire, pas un engagement. Les promotions, la saisonnalité et les ouvertures de magasins ne sont pas modélisées.")
    with st.expander("Comment la projection est-elle calculée ?"):
        st.markdown(f"Droite de tendance ajustée sur les 12 derniers mois complets (au moins {MIN_MONTHS}), prolongée de trois mois. "
                    "La fourchette à 80 % est l'intervalle de prédiction de cette droite : plus l'historique est irrégulier, plus elle est large.")


def render(ctx: PageContext) -> None:
    ui.page_header(_finding(ctx.frame), ctx.spec.describe())
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
    comparison = ctx.comparison_frame()
    kpis = compute_kpis(ctx.frame)
    prior = compute_kpis(comparison) if comparison is not None else None
    _kpi_cards(ctx, kpis, prior)
    if comparison is not None and comparison.empty:
        st.caption("Aucune vente sur la période de comparaison, donc pas d'évolution à afficher. "
                   "Choisissez une période plus courte (par exemple « Année 2026 ») ou changez « Comparer à ».")
    if ctx.is_empty:
        ui.definitions_expander()
        return

    series = monthly_series(ctx.frame, ctx.spec.date_from, ctx.spec.date_to)
    _alerts(ctx, comparison, series)
    summary, compare, forecast = st.tabs(["Synthèse", "Comparaison", "Projection et objectif"])
    with summary:
        _tab_summary(ctx, series, takeaways(ctx.frame, series))
    with compare:
        _tab_compare(ctx, comparison, kpis, prior)
    with forecast:
        _tab_forecast(ctx)
    ui.definitions_expander()
