"""Accessibility and display preferences. Owner: Hicham.

Preferences live in ``st.session_state`` (keys ``a11y_*``) and drive: root text size (everything is in
``rem``, so the whole UI scales), a high-contrast theme, bar patterns (so categories never depend on
colour alone), reduced motion and an always-visible keyboard focus ring. Charts get a text description
and a data table through ``ui.chart``.
"""

from __future__ import annotations

from dataclasses import dataclass

import plotly.graph_objects as go
import streamlit as st

SCALES = {"Normal": 16, "Grand": 18, "Très grand": 21}
#: Fill patterns per category (second channel next to colour).
PATTERNS = {"Electronics": "/", "Furniture": "x", "Clothing": ".", "Accessories": "+"}


@dataclass(frozen=True, slots=True)
class Prefs:
    text_px: int = 16
    high_contrast: bool = False
    patterns: bool = False
    reduce_motion: bool = False


def current() -> Prefs:
    state = st.session_state
    return Prefs(SCALES.get(str(state.get("a11y_scale", "Normal")), 16), bool(state.get("a11y_contrast", False)),
                 bool(state.get("a11y_patterns", False)), bool(state.get("a11y_motion", False)))


def sidebar_controls() -> None:
    """Sidebar block, rendered by the app shell (pages never touch it)."""
    with st.expander("Accessibilité et affichage"):
        st.select_slider("Taille du texte", options=list(SCALES), key="a11y_scale")
        st.checkbox("Contraste élevé", key="a11y_contrast", help="Texte noir, bordures marquées, quadrillage renforcé.")
        st.checkbox("Motifs sur les graphiques", key="a11y_patterns",
                    help="Ajoute une trame à chaque catégorie : le sens ne dépend plus de la seule couleur.")
        st.checkbox("Réduire les animations", key="a11y_motion")
        st.caption("Chaque graphique a une description et un tableau de données (« Voir les données »).")


def css(prefs: Prefs, surface: str, border: str, ink: str, ink_2: str, accent: str, soft: str, highlight: str) -> str:
    """The whole stylesheet (one place): base typography, cards, insights, alerts, focus ring, preferences."""
    contrast = prefs.high_contrast
    ink_main, ink_muted = ("#000000", "#1a1a1a") if contrast else (ink, ink_2)
    line = "#000000" if contrast else border
    focus = "#000000" if contrast else accent
    motion = ("*{animation:none!important;transition:none!important;scroll-behavior:auto!important}"
              if prefs.reduce_motion else "@media (prefers-reduced-motion: reduce){*{animation:none!important;transition:none!important}}")
    return f"""
<style>
  html {{ font-size: {prefs.text_px}px; }}
  body, [data-testid="stAppViewContainer"] {{ color: {ink_main}; }}
  [data-testid="stMetricValue"] {{ font-size: clamp(1.25rem, 1.75vw, 2rem) !important; font-weight: 800 !important; white-space: nowrap; }}
  [data-testid="stMetricDelta"] > div {{ white-space: normal !important; }}
  [data-testid="stMetricValue"], [data-testid="stDataFrame"], .atlas-num {{ font-variant-numeric: tabular-nums; }}
  h1 {{ font-size: 2.1rem !important; font-weight: 800 !important; letter-spacing: -0.01em; }}
  h2, h3 {{ font-size: 1.35rem !important; font-weight: 600 !important; }}
  [data-testid="stMetric"] {{ background: {soft}; border: {2 if contrast else 1}px solid {line if contrast else soft}; border-radius: 10px; padding: 18px 20px; }}
  [class*="st-key-kpi_hero"] [data-testid="stMetric"] {{ background: {highlight}; }}
  [class*="st-key-kpi_hero"] [data-testid="stMetricLabel"] p {{ color: {ink_main}; font-weight: 600; }}
  .stButton button, .stDownloadButton button {{ font-weight: 700; border-radius: 8px; }}
  [data-testid="stMetricLabel"] p {{ color: {ink_muted}; font-size: 1rem; }}
  [data-testid="stMetricDelta"] {{ font-size: 0.95rem; }}
  [data-testid="stCaptionContainer"], .stCaption {{ color: {ink_muted}; opacity: 1 !important; }}
  [data-testid="stCaptionContainer"] p {{ color: {ink_muted} !important; }}
  .atlas-badge {{ display: inline-block; padding: 2px 10px; border-radius: 999px; font-size: 0.9rem;
      background: {surface}; border: 1px solid {line}; color: {ink_muted}; }}
  .atlas-insight {{ border-left: 6px solid {highlight}; background: {surface}; padding: 10px 14px; border-radius: 0 10px 10px 0;
      margin: 6px 0; font-size: 1.05rem; border-top: 1px solid {line}; border-right: 1px solid {line}; border-bottom: 1px solid {line}; }}
  .atlas-insight b {{ color: {ink_main}; }}
  .atlas-alert {{ border: {2 if contrast else 1}px solid {line}; border-left-width: 6px; border-radius: 0 10px 10px 0;
      background: {surface}; padding: 10px 14px; margin: 6px 0; font-size: 1.02rem; }}
  .atlas-alert .sev {{ font-weight: 700; margin-right: 6px; }}
  .atlas-alert.critical {{ border-left-color: #dc3c3d; }} .atlas-alert.critical .sev {{ color: #a31d1e; }}
  .atlas-alert.warning {{ border-left-color: #fbb315; }} .atlas-alert.warning .sev {{ color: #7a5200; }}
  .atlas-alert.info {{ border-left-color: {accent}; }} .atlas-alert.info .sev {{ color: #14407c; }}
  .sr-only {{ position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden;
      clip: rect(0,0,0,0); white-space: nowrap; border: 0; }}
  :focus-visible {{ outline: 3px solid {focus} !important; outline-offset: 2px !important; }}
  {motion}
</style>
"""


def style_figure(fig: go.Figure, prefs: Prefs, pattern_by_trace_name: dict[str, str] | None = None) -> None:
    """Apply preferences to a Plotly figure: scaled fonts, high contrast, category patterns."""
    scale = prefs.text_px / 16
    if scale != 1:
        base = fig.layout.font.size or 15
        fig.update_layout(font_size=round(base * scale))
        fig.update_xaxes(tickfont_size=round(14 * scale))
        fig.update_yaxes(tickfont_size=round(14 * scale))
        fig.update_layout(height=round((fig.layout.height or 450) * min(scale, 1.2)))
    if prefs.high_contrast:
        fig.update_layout(font_color="#000000", legend_font_color="#000000")
        fig.update_xaxes(tickfont_color="#000000", linecolor="#000000", title_font_color="#000000")
        fig.update_yaxes(tickfont_color="#000000", gridcolor="#8c8c8c", linecolor="#000000", title_font_color="#000000")
    if prefs.patterns and pattern_by_trace_name:
        for trace in fig.data:
            shape = pattern_by_trace_name.get(str(trace.name))
            if shape and trace.type == "bar":
                trace.update(marker_pattern_shape=shape, marker_pattern_size=6, marker_pattern_solidity=0.35,
                             marker_pattern_fgcolor="#000000")
