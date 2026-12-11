"""Page 2 – Performance produits.

Responsable : **Fatim-Ezzehra** (branche ``fatim-ezzehra``), jours 9-10.

Contenu attendu (docs/07 §5) :
- Revenu et profit par catégorie (barres groupées) – ``olap.drill(ctx.frame, ["category", "product_name"])``
- Top 10 produits par revenu (barres horizontales) – ``olap.rank(ctx.frame, "product_name")``
- Nuage quantité vs marge (taille = revenu), zone « faible marge » ombrée
- Drill-down Catégorie → Produit (``st.selectbox`` de catégorie)
- Tableau des produits à faible marge – ``olap.low_margin_products``
Règles : utiliser UNIQUEMENT ``ctx.frame`` (déjà filtré), Plotly, les couleurs de docs/08,
``formatting.py`` pour les montants ; si ``ctx.is_empty`` → ``st.info(EMPTY_MESSAGE)`` et ``return``.
Ne modifier que ce fichier.
"""

from __future__ import annotations

import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext


def render(ctx: PageContext) -> None:
    st.title("Performance produits")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
        return
    st.info("Page en construction – responsable : Fatim-Ezzehra")
