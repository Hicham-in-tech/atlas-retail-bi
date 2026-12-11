"""Page 3 – Performance des magasins.

Responsable : **Noura** (branche ``noura``), jours 9-10.

Contenu attendu (docs/07 §5) :
- Revenu (barres) et marge % (ligne) par ville du magasin (``store_city``, pas ``customer_city`` !)
- Drill-down Région → Ville → Magasin – ``olap.drill(ctx.frame, ["store_region", "store_city", "store_name"], path)``
- Heatmap Ville × Catégorie avec totaux – ``olap.pivot(ctx.frame)`` + ``plotly.express.imshow``
- Tableau comparatif des 8 magasins (revenu, profit, marge, commandes)
Règles : UNIQUEMENT ``ctx.frame``, Plotly, couleurs de docs/08, montants via ``formatting.py`` ;
si ``ctx.is_empty`` → ``st.info(EMPTY_MESSAGE)`` et ``return``. Ne modifier que ce fichier.
"""

from __future__ import annotations

import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext


def render(ctx: PageContext) -> None:
    st.title("Performance des magasins")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
        return
    st.info("Page en construction – responsable : Noura")
