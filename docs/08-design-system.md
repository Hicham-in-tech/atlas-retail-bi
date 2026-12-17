# Atlas Retail BI - dashboard design system

The audience is a **retail executive**, who reads in seconds and acts on the result. Every rule below serves readability, accurate numbers, and the same meaning on every page. The code tokens are in [`dashboard/components/theme.py`](../dashboard/components/theme.py) and the Streamlit theme is in [`.streamlit/config.toml`](../.streamlit/config.toml). **Never type a hex code in a page file.**

## 1. Principles

1. **The finding is the title.** "Casablanca generates 35 % of revenue" beats "Revenue by city".
2. **One meaning per colour.** The four category hues mean only categories, everywhere. Cities and segments are not colour-encoded: they get bars in one neutral hue with direct labels.
3. **Colour follows the entity, never its rank.** Furniture is orange on every page and under every filter.
4. **One axis per chart.** Never use a dual-axis chart. Revenue and margin % go in two charts, or in a bar chart plus a text label.
5. **Thin marks, quiet chrome.** Light gridlines on the value axis only, no chart borders, no 3D, and no pie charts with more than 4 slices.
6. **Every number is traceable.** Each page has a "Définitions des indicateurs" expander that matches `kpis.py` word for word.

## 2. Colour tokens

Visual language (v4), shared with the team's timetable application: white page, near-black ink, soft grey
fills, thin rules, **one yellow accent**, Manrope with heavy headings, navigation bar on top.

| Role | Token | Value |
|---|---|---|
| Page and chart background | `PAGE` / `SURFACE` | `#ffffff` |
| Card fill, sidebar | `SOFT` | `#f4f6f8` |
| Borders | `BORDER` | `#e3e6ea` |
| Primary text, active navigation, buttons | `INK` | `#101418` |
| Secondary text | `INK_2` | `#5b6573` |
| Accent (headline KPI, insight rule): highlights only, always with ink text | `ACCENT` | `#ffd84a` |
| Single-series charts | `SINGLE` | `#2f5fd0` |

### Categories (from the Okabe-Ito colour-blind-safe set)
| Category | Colour | Scatter symbol | Pattern (accessibility panel) |
|---|---|---|---|
| Electronics | `#0072b2` blue | circle | `/` |
| Furniture | `#d55e00` vermilion | square | `x` |
| Clothing | `#009e73` green | diamond | `.` |
| Accessories | `#e69f00` orange | triangle | `+` |

Colour is never the only cue: category charts carry a legend and a data table, scatter plots also use symbols.

### Other scales
* **Sequential** (City × Category heatmap): one blue ramp, light to dark (`SEQUENTIAL`, 7 steps). The lightest step means "near zero".
* **Diverging** (month-on-month growth, deltas): red `#dc3c3d` ← grey `#efefef` → blue `#1757ac`. The midpoint is always grey.
* **Status** (quality page only): good `#0aac23`, warning `#fbb315`, serious `#f18a59`, critical `#dc3c3d`. Always pair the colour with an icon and a label (✓ Réussi, ⚠ Avertissement, ✕ Échec). Never use a status colour as a series colour.
* **Waterfall** (reconciliation): totals in blue, decreases in grey, the final "accepted" bar in dark blue.

## 3. Typography and numbers

* Manrope everywhere, served from `dashboard/static` (OFL licence alongside), with `Segoe UI` / system sans as fallback.
* Page title 28 px, section title 18 px, body 15–16 px, captions 13 px. Nothing smaller than 12 px.
* French formats, all produced by `analytics/formatting.py`:

| Value | Format |
|---|---|
| Amount | `1 234 567,89 MAD` |
| Compact (cards) | `1,23 M MAD` · `12,5 k MAD` |
| Percent | `27,6 %` |
| Count | `12 345` |
| Date | `01/03/2026` · month `mars 2026` |
| No value | `N/A` (never `0`, never `nan`) |

* Use tabular figures only in tables and axes.

## 4. Layout

```
┌ Sidebar (filters) ┐┌──────────────────────── Page ───────────────────────────┐
│ Période           ││ Title = finding                       Période · Snapshot│
│ Ville du magasin  ││ [KPI][KPI][KPI][KPI]                                    │
│ Catégorie         ││ [KPI][KPI][KPI][KPI]                                    │
│ Segment client    ││ ┌──── main chart (2/3) ────┐ ┌─ side chart (1/3) ─┐ │
│ [Réinitialiser]   ││ └──────────────────────────┘ └────────────────────┘ │
│ ── Fraîcheur ──   ││ ┌──── detail table / drill-down (full width) ───────┐ │
└───────────────────┘└─────────────────────────────────────────────────────────┘
```
* `layout="wide"`, at most 4 KPI cards per row, and two chart columns at most (`st.columns([2, 1])`).
* Filters live only in the sidebar (global). Page-local controls (drill path, roll-up level) go in one row directly above the chart they control.

## 5. Components

**KPI card** (`st.metric` in a bordered container): label in sentence case, the value in compact format, and a delta versus the prior period shown as `+4,2 %` in green or `−1,3 %` in red. Use `delta_color="inverse"` for costs. If the prior period is N/A, show no delta and add the help text "Pas de période comparable".

**Charts** (Plotly, `template="atlas"`, `config=PLOTLY_CONFIG`):
* Bars: horizontal for ranked lists (top 10), vertical for time. Sort by value. Direct value labels on at most 10 bars.
* Lines: 2 px, markers only at the ends or for highlighted points. A verified-zero month is a hollow marker; a missing month is a gap; a partial month gets the label "(partiel)".
* Heatmap: sequential blue, a value in each cell, and a totals row and column shown as a separate table.
* Hover tooltip on every chart: entity, formatted value, share of total.
* Legends sit horizontally above the plot, left-aligned. A single series gets no legend.

**Empty state:** `st.info("Aucune vente ne correspond à ces filtres – élargissez la période ou retirez un filtre.")` and no chart at all.

**Demo banner:** `st.warning` while the demo data is in use.

## 6. UX patterns (v3)

These patterns are implemented in `dashboard/components/ui.py` and shown with real data in [`app-tour.html`](app-tour.html). A page owner uses them instead of writing their own.

| Pattern | Rule | Helper |
|---|---|---|
| Finding title | The H1 states what the data says for the **current selection** (`Casablanca génère 34,5 % du chiffre d'affaires`). It falls back to the page name when the selection is empty. | `ui.page_header(finding, subtitle)` |
| Scope badges | Under the title: period and active filters. The snapshot id sits in a caption. | `ui.page_header` |
| KPI cards | Max 4 per row, two rows on the executive page. Compact value, delta vs the prior period of equal length, no delta (tooltip `Pas de période comparable`) when the prior period is empty. Ratios (margin %, repeat %) carry no delta. | `ui.kpi_card` |
| Takeaways (« À retenir ») | Up to three generated sentences: best month, most/least profitable category, leading segment. Always computed from the filtered numbers. | `ui.insight` |
| Period shortcuts | Sidebar select above the date range: whole history, last 12 months, last 3 months, a calendar year. Always clipped to the data range. | `app.preset_range` |
| Data freshness | Bottom of the sidebar: publication time, quality status, accepted/raw line count. | `app.sidebar_freshness` |
| Export | Every detail table has a CSV export (`;` separator, UTF-8 with BOM so Excel opens accents correctly). | `st.download_button` |
| Definitions | A « Définitions des indicateurs » expander on every page, kept word for word in line with `analytics/kpis.py`. | `ui.definitions_expander` |
| Comparison | One global `Comparer à` select. Deltas say which window they use (`vs période précédente`, `vs même période N-1`). Ratios compare in points. | `PageContext.comparison_frame()` |: info message, no chart. No data published: demo banner. No value: `N/A`. | `EMPTY_MESSAGE` |

### Changes from v2
* Category tokens are also exported as `CAT_ELECTRONICS`, `CAT_FURNITURE`, `CAT_CLOTHING`, `CAT_ACCESSORIES`.
* Waterfall decreases use the neutral grey `#8c8c8c`.
* Numeric figures use tabular numerals everywhere (cards, tables, axes).
* French number formats currently live in `ui.py` and move to `analytics/formatting.py` when Fatim-Ezzehra's module lands.

## 7. Accessibility checklist (run it before merging a page)
- [ ] No hex codes in the page; all colours come from `theme.py`
- [ ] Category charts carry direct labels or offer a table toggle
- [ ] The empty selection renders the info message, not an exception
- [ ] Numbers go through `formatting.py`; N/A shows as `N/A`
- [ ] The title states a finding, and axis titles name the unit (MAD, %, unités)
- [ ] Status is never conveyed by colour alone
