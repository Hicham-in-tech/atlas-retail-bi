"""Shared UI building blocks (header, KPI cards, definitions, insights). Owner: Hicham.

Number formats come from ``analytics/formatting.py``; pages never format numbers themselves.
"""

from __future__ import annotations

from decimal import Decimal
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import components.theme as theme
from components import a11y
from retail_bi.analytics import exports, formatting
from retail_bi.analytics.kpis import Metric


def fr_int(value: int | Decimal | None) -> str:
    return formatting.format_count(None if value is None else int(value))


def fr_money(value: Decimal | int | None) -> str:
    """Exact amount: ``1 234 567,89 MAD``."""
    return formatting.format_mad(None if value is None else Decimal(value))


def fr_compact(value: Decimal | int | None) -> str:
    """Card format: ``1,23 M MAD`` / ``12,5 k MAD`` / exact below 1 000."""
    return formatting.format_compact_mad(None if value is None else Decimal(value))


def fr_pct(value: Decimal | float | None, signed: bool = False) -> str:
    text = formatting.format_pct(value)
    return f"+{text}" if signed and value is not None and Decimal(str(value)) > 0 else text


MONTHS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
          "novembre", "décembre")


MONTHS_SHORT = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")


def fr_month(period: object, short: bool = False) -> str:
    """``2026-11`` -> ``novembre 2026`` (short: ``nov. 2026``)."""
    year, month = str(period)[:7].split("-")
    index = int(month) - 1
    return f"{(MONTHS_SHORT if short else MONTHS)[index]} {year}"


CATEGORIES_FR = {"Electronics": "Électronique", "Furniture": "Mobilier", "Clothing": "Vêtements",
                 "Accessories": "Accessoires"}


SEGMENTS_FR = {"Consumer": "Particuliers", "Small Business": "Petites entreprises", "Corporate": "Grandes entreprises"}
REASONS_FR = {
    "INVALID_QUANTITY": "Quantité invalide", "KEY_CONFLICT": "Conflit de clé", "INVALID_DISCOUNT": "Remise invalide",
    "MISSING_DATE": "Date manquante", "ORDER_INCOHERENT": "Commande incohérente", "UNKNOWN_PRODUCT": "Produit inconnu",
    "UNKNOWN_CUSTOMER": "Client inconnu", "UNKNOWN_STORE": "Magasin inconnu", "INVALID_DATE": "Date invalide",
    "INVALID_PRICE": "Prix invalide", "INVALID_STATUS": "Statut invalide", "DATE_OUT_OF_RANGE": "Date hors période",
    "MISSING_REQUIRED": "Identifiant manquant", "INVALID_ID_FORMAT": "Identifiant mal formé",
    "INVALID_CATEGORY": "Catégorie invalide", "INVALID_SEGMENT": "Segment invalide", "INVALID_COST": "Coût invalide",
}
WARNINGS_FR = {"reject_rate": "taux de rejet élevé", "cancel_rate": "taux d'annulation inhabituel"}


def fr_segment(name: str) -> str:
    return SEGMENTS_FR.get(name, name)


def fr_category(name: str) -> str:
    return CATEGORIES_FR.get(name, name)


def fr_metric(metric: Metric, compact: bool = True) -> str:
    if metric.value is None:
        return "N/A"
    if metric.unit == "MAD":
        return fr_compact(metric.value) if compact else fr_money(metric.value)
    if metric.unit == "%":
        return fr_pct(metric.value)
    return fr_int(metric.value)


def inject_css() -> None:
    """Stylesheet for the current accessibility preferences (text size, contrast, motion)."""
    st.markdown(a11y.css(a11y.current(), theme.SURFACE, theme.BORDER, theme.INK, theme.INK_2, theme.SINGLE,
                         theme.SOFT, theme.ACCENT),
                unsafe_allow_html=True)

def page_header(finding: str, subtitle: str) -> None:
    """The title states the finding; the subtitle names the scope (period, snapshot)."""
    st.title(finding)
    st.markdown(f'<span class="atlas-badge">{subtitle}</span>', unsafe_allow_html=True)


def kpi_card(column: st.delta_generator.DeltaGenerator, label: str, value: str, delta: str | None,
             help_text: str | None = None, inverse: bool = False, hero: bool = False) -> None:
    """One KPI card. No delta (and a tooltip) when the prior period is not comparable."""
    with column, st.container(key="kpi_hero" if hero else None):
        st.metric(label, value, delta, delta_color="inverse" if inverse else "normal",
                  help=help_text if delta is None else None)


def _patterns() -> dict[str, str]:
    """Pattern per trace name, for English and French category names."""
    return {**a11y.PATTERNS, **{CATEGORIES_FR[k]: v for k, v in a11y.PATTERNS.items()}}


def chart(fig: go.Figure, *, alt: str | None = None, data: pd.DataFrame | None = None, key: str | None = None) -> None:
    """The only way pages draw a Plotly chart.

    ``theme=None`` keeps our template (Streamlit's own theme would move the legend over the title).
    ``alt`` is a text description for screen readers; ``data`` is the table behind the chart, offered in an
    expander with a CSV download, so every figure is reachable without seeing the graphic.
    """
    prefs = a11y.current()
    a11y.style_figure(fig, prefs, _patterns())
    if alt:
        st.markdown(f'<p class="sr-only" role="note">{escape(alt)}</p>', unsafe_allow_html=True)
    st.plotly_chart(fig, theme=None, config=theme.PLOTLY_CONFIG, width="stretch")
    if data is not None:
        title = str(fig.layout.title.text or "graphique")
        with st.expander(f"Voir les données : {title}"):
            st.dataframe(data, hide_index=True, width="stretch")
            st.download_button("Télécharger ces données (CSV)", exports.to_csv_fr(data),
                               file_name=f"{_slug(title)}.csv", mime="text/csv", key=key or f"dl-{_slug(title)}")


def _slug(text: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in text.lower()).strip("-")[:60] or "donnees"


_ALERT_LABEL = {"critical": "⛔ Critique", "warning": "⚠ Attention", "info": "ℹ Information"}


def alert_box(severity: str, title: str, detail: str) -> None:
    """Severity is shown with an icon AND a word, never by colour alone."""
    st.markdown(f'<div class="atlas-alert {escape(severity)}" role="status"><span class="sev">{_ALERT_LABEL.get(severity, severity)}</span>'
                f"<b>{escape(title)}</b> — {escape(detail)}</div>", unsafe_allow_html=True)


NO_PRIOR = "Pas de période comparable"

DEFINITIONS: tuple[tuple[str, str], ...] = (
    ("Chiffre d'affaires net", "Somme des montants nets des lignes acceptées : quantité × prix unitaire × (1 − remise), "
                               "arrondi au centime par ligne. Les ventes annulées sont exclues."),
    ("Marge brute", "Chiffre d'affaires net − coût des marchandises vendues (quantité × coût unitaire). "
                    "Elle peut être négative sur une ligne."),
    ("Taux de marge", "Marge brute ÷ chiffre d'affaires net × 100. « N/A » si le chiffre d'affaires est nul."),
    ("Commandes", "Nombre de commandes distinctes ayant au moins une ligne dans la sélection."),
    ("Panier moyen", "Chiffre d'affaires net des lignes sélectionnées ÷ commandes distinctes ayant au moins une de ces lignes."),
    ("Unités vendues", "Somme des quantités des lignes acceptées."),
    ("Clients actifs", "Clients distincts ayant au moins une ligne dans la sélection."),
    ("Taux de réachat", "Clients avec au moins 2 commandes distinctes ÷ clients actifs × 100."),
    ("Évolution vs période précédente", "Variation du total par rapport à la période de même durée qui précède "
                                        "immédiatement la sélection. « N/A » si cette période est vide."),
    ("Croissance mensuelle", "Variation du chiffre d'affaires d'un mois sur le précédent. Les mois partiels sont "
                             "exclus ; un mois sans vente vaut 0, jamais « manquant »."),
)


def definitions_expander() -> None:
    with st.expander("Définitions des indicateurs"):
        for term, text in DEFINITIONS:
            st.markdown(f"**{term}** — {text}")


def insight(text_html: str) -> None:
    st.markdown(f'<div class="atlas-insight">{text_html}</div>', unsafe_allow_html=True)
