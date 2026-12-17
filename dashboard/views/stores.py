"""Page 3 – Performance des magasins. Task owner: Noura.

"City" is always the STORE city here (``store_city``), not where the customer lives.
"""

from __future__ import annotations

import components.theme as theme
import plotly.graph_objects as go
import streamlit as st
from components import datasets, ui
from components.context import EMPTY_MESSAGE, PageContext
from plotly.subplots import make_subplots

from retail_bi.analytics import olap

HIERARCHY = ["store_region", "store_city", "store_name"]
LEVEL_NAMES = ("Région", "Ville", "Magasin")


def render(ctx: PageContext) -> None:
    if ctx.is_empty:
        st.title("Performance des magasins")
        st.info(EMPTY_MESSAGE)
        return
    cities = datasets.city_table(ctx.frame)
    best = cities.loc[cities["Taux de marge (%)"].idxmax()]
    ui.page_header(f"{best['Ville']} a le meilleur taux de marge : {ui.fr_pct(best['Taux de marge (%)'])}",
                   ctx.spec.describe())

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_bar(x=cities["Ville"], y=cities[datasets.REVENUE], name="Chiffre d'affaires (MAD)", marker_color=theme.SINGLE)
    fig.add_scatter(x=cities["Ville"], y=cities["Taux de marge (%)"], name="Taux de marge (%)", mode="lines+markers",
                    line=dict(color=theme.ACCENT_LINE, width=3), secondary_y=True)
    fig.update_layout(title="Chiffre d'affaires et taux de marge par ville", height=460)
    fig.update_yaxes(tickformat=".2s", secondary_y=False)
    fig.update_yaxes(title_text="Marge (%)", range=[0, float(cities["Taux de marge (%)"].max()) * 1.25], dtick=10, tickformat=".0f",
                     showgrid=False, secondary_y=True)
    ui.chart(fig, data=cities, alt="Barres du chiffre d'affaires par ville et ligne du taux de marge.")

    st.subheader("Explorer : Région → Ville → Magasin")
    path: list[str] = []
    for level, (column, label) in enumerate(zip(HIERARCHY[:-1], LEVEL_NAMES[:-1], strict=True)):
        options = list(olap.drill(ctx.frame, HIERARCHY, path)[column])
        choice = st.selectbox(label, ["(toutes)", *options], key=f"st_drill_{level}")
        if choice == "(toutes)":
            break
        path.append(choice)
    detail = olap.drill(ctx.frame, HIERARCHY, path)
    st.dataframe(
        detail.assign(**{datasets.REVENUE: detail["net_revenue_cents"] / 100,
                         datasets.PROFIT: detail["gross_profit_cents"] / 100})
        .rename(columns={HIERARCHY[len(path)]: LEVEL_NAMES[len(path)], "margin_pct": "Taux de marge (%)",
                         "orders": "Commandes", "units": "Unités"})
        [[LEVEL_NAMES[len(path)], datasets.REVENUE, datasets.PROFIT, "Taux de marge (%)", "Commandes", "Unités"]],
        hide_index=True, width="stretch",
        column_config={"Taux de marge (%)": st.column_config.NumberColumn(format="%.1f")})

    matrix = olap.pivot(ctx.frame).rename(columns=ui.fr_category)
    body = matrix.drop(index="Total", columns="Total")
    fig = go.Figure(go.Heatmap(z=body.to_numpy(), x=list(body.columns), y=list(body.index), colorscale=theme.SEQUENTIAL,
                               texttemplate="%{z:.2s}", colorbar=dict(title="MAD"),
                               hovertemplate="%{y} · %{x}<br>%{z:,.0f} MAD<extra></extra>"))
    fig.update_layout(title="Ville du magasin × catégorie (MAD)", height=440)
    ui.chart(fig, data=matrix.round(2).reset_index().rename(columns={"store_city": "Ville"}),
             alt="Carte de chaleur du chiffre d'affaires par ville et par catégorie ; les totaux sont dans le tableau.")

    st.subheader("Comparatif des magasins")
    st.dataframe(datasets.store_table(ctx.frame), hide_index=True, width="stretch")
    ui.definitions_expander()
