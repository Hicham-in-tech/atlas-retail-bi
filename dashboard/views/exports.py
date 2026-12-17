"""Page 6 – Centre d'exports. Owner: Hicham.

Everything a user may need to take away: a printable report (PDF via the browser), an Excel workbook, one CSV
per table, the rejected lines with the reason in French, and the publication history of the warehouse.
Each file is built from the same tables as the screens (``components/datasets.py``).
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st
from components import datasets, ui
from components.context import COMPARE_LABELS, EMPTY_MESSAGE, PageContext

from retail_bi.analytics import exports
from retail_bi.analytics.alerts import detect_alerts
from retail_bi.analytics.kpis import compute_kpis
from retail_bi.analytics.timeseries import monthly_series
from retail_bi.warehouse.reader import read_manifest, read_publications, read_quality_artifacts
from views import overview

REASONS = {
    "INVALID_QUANTITY": "Quantité invalide", "KEY_CONFLICT": "Conflit de clé (même ligne, contenus différents)",
    "INVALID_DISCOUNT": "Remise invalide", "MISSING_DATE": "Date manquante", "ORDER_INCOHERENT": "Commande incohérente",
    "UNKNOWN_PRODUCT": "Produit inconnu", "UNKNOWN_CUSTOMER": "Client inconnu", "UNKNOWN_STORE": "Magasin inconnu",
    "INVALID_DATE": "Date invalide", "INVALID_PRICE": "Prix invalide", "INVALID_STATUS": "Statut invalide",
    "DATE_OUT_OF_RANGE": "Date hors période", "MISSING_REQUIRED": "Identifiant manquant",
}


def _stamp(ctx: PageContext) -> str:
    return f"{ctx.spec.date_from:%Y%m%d}_{ctx.spec.date_to:%Y%m%d}"


def _tables(ctx: PageContext, series: pd.DataFrame) -> dict[str, pd.DataFrame]:
    return {
        "Mensuel": datasets.monthly_table(series), "Catégories": datasets.category_table(ctx.frame),
        "Villes": datasets.city_table(ctx.frame), "Magasins": datasets.store_table(ctx.frame),
        "Segments": datasets.segment_table(ctx.frame), "Produits": datasets.product_table(ctx.frame),
        "Clients (top 100)": datasets.customer_table(ctx.frame).drop(columns=["Client"] if ctx.public_mode else []),
    }


def _report(ctx: PageContext, series: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> str:
    comparison = ctx.comparison_frame()
    kpis = compute_kpis(ctx.frame)
    prior = compute_kpis(comparison) if comparison is not None else None
    cards = [exports.ReportKpi(overview.LABELS[k], ui.fr_metric(kpis[k]), overview.kpi_delta(ctx.compare, k, kpis, prior))
             for row in overview.LAYOUT for k in row]
    alerts = [(a.severity, a.title, a.detail) for a in detect_alerts(ctx.frame, comparison, bool(series["partial"].iloc[-1]))]
    scope = f"{ctx.spec.describe()} · comparaison : {COMPARE_LABELS[ctx.compare].lower()}"
    return exports.build_report_html(
        title="Rapport de performance – Atlas Retail BI", scope=scope, generated=f"{datetime.now():%d/%m/%Y à %H:%M}",
        snapshot=ctx.snapshot_id, kpis=cards, alerts=alerts, takeaways=overview.takeaways(ctx.frame, series),
        tables={k: tables[k] for k in ("Mensuel", "Catégories", "Villes", "Magasins")})


def _file_cards(ctx: PageContext, series: pd.DataFrame, tables: dict[str, pd.DataFrame]) -> None:
    stamp = _stamp(ctx)
    st.subheader("Rapport et classeur")
    left, right = st.columns(2)
    with left:
        st.markdown("**Rapport imprimable (HTML)**  \nIndicateurs, signaux, tableaux. Ouvrez-le puis *Imprimer → Enregistrer en PDF*.")
        st.download_button("Télécharger le rapport", _report(ctx, series, tables), file_name=f"rapport_{stamp}.html",
                           mime="text/html", key="dl_report")
    with right:
        st.markdown("**Classeur Excel (.xlsx)**  \nUne feuille par tableau, plus une feuille « Lisez-moi » décrivant la sélection.")
        readme = [("Application", "Atlas Retail BI"), ("Période", f"{ctx.spec.date_from:%d/%m/%Y} – {ctx.spec.date_to:%d/%m/%Y}"),
                  ("Filtres", ctx.spec.describe()), ("Snapshot", ctx.snapshot_id), ("Unité", "Dirhams (MAD)")]
        st.download_button("Télécharger le classeur", lambda: exports.build_workbook(tables, readme),
                           file_name=f"atlas_{stamp}.xlsx", key="dl_xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    st.subheader("Tableaux en CSV")
    st.caption("Séparateur « ; », virgule décimale, encodage UTF-8 : s'ouvre directement dans Excel en français.")
    names = [*tables, "Lignes de vente"]
    cols = st.columns(4)
    for i, name in enumerate(names):
        with cols[i % 4]:
            if name == "Lignes de vente":
                st.download_button(f"{name} ({len(ctx.frame):,} lignes)".replace(",", " "),
                                   lambda: exports.to_csv_fr(datasets.sales_lines(ctx.frame, public=ctx.public_mode)),
                                   file_name=f"lignes_vente_{stamp}.csv", mime="text/csv", key="dl_lines", width="stretch")
            else:
                st.download_button(name, exports.to_csv_fr(tables[name]), file_name=f"{name.split(' ')[0].lower()}_{stamp}.csv",
                                   mime="text/csv", key=f"dl_{name}", width="stretch")


def _quality_section(ctx: PageContext) -> None:
    st.subheader("Lignes rejetées")
    manifest = read_manifest(ctx.warehouse_dir) if ctx.warehouse_dir else None
    if ctx.warehouse_dir is None or manifest is None:
        st.info("Aucune publication : pas de lignes rejetées à exporter.")
        return
    report, rejected = read_quality_artifacts(ctx.warehouse_dir, manifest)
    rec = manifest.get("reconciliation", {})
    if rec:
        st.markdown(f"Sur **{ui.fr_int(rec['raw_lines'])}** lignes reçues : **{ui.fr_int(rec['accepted'])}** acceptées, "
                    f"{ui.fr_int(rec['cancelled'])} annulées, {ui.fr_int(rec['duplicate_removed'])} doublons retirés, "
                    f"**{ui.fr_int(rec['rejected'])}** rejetées. Aucune ligne n'est perdue : le total est équilibré.")
    if report and report.get("rejected_by_reason"):
        reasons = pd.DataFrame([{"Motif": REASONS.get(k, k), "Code": k, "Lignes": v} for k, v in report["rejected_by_reason"].items()])
        st.dataframe(reasons, hide_index=True, width="stretch")
    if rejected is not None:
        if ctx.public_mode:
            rejected = rejected.drop(columns=["line_id", "order_id", "customer_id"], errors="ignore")
        out = rejected.assign(motif=rejected["reason_code"].map(lambda c: REASONS.get(c, c)))
        st.download_button(f"Télécharger les {len(out):,} lignes rejetées (CSV)".replace(",", " "), exports.to_csv_fr(out),
                           file_name=f"lignes_rejetees_{manifest['snapshot_id']}.csv", mime="text/csv", key="dl_rejected")
        st.caption("Chaque ligne indique le numéro dans le fichier source et le motif : la correction se fait à la source.")


def _history_section(ctx: PageContext) -> None:
    st.subheader("Historique des publications")
    records = read_publications(ctx.warehouse_dir) if ctx.warehouse_dir else []
    if not records:
        st.info("Aucune publication enregistrée.")
        return
    rows = []
    for r in records:
        published = datetime.fromisoformat(str(r["published_at"])).astimezone()
        rows.append({"Publié le": f"{published:%d/%m/%Y %H:%M}", "Snapshot": r["snapshot_id"], "Jeu de données": r.get("dataset", ""),
                     "Lignes de faits": ui.fr_int(r.get("row_counts", {}).get("fact_sales")),
                     "CA net (MAD)": ui.fr_money(r.get("totals_cents", {}).get("net_revenue", 0) / 100),
                     "Avertissements": ", ".join(r.get("warnings", [])) or "aucun",
                     "Actuel": "✓ oui" if str(r["snapshot_id"]) == ctx.snapshot_id else ""})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption("Seuls les 3 derniers snapshots sont conservés sur disque ; l'historique reste complet.")


def render(ctx: PageContext) -> None:
    ui.page_header("Exporter les données de la sélection", ctx.spec.describe())
    if ctx.is_empty:
        st.info(EMPTY_MESSAGE)
    else:
        series = monthly_series(ctx.frame, ctx.spec.date_from, ctx.spec.date_to)
        _file_cards(ctx, series, _tables(ctx, series))
    _quality_section(ctx)
    _history_section(ctx)
