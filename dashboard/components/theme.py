"""Shared visual tokens and the Plotly template (docs/08). Owner: Hicham.

Every page imports colours from here: never type a hex code in a page file.
Categorical colours follow the ENTITY (a category keeps its colour on every page and under
every filter), never its rank. The palette was validated (CVD + normal-vision separation).
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

# --- surfaces and inks ---------------------------------------------------------------------------
PAGE = "#ffffff"
SURFACE = "#ffffff"
INK = "#101418"
INK_2 = "#5b6573"  # axis ticks/titles, legends, captions
GRID = "#eef0f3"
AXIS = "#c9ced5"
BORDER = "#e3e6ea"
SOFT = "#f4f6f8"  # card fill
ACCENT = "#ffd84a"  # the one yellow accent: highlights only, always with ink text
FONT = 'Manrope, "Segoe UI", system-ui, sans-serif'

# --- categorical: product categories (fixed order, validated) ------------------------------------
CATEGORY_COLORS: dict[str, str] = {
    "Electronics": "#0072b2",  # blue (Okabe-Ito colour-blind-safe set)
    "Furniture": "#d55e00",  # vermilion
    "Clothing": "#009e73",  # green
    "Accessories": "#e69f00",  # orange
}
CAT_ELECTRONICS, CAT_FURNITURE, CAT_CLOTHING, CAT_ACCESSORIES = CATEGORY_COLORS.values()
CATEGORY_ORDER = list(CATEGORY_COLORS)
#: Secondary encoding for scatter plots (4 hues cannot pass all-pairs CVD checks alone).
CATEGORY_SYMBOLS: dict[str, str] = {
    "Electronics": "circle", "Furniture": "square", "Clothing": "diamond", "Accessories": "triangle-up",
}

# Cities and segments are NOT colour-encoded (bars in one neutral hue + direct labels), so the
# four category hues keep one meaning across the whole app.
SINGLE = "#2f5fd0"  # one-series charts (revenue trend, city bars)
SECOND = "#101418"  # second measure in a paired chart (e.g. gross profit next to revenue)

# --- sequential (heatmap, magnitude): one hue, light -> dark -------------------------------------
SEQUENTIAL = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]

# --- diverging (MoM growth, deltas): blue <-> red around a grey midpoint ------------------------
DIVERGING = ["#dc3c3d", "#f0a3a3", "#efefef", "#9dc8f7", "#1757ac"]
POSITIVE = "#1757ac"
NEGATIVE = "#dc3c3d"

# --- status (quality gate only; always with an icon + label) -------------------------------------
STATUS = {"good": "#0aac23", "warning": "#fbb315", "serious": "#f18a59", "critical": "#dc3c3d"}
DELTA_UP_TEXT = "#006c10"

# --- waterfall (reconciliation) ------------------------------------------------------------------
WATERFALL = {"total": "#257de0", "decrease": "#8c8c8c", "result": "#1757ac"}


def _template() -> go.layout.Template:
    axis = dict(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS, tickfont=dict(color=INK_2, size=14),
                title=dict(font=dict(color=INK_2, size=14), standoff=10), showline=True, ticks="", automargin=True)
    return go.layout.Template(
        layout=dict(
            font=dict(family=FONT, color=INK, size=15),
            paper_bgcolor=SURFACE,
            plot_bgcolor=SURFACE,
            colorway=list(CATEGORY_COLORS.values()),
            margin=dict(l=8, r=8, t=104, b=8),
            title=dict(font=dict(size=19, color=INK), x=0, xanchor="left", y=0.96, yanchor="top"),
            legend=dict(orientation="h", y=1.0, yanchor="bottom", x=0, font=dict(color=INK_2, size=14)),
            hoverlabel=dict(bgcolor=SURFACE, bordercolor=AXIS, font=dict(family=FONT, color=INK)),
            xaxis=dict(axis, showgrid=False),
            yaxis=dict(axis, showgrid=True),
            bargap=0.35,
            separators=", ",  # French: decimal comma, thin-space thousands
        ),
        data=dict(
            bar=[go.Bar(marker=dict(line=dict(color=SURFACE, width=2)))],
            scatter=[go.Scatter(line=dict(width=2), marker=dict(size=9, line=dict(color=SURFACE, width=2)))],
        ),
    )


TEMPLATE_NAME = "atlas"
pio.templates[TEMPLATE_NAME] = _template()
pio.templates.default = TEMPLATE_NAME

#: Default kwargs for st.plotly_chart (no mode bar clutter, responsive width).
PLOTLY_CONFIG = {"displayModeBar": False, "locale": "fr"}

# one-series highlight drawn over bars (dark ink line)
ACCENT_LINE = "#101418"
