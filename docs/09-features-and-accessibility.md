# Atlas Retail BI - feature catalogue, exports and accessibility (v3.1)

This document lists every dashboard feature added after the first working version, **why** it exists, **where** it lives, and **how it is tested**. It also defines the accessibility contract. Spec of KPIs and filters: [07](07-analytics-and-dashboard-spec.md). Visual rules: [08](08-design-system.md).

## 1. How the features were chosen

Three questions, asked about every candidate:

1. **Does it answer a question a retail manager actually asks?** (Is this month worse than last? Which numbers can I send to my director?)
2. **Can it be computed from the published warehouse alone**, with no new source and no hidden assumption?
3. **Can it be tested without a browser?** Every feature has a pure function (data in, result out) and a unit test.

## 2. Feature list

| # | Feature | Question it answers | Where | Tests |
|---|---|---|---|---|
| F1 | **Comparison mode** (previous period / same period last year / none) | "Better or worse than before?" | sidebar `Comparer à`; `timeseries.comparison_window`; `PageContext.comparison_frame()` | `test_comparison_windows`, `test_overview_renders_in_every_comparison_mode` |
| F2 | **Signals** (threshold alerts) | "What needs my attention today?" | `analytics/alerts.py`; section « Signaux à surveiller » with adjustable thresholds | `test_revenue_drop_is_a_warning…`, `test_margin_drop_city_concentration…`, `test_alerts_are_sorted…` |
| F3 | **Comparison tab** (cumulative curves, KPI gap table, category bars) | "Where exactly does the gap come from?" | `views/overview.py` tab `Comparaison`; `timeseries.cumulative_by_day` | `test_cumulative_by_day_…` |
| F4 | **3-month projection** with an 80 % band | "Where is revenue heading?" | `analytics/forecast.py`; tab `Projection et objectif` | `test_forecast_*` (3 tests) |
| F5 | **Monthly objective** | "Do we reach our target?" | same tab; number input, months reached, next-month projection vs objective | smoke test |
| F6 | **Export center** page | "Give me the numbers for my report." | `views/exports.py`, `analytics/exports.py`, `components/datasets.py` | `test_exports_page_…`, `test_csv_is_excel_french`, `test_workbook_…`, `test_report_is_accessible_…` |
| F7 | **Rejected lines download** with reasons in French | "Which source lines were refused, and why?" | export page; `warehouse.reader.read_quality_artifacts` | `test_exports_page_lists_history_and_rejected_lines` |
| F8 | **Publication history** | "When did the data change, and was it clean?" | export page; `warehouse.reader.read_publications` | same |
| F9 | **Shareable view** (URL carries the filters) | "Send my colleague exactly this view." | `app.restore_from_url`, `app.share_block`; `filters.spec_to_params/spec_from_params` | `test_filter_params_round_trip`, `test_bad_url_parameters_…`, `test_shared_link_restores_the_filters` |
| F10 | **Chart data tables and text alternatives** | "Show me the numbers behind this chart" / screen readers | `ui.chart(fig, alt=…, data=…)` | smoke tests (every page renders) |
| F11 | **Accessibility panel** | Readability and comfort for every user | `components/a11y.py` | `test_text_size_preference_scales_the_whole_ui` |

Defects fixed along the way: the stylesheet contained stray `` `n `` characters (a shell escaping accident) that silently disabled the larger KPI styles; the stylesheet is now generated in one place (`a11y.css`) and covered by a test.

### Rules of the features (so no number is a surprise)

* **Comparison.** The same filters apply to both windows; only the dates change. "Previous period" is the equally long window ending the day before the selection. "Same period last year" shifts both dates by one year (29 February maps to 28 February). If the comparison window holds no sales, deltas show `N/A` with an explanation, never `0 %`. Ratios (margin %, repeat %) are compared in **points**, never as a percentage of a percentage.
* **Signals.** Defaults: revenue −10 % (warning) and −25 % (critical, derived as 2.5× the chosen threshold), margin −2 points, one city ≥ 40 % of revenue (information), category margin < 20 %, lines sold under cost ≥ 5 % of lines (warning, otherwise information), last month partial (information). A rule that cannot be evaluated stays silent. Each alert shows an icon **and** a word (Critique / Attention / Information).
* **Projection.** Least-squares line over the last 12 complete months (at least 6, otherwise a message explains why nothing is shown), extended by 3 months, with the 80 % prediction interval of that line, floored at 0. No seasonality is invented from under two years of history. The screen always says it is an indication.
* **Exports.** Every file is built from the same tables as the screens (`components/datasets.py`), so a downloaded figure equals the figure seen. CSV: `;` separator, decimal comma, UTF-8 with BOM (opens correctly in French Excel). Excel: one sheet per table plus a « Lisez-moi » sheet with period, filters and snapshot. The report is one self-contained HTML file (print it to PDF from any browser).

## 3. Architecture of the additions

```mermaid
flowchart LR
  U[URL query string] -->|restore_from_url, once per session| S[(session_state)]
  W[Sidebar widgets] --> S
  S --> SPEC[FilterSpec + compare mode]
  SPEC --> CTX[PageContext]
  FULL[(Sales view<br/>cached per snapshot)] --> CTX
  CTX -->|frame| P1[Overview: KPIs, signals, 3 tabs]
  CTX -->|comparison_frame| P1
  CTX --> P6[Exports page]
  P1 --> A[analytics/alerts.py]
  P1 --> F[analytics/forecast.py]
  P1 --> T[analytics/timeseries.py]
  P6 --> D[components/datasets.py]
  D --> X[analytics/exports.py<br/>CSV · XLSX · HTML report]
  WH[(warehouse/<br/>current.json · publications.jsonl · rejected)] --> P6
  SPEC -->|share_block| U
  PREF[Accessibility panel] --> S
  S -->|a11y.current| UI[ui.inject_css + ui.chart]
```

The core package stays free of Streamlit: `alerts`, `forecast`, `exports`, `timeseries` and `filters` are plain functions with unit tests; the dashboard only chooses what to show.

## 4. Export flow

```mermaid
flowchart TD
  A[Selection: period + filters + comparison] --> B[components/datasets.py<br/>8 French-labelled tables in MAD]
  B --> C[On screen: Voir les données]
  B --> D[CSV per table]
  B --> E[Excel workbook<br/>Lisez-moi + one sheet per table]
  B --> F[Printable HTML report<br/>KPIs, signals, takeaways, tables]
  G[(rejected_sales.parquet<br/>quality_report.json)] --> H[Rejected lines CSV<br/>+ reason in French]
  I[(publications.jsonl)] --> J[Publication history table]
```

## 5. Accessibility contract

Target: WCAG 2.2 level AA for text, contrast and keyboard use, within what Streamlit allows.

| Need | What the app does | Where |
|---|---|---|
| Readable text | Base size 16 px; the panel offers 18 px and 21 px. Everything is sized in `rem`, so the whole interface scales, and chart fonts scale with it. | `a11y.css`, `a11y.style_figure` |
| Low vision | « Contraste élevé » : black text, 2 px borders, darker grid and axis lines. | `a11y.css`, `style_figure` |
| Colour blindness | Categories keep fixed colours **and** can get a hatch pattern per category (« Motifs sur les graphiques »). Severity uses an icon plus a word. Up/down uses sign and wording, not only blue/red. | `a11y.PATTERNS`, `ui.alert_box` |
| Screen readers | Every chart has a text description (`alt`) and a table of its data in an expander; page title states the finding; headings keep one hierarchy; the report uses `lang="fr"`, captions and `scope` headers. | `ui.chart`, `exports.build_report_html` |
| Keyboard | Native Streamlit widgets only (tabs, expanders, buttons, selects); a 3 px focus ring is always visible. | `a11y.css` |
| Motion | « Réduire les animations » and the OS setting `prefers-reduced-motion` both remove transitions. | `a11y.css` |
| Numbers | French formats, tabular numerals, `N/A` instead of `0` for undefined values, units in every axis title. | `ui.fr_*` |
| Language | The interface is French; month and category names are translated in charts, tables and exports. | `ui.fr_month`, `ui.fr_category` |

Known limits (stated honestly): Plotly charts themselves are not navigable by keyboard (the data table next to each chart is the accessible equivalent); Streamlit sets the page language to English and the app cannot change the `<html lang>` attribute; the exported HTML report does set `lang="fr"`.

## 6. Manual accessibility check (2 minutes, before a demo)

1. Zoom the browser to 200 %: nothing is cut off and no horizontal scrolling is needed.
2. Press Tab through the sidebar and a page: the focus ring is visible on every control.
3. Select « Très grand », « Contraste élevé », « Motifs » : all text stays readable and the four categories remain distinguishable in a greyscale screenshot.
4. Open « Voir les données » under a chart: the table matches what the chart shows.

## 7. Backlog (ideas not built, with the reason)

| Idea | Why not yet |
|---|---|
| Per-store objectives saved between sessions | Needs persistence (a small config file) and an owner decision on who edits targets |
| Native PDF report | The HTML report prints to PDF; a native renderer adds a heavy dependency |
| E-mail or chat notification on alert | Needs credentials; out of scope for a local, credential-free project |
| ABC product analysis, RFM customer segments, cohort retention | Belong on the Products and Customers pages (Fatim-Ezzehra, Aicha) once their pages land |
| Seasonality-aware forecast | Needs more than two years of history |
