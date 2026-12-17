"""Page 2 – Performance produits. Task owner: Fatim-Ezzehra.

Reading order: finding → category revenue and margin → top 10 products → quantity against margin
→ drill-down Category → Product → low-margin products.
"""

from __future__ import annotations

import components.theme as theme
import plotly.graph_objects as go
import streamlit as st
from components import datasets, ui
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics import olap

HIERARCHY = ["category", "product_name"]


def render(ctx: PageContext) -> None:
    if ctx.is_empty:
        st.title("Performance produits")
        st.info(EMPTY_MESSAGE)
        return
    categories = olap.drill(ctx.frame, HIERARCHY)
    best = categories.iloc[0]
    share = best["net_revenue_cents"] * 100 / categories["net_revenue_cents"].sum()
    ui.page_header(f"{ui.fr_category(best['category'])} porte {ui.fr_pct(share)} du chiffre d'affaires", ctx.spec.describe())

    names = [ui.fr_category(c) for c in categories["category"]]
    fig = go.Figure()
    fig.add_bar(x=names, y=categories["net_revenue_cents"] / 100, name="Chiffre d'affaires", marker_color=theme.SINGLE)
    fig.add_bar(x=names, y=categories["gross_profit_cents"] / 100, name="Marge brute", marker_color=theme.SECOND)
    fig.update_layout(title="Chiffre d'affaires et marge par catégorie (MAD)", barmode="group", height=440,
                      yaxis=dict(tickformat=".2s"))
    ui.chart(fig, data=datasets.category_table(ctx.frame),
             alt=f"Barres par catégorie ; {names[0]} est la première en chiffre d'affaires.")

    left, right = st.columns(2)
    with left:
        top = olap.rank(ctx.frame, "product_name", n=10).iloc[::-1]
        fig = go.Figure(go.Bar(x=top["net_revenue_cents"] / 100, y=top["product_name"], orientation="h",
                               marker_color=theme.SINGLE, hovertemplate="%{y} : %{x:,.0f} MAD<extra></extra>"))
        fig.update_layout(title="Top 10 des produits (MAD)", height=500, showlegend=False, xaxis=dict(tickformat=".2s"))
        ui.chart(fig, data=datasets.product_table(ctx.frame).head(10), alt="Les dix produits au plus fort chiffre d'affaires.")
    with right:
        _scatter(ctx)

    st.subheader("Explorer une catégorie")
    choice = st.selectbox("Catégorie à détailler", list(categories["category"]), format_func=ui.fr_category, key="pr_category")
    detail = datasets.product_table(ctx.frame[ctx.frame["category"] == choice])
    st.dataframe(detail, hide_index=True, width="stretch")

    st.subheader("Produits très vendus à faible marge")
    threshold = st.slider("Seuil de marge (%)", 0, 40, 15, key="pr_threshold")
    low = olap.low_margin_products(ctx.frame, float(threshold))
    if low.empty:
        ui.insight(f"<b>Aucun produit</b> parmi les plus vendus n'a une marge inférieure à {threshold} %.")
    else:
        st.dataframe(datasets.product_table(ctx.frame[ctx.frame["product_id"].isin(low["product_id"])]),
                     hide_index=True, width="stretch")
    ui.definitions_expander()


def _scatter(ctx: PageContext) -> None:
    products = olap.drill(ctx.frame.assign(label=ctx.frame["product_name"] + "|" + ctx.frame["category"]), ["label"])
    products[["product", "category"]] = products["label"].str.split("|", n=1, expand=True)
    biggest = products["net_revenue_cents"].max() or 1
    fig = go.Figure()
    for category in theme.CATEGORY_ORDER:
        part = products[products["category"] == category]
        if part.empty:
            continue
        fig.add_scatter(x=part["units"], y=part["margin_pct"], mode="markers", name=ui.fr_category(category),
                        text=part["product"], hovertemplate="%{text}<br>%{x} unités · marge %{y:.1f} %<extra></extra>",
                        marker=dict(color=theme.CATEGORY_COLORS[category], symbol=theme.CATEGORY_SYMBOLS[category],
                                    size=(8 + 26 * (part["net_revenue_cents"] / biggest) ** 0.5)))
    fig.add_hrect(y0=min(0.0, float(products["margin_pct"].min())), y1=15, fillcolor=theme.NEGATIVE, opacity=0.08,
                  line_width=0, annotation_text="Marge faible (< 15 %)", annotation_position="bottom right")
    fig.update_layout(title="Quantité vendue et taux de marge", height=500, xaxis_title="Unités", yaxis_title="Marge (%)")
    ui.chart(fig, data=datasets.product_table(ctx.frame), alt="Nuage de points : un produit par point, unités en abscisse, "
             "marge en ordonnée, taille selon le chiffre d'affaires.")
