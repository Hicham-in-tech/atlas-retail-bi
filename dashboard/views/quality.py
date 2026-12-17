"""Page 5 – Qualité des données & détail. Task owner: Sara.

Gate status → reconciliation waterfall → rejects by reason → searchable lines with a CSV export whose
totals equal the KPI cards (check with ``python scripts/reconcile_export.py export.csv``).
"""

from __future__ import annotations

from datetime import datetime

import components.theme as theme
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from components import datasets, ui
from components.context import EMPTY_MESSAGE, PageContext

from retail_bi.analytics import exports
from retail_bi.warehouse.reader import read_manifest, read_quality_artifacts

HIDDEN_WHEN_PUBLIC = ["line_id", "order_id", "customer_id"]
SHOWN_ROWS = 500


def render(ctx: PageContext) -> None:
    manifest = read_manifest(ctx.warehouse_dir) if ctx.warehouse_dir else None
    if manifest is None:
        ui.page_header("Qualité des données & détail", ctx.spec.describe())
        st.info("Aucune publication : les contrôles qualité apparaîtront après le premier chargement.")
    else:
        _gate(ctx, manifest)
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
        return
    _detail(ctx)


def _gate(ctx: PageContext, manifest: dict) -> None:
    rec = manifest["reconciliation"]
    report, rejected = read_quality_artifacts(ctx.warehouse_dir, manifest)  # type: ignore[arg-type]
    ui.page_header(f"{ui.fr_pct(rec['accepted'] * 100 / rec['raw_lines'])} des lignes reçues sont acceptées",
                   f"Snapshot {manifest['snapshot_id']}")
    published = datetime.fromisoformat(str(manifest["published_at"])).astimezone()
    warnings = manifest.get("warnings", [])
    ui.alert_box("warning" if warnings else "info", "Contrôle qualité réussi" + (" avec avertissements" if warnings else ""),
                 f"publié le {published:%d/%m/%Y à %H:%M}" + (f" · {', '.join(ui.WARNINGS_FR.get(w, w) for w in warnings)}" if warnings else ""))

    steps = [("Lignes reçues", rec["raw_lines"], "absolute"), ("Doublons", -rec["duplicate_removed"], "relative"),
             ("Rejetées", -rec["rejected"], "relative"), ("Annulées", -rec["cancelled"], "relative"),
             ("Acceptées", rec["accepted"], "total")]
    fig = go.Figure(go.Waterfall(
        x=[s[0] for s in steps], y=[s[1] for s in steps], measure=[s[2] for s in steps],
        text=[ui.fr_int(abs(s[1])) for s in steps], textposition="outside",
        decreasing=dict(marker=dict(color=theme.WATERFALL["decrease"])),
        totals=dict(marker=dict(color=theme.WATERFALL["result"])),
        increasing=dict(marker=dict(color=theme.WATERFALL["total"]))))
    fig.update_layout(title="Réconciliation des lignes", height=440, showlegend=False,
                      yaxis=dict(range=[0, rec["raw_lines"] * 1.12]))
    ui.chart(fig, data=pd.DataFrame({"Étape": [s[0] for s in steps], "Lignes": [s[1] for s in steps]}),
             alt="Cascade : des lignes reçues aux lignes acceptées.")

    if report and report.get("rejected_by_reason"):
        reasons = pd.DataFrame(sorted(report["rejected_by_reason"].items(), key=lambda kv: kv[1]), columns=["Motif", "Lignes"])
        reasons["Motif"] = reasons["Motif"].map(lambda code: ui.REASONS_FR.get(code, code))
        fig = go.Figure(go.Bar(x=reasons["Lignes"], y=reasons["Motif"], orientation="h", marker_color=theme.SINGLE))
        fig.update_layout(title="Rejets par motif", height=max(320, 34 * len(reasons) + 120), showlegend=False)
        ui.chart(fig, data=reasons.iloc[::-1], alt="Nombre de lignes rejetées pour chaque motif.")

    if rejected is not None:
        with st.expander("Lignes rejetées (200 premières)"):
            shown = rejected.drop(columns=HIDDEN_WHEN_PUBLIC, errors="ignore") if ctx.public_mode else rejected
            st.dataframe(shown.head(200), hide_index=True, width="stretch")
            if ctx.public_mode:
                st.caption("Mode public : les identifiants sont masqués.")


def _detail(ctx: PageContext) -> None:
    st.subheader("Détail des lignes de vente")
    query = st.text_input("Rechercher un produit, une commande ou un magasin", key="q_search").strip().lower()
    frame = ctx.frame
    if query:
        columns = ["product_name", "store_name"] if ctx.public_mode else ["product_name", "store_name", "order_id"]
        mask = pd.Series(False, index=frame.index)
        for column in columns:
            mask |= frame[column].str.lower().str.contains(query, regex=False)
        frame = frame[mask]
    if frame.empty:
        st.info("Aucune ligne ne correspond à cette recherche.")
        return
    lines = datasets.sales_lines(frame, public=ctx.public_mode)
    st.caption(f"{ui.fr_int(len(lines))} lignes ; les {min(SHOWN_ROWS, len(lines))} premières sont affichées, "
               "l'export les contient toutes.")
    st.dataframe(lines.head(SHOWN_ROWS), hide_index=True, width="stretch")
    st.download_button("Exporter les lignes filtrées (CSV)", lambda: exports.to_csv_fr(lines),
                       file_name=f"export_{ctx.spec.date_from:%Y%m%d}_{ctx.spec.date_to:%Y%m%d}.csv",
                       mime="text/csv", key="q_export")
