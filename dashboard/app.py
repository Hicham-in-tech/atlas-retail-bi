"""Atlas Retail BI dashboard: entry script, global filters and page routing.

Owner: Hicham. Each page lives in ``views/<page>.py`` and is owned by one member, who edits
only that file. Run with:  streamlit run dashboard/app.py
"""

from __future__ import annotations

import os
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

import components.theme  # noqa: F401  (registers the "atlas" Plotly template)
import pandas as pd
import streamlit as st
from components import ui
from components.context import PageContext
from views import customers, overview, products, quality, stores

from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.config import load_config
from retail_bi.demo import build_mini_sales_view
from retail_bi.warehouse.reader import WarehouseReader, read_manifest

BRAND = Path(__file__).resolve().parents[1] / "assets" / "brand"
st.set_page_config(page_title="Atlas Retail BI", page_icon=str(BRAND / "favicon.png"), layout="wide")
st.logo(str(BRAND / "logo.png"), icon_image=str(BRAND / "favicon.png"), size="large")
ui.inject_css()

FILTER_KEYS = ("f_dates", "f_cities", "f_categories", "f_segments")


def warehouse_dir() -> Path:
    """Where the pipeline publishes (override with ATLAS_WAREHOUSE_DIR, e.g. in tests)."""
    override = os.environ.get("ATLAS_WAREHOUSE_DIR")
    return Path(override) if override else load_config().path("warehouse")


@st.cache_data(show_spinner=False)
def load_view(snapshot_id: str) -> pd.DataFrame:
    """Cached per snapshot id: a new publication changes the key and refreshes the data."""
    if snapshot_id == "demo":
        return build_mini_sales_view()
    with WarehouseReader(warehouse_dir()) as reader:
        return reader.sales_view()


def current_snapshot_id() -> str:
    """Snapshot id from warehouse/current.json, or ``demo`` when nothing is published yet."""
    manifest = read_manifest(warehouse_dir())
    return str(manifest["snapshot_id"]) if manifest else "demo"


def reset_filters() -> None:
    for key in (*FILTER_KEYS, "f_preset"):
        st.session_state.pop(key, None)


PRESETS = ("Tout l'historique", "12 derniers mois", "3 derniers mois", "Année 2026", "Année 2025")


def preset_range(name: str, lo: date, hi: date) -> tuple[date, date]:
    """Quick period shortcuts, always clipped to the data range."""
    if name == "12 derniers mois":
        start = hi - timedelta(days=364)
    elif name == "3 derniers mois":
        start = hi - timedelta(days=90)
    elif name.startswith("Année"):
        year = int(name[-4:])
        return max(lo, date(year, 1, 1)), min(hi, date(year, 12, 31))
    else:
        start = lo
    return max(lo, start), hi


def sidebar_freshness() -> None:
    """Bottom of the sidebar: when the data was published and how the last quality gate went."""
    manifest = read_manifest(warehouse_dir())
    st.divider()
    st.caption("Fraîcheur des données")
    if manifest is None:
        st.caption("⚠ Aucune publication : données de démonstration")
        return
    published = datetime.fromisoformat(str(manifest["published_at"])).astimezone()
    warnings = len(manifest.get("warnings", []))
    st.caption(f"✓ Mis à jour le {published:%d/%m/%Y à %H:%M}")
    st.caption(("⚠ " + f"{warnings} avertissement(s) qualité") if warnings else "✓ Contrôles qualité réussis")
    rec = manifest.get("reconciliation", {})
    if rec:
        st.caption(f"{rec['accepted']:,} lignes acceptées sur {rec['raw_lines']:,}".replace(",", " "))


def sidebar_filters(view: pd.DataFrame) -> FilterSpec:
    lo: date = view["date"].min().date() if len(view) else date(2025, 1, 1)
    hi: date = view["date"].max().date() if len(view) else date(2026, 11, 30)

    def use_preset() -> None:
        st.session_state["f_dates"] = preset_range(st.session_state["f_preset"], lo, hi)

    with st.sidebar:
        st.header("Filtres")
        st.selectbox("Raccourci de période", PRESETS, key="f_preset", on_change=use_preset)
        picked = st.date_input("Période", value=(lo, hi), min_value=lo, max_value=hi,
                               key="f_dates", format="DD/MM/YYYY")
        cities = st.multiselect("Ville du magasin", sorted(view["store_city"].dropna().unique()),
                                key="f_cities", placeholder="Toutes les villes")
        cats = st.multiselect("Catégorie", sorted(view["category"].dropna().unique()),
                              key="f_categories", placeholder="Toutes les catégories", format_func=ui.fr_category)
        segs = st.multiselect("Segment client", sorted(view["segment"].dropna().unique()),
                              key="f_segments", placeholder="Tous les segments")
        st.button("Réinitialiser les filtres", on_click=reset_filters, width="stretch")
        sidebar_freshness()
    start, end = (picked if isinstance(picked, tuple) and len(picked) == 2 else (lo, hi))
    return FilterSpec(start, end, frozenset(cities), frozenset(cats), frozenset(segs))


def main() -> None:
    snapshot_id = current_snapshot_id()
    view = load_view(snapshot_id)
    spec = sidebar_filters(view)
    ctx = PageContext(apply_filters(view, spec), view, spec, snapshot_id)

    if ctx.is_demo:
        st.warning("Données de démonstration (mini-fixture) – l'entrepôt n'est pas encore publié.")
    st.caption(f"Snapshot : {snapshot_id}")

    def page(render: Callable[[PageContext], None]) -> Callable[[], None]:
        return lambda: render(ctx)

    nav = st.navigation(
        [
            st.Page(page(overview.render), title="Vue exécutive", url_path="overview", default=True),
            st.Page(page(products.render), title="Produits", url_path="products"),
            st.Page(page(stores.render), title="Magasins", url_path="stores"),
            st.Page(page(customers.render), title="Clients", url_path="customers"),
            st.Page(page(quality.render), title="Qualité & détail", url_path="quality"),
        ]
    )
    nav.run()


main()
