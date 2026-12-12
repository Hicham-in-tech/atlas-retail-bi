# Atlas Retail BI - analytics package and dashboard specification

The analytics layer (`src/retail_bi/analytics/`) is **pure Python + pandas**. It never imports Streamlit. The dashboard only calls it and renders the results, so every number on screen can be reproduced in a test or a notebook with the same function call.

---

## 1. Data access model

* `WarehouseReader` (a context manager) resolves `warehouse/current.json`, opens the snapshot **read-only**, and loads one denormalized frame:
  `sales_view = fact_sales ⋈ dim_date ⋈ dim_product ⋈ dim_customer ⋈ dim_store`
  (about 57k rows, a few MB). Columns are prefixed where cities collide: `store_city`, `store_region`, `customer_city`.
* The dashboard caches that frame with `st.cache_data`, keyed by **`snapshot_id`**. Each rerun reads only the small manifest. When a new snapshot is published, the key changes and the cache refreshes automatically, with no TTL guessing.
* All KPIs are computed on the **filtered row population** of this frame. There are no pre-aggregated tables, so filters can never disagree with cards.
* Cross-check oracle: `tests/integration/test_kpi_vs_duckdb.py` recomputes the main KPIs with DuckDB SQL directly on the snapshot and compares them to the pandas results.

## 2. Filter contract

```python
@dataclass(frozen=True)
class FilterSpec:
    date_from: date
    date_to: date                      # inclusive
    store_cities: frozenset[str] = frozenset()      # empty = all
    categories: frozenset[str] = frozenset()
    segments: frozenset[str] = frozenset()
```

* `apply_filters(df, spec) -> DataFrame` is the **only** place filtering happens.
* "City" in the global filter always means **store city** (branch location). Customer residence (`customer_city`) appears only on the Customer page, labelled "Customer residence".
* Filters combine with AND across dimensions and OR within a multiselect.
* A valid empty result is allowed: every KPI returns N/A or 0 as defined below, and every chart shows an empty-state message.

## 3. KPI definitions (implemented in `kpis.py`)

Each function returns `Metric(value: Decimal | int | None, unit: Literal["MAD","%","count"], numerator, denominator)`. `None` is displayed as **N/A**.

| KPI | Formula on filtered rows | Empty / zero rule |
|---|---|---|
| Net revenue | `Σ net_revenue_cents / 100` | 0 MAD |
| COGS | `Σ cost_cents / 100` | 0 MAD |
| Gross profit | revenue − COGS | 0 MAD |
| Gross margin % | `100 × profit / revenue` | N/A if revenue = 0 |
| Orders | `nunique(order_id)` | 0 |
| AOV (filtered) | revenue / orders | N/A if orders = 0 |
| Units sold | `Σ quantity` | 0 |
| Active customers | `nunique(customer_id)` | 0 |
| Repeat purchase rate % | customers with ≥ 2 distinct orders / active customers × 100 | N/A if 0 customers |
| Monthly revenue growth % | `100 × (m − m₋₁) / m₋₁`, previous **calendar** month | N/A if m₋₁ is outside coverage or = 0 |

**AOV caveat (shown in the UI tooltip):** with a category filter, an order keeps only its matching lines, so the value is "revenue of matching lines per order that contains at least one". The label reads **"Avg order value (filtered lines)"**.

### Prior-period comparison
The previous window has the **same length** and ends the day before `date_from`. If any part of it falls before coverage start (2025-01-01), the delta is N/A ("no comparable prior period"). The Executive page also has a **year/month selector** that shows that month vs the previous month and vs the same month last year (when it exists).

### Continuous months, partial periods, missing vs verified zero
* `monthly_series(df, spec, coverage)` reindexes onto **every month from the filter start to the filter end**, using `dim_date`, not the facts.
* A month inside source coverage with no matching rows is a **verified zero**. Plot it as 0 with a hollow marker. Example: S06 in Aug 2026.
* A month outside coverage (e.g. a filter extending to Dec 2026) is **missing**. It is NaN, the line has a gap, and it is labelled "no data".
* A month only partly covered by the date filter is flagged `is_partial=True` and labelled `Mar 2026 (partial)`.

## 4. OLAP operations (`olap.py`)

| Operation | Function | Used on page |
|---|---|---|
| Roll-up month → quarter → year | `rollup(df, level)` | Executive |
| Drill-down Category → Product | `drill(df, ["category","product_name"], path)` | Products |
| Drill-down Region → City → Store | `drill(df, ["store_region","store_city","store_name"], path)` | Stores |
| Pivot City × Category with totals | `pivot(df, "store_city", "category", "net_revenue", margins=True)` | Stores (heatmap + table) |
| Rank by revenue / profit | `rank(df, by, n)` | Products, Stores, Customers |
| Low-margin analysis | `low_margin_products(df, margin_threshold=5, min_units=q75)` | Products |

## 5. Pages (Streamlit `st.navigation`, one entry script)

`dashboard/app.py` owns the **sidebar global filters**, the reset button, and the freshness banner. It then runs the selected page, so every page reads the same `FilterSpec` from `st.session_state`.

| Page | Content | Charts (Plotly) |
|---|---|---|
| **1. Executive overview** | 8 KPI cards with Δ vs prior period: Revenue, Gross profit, Margin %, Orders, AOV, Units, Active customers, Repeat rate. Year/month selector with MoM and YoY. | Monthly revenue + gross profit line (continuous, partial and zero markers); month/quarter/year roll-up toggle; MoM growth bars (green/red) |
| **2. Product performance** | Category revenue and profit; top 10 products; drill Category → Product | Grouped bars; horizontal top-10 bars; **quantity vs margin scatter** (size = revenue, low-margin quadrant shaded); low-margin table |
| **3. Store performance** | Revenue and margin by store city; Region → City → Store drill | Bars + margin line; store comparison table; **City × Category heatmap** with totals row and column |
| **4. Customer analytics** | Active customers, repeat rate, segment breakdown, top 20 customers, residence vs store-city | Segment donut / bars; repeat rate by month; residence × store-city matrix |
| **5. Data quality & detail** | Last successful ETL, snapshot ID, reconciliation, rejects by reason, searchable transactions, **CSV export of the filtered rows** | Reconciliation waterfall (raw → −duplicates → −rejected → −cancelled → accepted); reasons bar |
| **6. Export center** (Hicham) | Printable report, Excel workbook, one CSV per table, rejected lines with the reason in French, publication history | Tables only |

**UX rules.** MAD shown as `1 234 567,89 MAD` (compact `1,23 M MAD` on cards), percentages to 1 decimal, dates as `DD/MM/YYYY`. One fixed category palette and one fixed city palette are shared by all pages. A "Metric definitions" expander sits on each page. The selected period and data freshness appear in the header. No chart renders on an empty frame: show `st.info("No sales match these filters - widen the date range or clear a filter.")` instead.

**Executive page additions (v3.1).** A `Comparer à` select (previous period / same period last year / none) drives every delta, the alerts and the `Comparaison` tab. A « Signaux à surveiller » block lists threshold alerts (revenue drop, margin drop, city concentration, low category margin, loss-making lines, partial month) with adjustable thresholds. A third tab projects revenue three months ahead (linear trend, 80 % band) and tracks an optional monthly objective. The sidebar carries an accessibility panel and a « Partager cette vue » block (the URL holds the filters). Rules and tests: [09](09-features-and-accessibility.md). `dashboard.public_mode = true` in config hides customer names, and hides rejected-row identifiers on page 5 (only counts are shown).

## 6. Acceptance demo script (rehearse it; it is graded)

1. Start the API, run the pipeline on the **dirty** dataset, and launch the dashboard.
2. Set store city = **Agadir** and category = **Furniture**. Note the Revenue, Orders and Units cards.
3. Page 5: export the CSV. In a terminal, run `python scripts/reconcile_export.py export.csv`, which prints sums that equal the cards.
4. Change the date range to Q3 2026. The charts update, and the drill Furniture → product works.
5. Choose segment = Corporate, city = Agadir, and a range with no sales → empty-state messages appear, there is no exception, and the KPIs show N/A.
6. Controlled failure: run `python -m retail_bi run --dataset corrupt`. The quality gate fails, the dashboard still shows the previous snapshot ID, and the run log shows `CriticalQualityError`.

## 7. Optional ML extension (only after all gates pass)

`analytics/forecast.py` produces monthly revenue for the next 3 months.
* Baselines: naive (last month) and seasonal-naive (same month last year, when available).
* Model: linear regression on trend + month dummies (NumPy `lstsq`, so no extra dependency), or `statsmodels` ETS if the team agrees.
* Chronological backtest: train ≤ 2026-08, test Sep–Nov 2026, report **MAE** against both baselines. No shuffling and no future leakage.
* The chart draws the forecast as a dashed line in a separate colour with the label "Forecast", never merged with actuals.
* Alternative extension: RFM customer segmentation (quantile scores; KMeans only if scikit-learn is accepted as a dependency).
