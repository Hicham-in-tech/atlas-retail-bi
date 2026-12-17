"""Page 4 – Analyse clients. Task owner: Aicha.

``ctx.public_mode`` replaces customer names with their identifiers everywhere on the page.
"""

from __future__ import annotations

import components.theme as theme
import plotly.graph_objects as go
import streamlit as st
from components import datasets, ui
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics.kpis import active_customers, average_order_value, repeat_purchase_rate


def render(ctx: PageContext) -> None:
    if ctx.is_empty:
        st.title("Analyse clients")
        st.info(EMPTY_MESSAGE)
        return
    segments = datasets.segment_table(ctx.frame)
    lead = segments.iloc[0]
    ui.page_header(f"Le segment {lead['Segment']} réalise {ui.fr_pct(lead['Part du CA (%)'])} du chiffre d'affaires",
                   ctx.spec.describe())
    for col, label, metric in zip(st.columns(3), ("Clients actifs", "Taux de réachat", "Panier moyen"),
                                  (active_customers(ctx.frame), repeat_purchase_rate(ctx.frame),
                                   average_order_value(ctx.frame)), strict=True):
        ui.kpi_card(col, label, ui.fr_metric(metric), None)

    buyers = ctx.frame.groupby("segment")["customer_id"].nunique().rename(index=ui.fr_segment).reindex(segments["Segment"])
    left, right = st.columns(2)
    for col, title, values, unit in (
        (left, "Chiffre d'affaires par segment (MAD)", segments[datasets.REVENUE], "MAD"),
        (right, "Clients actifs par segment", buyers, "clients"),
    ):
        fig = go.Figure(go.Bar(x=segments["Segment"], y=values.to_numpy(), marker_color=theme.SINGLE,
                               hovertemplate=f"%{{x}} : %{{y:,.0f}} {unit}<extra></extra>"))
        fig.update_layout(title=title, height=380, showlegend=False, yaxis=dict(tickformat=".2s"))
        with col:
            ui.chart(fig, alt=f"{title} : {lead['Segment']} est premier.",
                     data=segments if unit == "MAD" else buyers.rename("Clients actifs").reset_index())

    st.subheader("Les 20 meilleurs clients")
    top = datasets.customer_table(ctx.frame, top=20)
    if ctx.public_mode:
        top = top.drop(columns="Client")
        st.caption("Mode public : les noms des clients sont masqués.")
    st.dataframe(top, hide_index=True, width="stretch")

    matrix = ctx.frame.pivot_table(index="customer_city", columns="store_city", values="net_revenue_cents",
                                   aggfunc="sum", fill_value=0) / 100
    fig = go.Figure(go.Heatmap(
        z=matrix.to_numpy(), x=list(matrix.columns), y=list(matrix.index), colorscale=theme.SEQUENTIAL,
        hovertemplate="Résidence %{y}<br>Magasin %{x}<br>%{z:,.0f} MAD<extra></extra>", colorbar=dict(title="MAD")))
    fig.update_layout(title="Où achètent les clients", xaxis_title="Ville du magasin", yaxis_title="Résidence du client",
                      height=480)
    ui.chart(fig, data=matrix.round(2).reset_index().rename(columns={"customer_city": "Résidence du client"}),
             alt="Carte de chaleur : résidence du client en lignes, ville du magasin en colonnes.")
    ui.definitions_expander()
