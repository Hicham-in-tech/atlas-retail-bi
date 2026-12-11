"""Shared UI building blocks (header, KPI cards, definitions, insights). Owner: Hicham.

French number formats live here only until ``analytics/formatting.py`` (Fatim-Ezzehra) lands;
then ``fr_*`` below become thin wrappers over it. Pages never format numbers themselves.
"""

from __future__ import annotations

from decimal import Decimal

import plotly.graph_objects as go
import streamlit as st

import components.theme as theme
from retail_bi.analytics.kpis import Metric

NBSP = " "  # narrow no-break space: French thousands separator


def _num(value: float | Decimal, decimals: int) -> str:
    text = f"{value:,.{decimals}f}"
    return text.replace(",", NBSP).replace(".", ",")


def fr_int(value: int | Decimal | None) -> str:
    return "N/A" if value is None else _num(Decimal(value), 0)


def fr_money(value: Decimal | int | None) -> str:
    """Exact amount: ``1 234 567,89 MAD``."""
    return "N/A" if value is None else f"{_num(Decimal(value), 2)} MAD"


def fr_compact(value: Decimal | int | None) -> str:
    """Card format: ``1,23 M MAD`` / ``12,5 k MAD`` / exact below 1 000."""
    if value is None:
        return "N/A"
    v = Decimal(value)
    if abs(v) >= 1_000_000:
        return f"{_num(v / 1_000_000, 2)} M MAD"
    if abs(v) >= 1_000:
        return f"{_num(v / 1_000, 1)} k MAD"
    return fr_money(v)


def fr_pct(value: Decimal | float | None, signed: bool = False) -> str:
    if value is None:
        return "N/A"
    text = _num(Decimal(str(value)), 1)
    return f"+{text} %" if signed and Decimal(str(value)) > 0 else f"{text} %"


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


_CSS = f"""
<style>
  html, body, [class*="st-"] {{ font-size: 16px; }}`n  [data-testid="stMetricValue"] {{ font-size: 2.4rem !important; font-weight: 700 !important; }}`n  [data-testid="stMetricValue"], [data-testid="stDataFrame"], .atlas-num {{
      font-variant-numeric: tabular-nums;
  }}
  h1 {{ font-size: 2.1rem !important; font-weight: 700 !important; letter-spacing: -0.01em; }}
  h2, h3 {{ font-size: 1.35rem !important; font-weight: 600 !important; }}
  [data-testid="stMetric"] {{
      background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; border-radius: 14px; padding: 18px 20px;
  }}
  [data-testid="stMetricLabel"] p {{ color: {theme.INK_2}; font-size: 1rem; }}`n  [data-testid="stMetricDelta"] {{ font-size: 0.95rem; }}
  .atlas-badge {{
      display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.9rem;
      background: {theme.SURFACE}; border: 1px solid {theme.BORDER}; color: {theme.INK_2};
  }}
  .atlas-insight {{
      border-left: 3px solid {theme.SINGLE}; background: {theme.SURFACE}; padding: 10px 14px;
      border-radius: 0 10px 10px 0; margin: 6px 0; font-size: 1.05rem;
  }}
  .atlas-insight b {{ color: {theme.INK}; }}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def page_header(finding: str, subtitle: str) -> None:
    """The title states the finding; the subtitle names the scope (period, snapshot)."""
    st.title(finding)
    st.markdown(f'<span class="atlas-badge">{subtitle}</span>', unsafe_allow_html=True)


def kpi_card(column: st.delta_generator.DeltaGenerator, label: str, value: str, delta: str | None,
             help_text: str | None = None, inverse: bool = False) -> None:
    """One KPI card. No delta (and a tooltip) when the prior period is not comparable."""
    with column:
        st.metric(label, value, delta, delta_color="inverse" if inverse else "normal",
                  help=help_text if delta is None else None)


def chart(fig: go.Figure) -> None:
    """The only way pages draw a Plotly chart: ``theme=None`` keeps our template (Streamlit's own theme
    would move the legend over the title and change fonts)."""
    st.plotly_chart(fig, theme=None, config=theme.PLOTLY_CONFIG, width="stretch")


NO_PRIOR ="Pas de période comparable"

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
