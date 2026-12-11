"""Page 4 – Analyse clients.

Responsable : **Aicha** (branche ``aicha``), jours 9-10.

Contenu attendu (docs/07 §5) :
- Cartes : clients actifs, taux de réachat – ``kpis.active_customers`` / ``kpis.repeat_purchase_rate``
- Répartition par segment (barres ou anneau) : revenu et nombre de clients
- Top 20 clients par revenu (si ``ctx.public_mode`` : afficher ``customer_id`` sans le nom)
- Matrice résidence client (``customer_city``) × ville du magasin (``store_city``),
  libellée « Résidence du client » vs « Ville du magasin »
Règles : UNIQUEMENT ``ctx.frame``, Plotly, couleurs de docs/08, ``formatting.py`` ;
si ``ctx.is_empty`` → ``st.info(EMPTY_MESSAGE)`` et ``return``. Ne modifier que ce fichier.
"""

from __future__ import annotations

import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext


def render(ctx: PageContext) -> None:
    st.title("Analyse clients")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
        return
    st.info("Page en construction – responsable : Aicha")
