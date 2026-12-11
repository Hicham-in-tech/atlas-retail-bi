"""Page 5 – Qualité des données & détail.

Responsable : **Sara** (branche ``sara``), jours 9-10.

Contenu attendu (docs/07 §5) :
- Dernier ETL réussi, snapshot_id (``ctx.snapshot_id``), statut du quality gate
- Cascade de réconciliation (``plotly.graph_objects.Waterfall``) : brut → −doublons → −rejetés
  → −annulés → acceptés, lue depuis ``quality_report.json`` (Hicham fournira le chemin au jour 8)
- Rejets par motif (barres), tableau des rejets SANS identifiants si ``ctx.public_mode``
- Recherche texte (produit, commande) dans ``ctx.frame`` + ``st.dataframe``
- Export CSV des lignes filtrées : ``st.download_button`` ; les totaux du CSV doivent égaler
  les cartes KPI (vérifier avec ``scripts/reconcile_export.py``)
Règles : si ``ctx.is_empty`` → ``st.info(EMPTY_MESSAGE)`` et ``return``. Ne modifier que ce fichier.
"""

from __future__ import annotations

import streamlit as st
from components.context import EMPTY_MESSAGE, PageContext


def render(ctx: PageContext) -> None:
    st.title("Qualité des données & détail")
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
        return
    st.info("Page en construction – responsable : Sara")
