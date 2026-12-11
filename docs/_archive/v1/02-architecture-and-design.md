# Atlas Retail BI - architecture and design

## Scope

This design implements the assignment as a local-first, reproducible academic BI product. It uses synthetic, non-personal records and no paid services. Python owns application, extraction, transformation, orchestration and database access. The design is production-minded about validation, immutable inputs, logs and safe publication, but it is not approved for real customer data or an internet-facing deployment without the open decisions in `04-delivery-operations-and-open-decisions.md`.

## Architecture at a glance

1. **Synthetic source generation:** fixed seed creates clean reference records and separate dirty variants for sales, products, customers and stores.
2. **Local source services/files:** CSV, Excel, SQLite and a local Python HTTP endpoint serving stores JSON.
3. **Extract:** explicit extractor interface; read files and GET stores with timeout and bounded retry; record run ID, source, timestamp, row count and schema.
4. **Raw zone:** write immutable timestamped Parquet snapshots. Retain original source inputs; never mutate or overwrite them.
5. **Transform and validate:** normalize, type-check, deduplicate exact records, quarantine conflicting keys and invalid rows with reason codes, validate many-to-one joins and foreign keys, isolate cancelled orders, and calculate line-level financial values.
6. **Processed zone and quality gate:** persist clean dimensions/facts as Parquet plus machine-readable quality/reconciliation report. Critical validation failure stops the run.
7. **Warehouse staging:** create a complete DuckDB star schema from processed Parquet in a new versioned staging database; validate keys, grain, reconciliation and financial totals.
8. **Publish:** make the validated snapshot current via a manifest/pointer update. Retain prior snapshot for rollback; do not expose an incomplete stage.
9. **Analytics:** pure Python KPI/OLAP package reads the published snapshot and applies consistent filter semantics.
10. **Presentation and orchestration:** Streamlit provides five pages; Prefect runs ordered extract/transform/validate/load tasks and schedules refresh. A single-writer lock prevents overlapping publication.

## Recommended repository layout

```text
.
├── config/
│   ├── config.example.toml
│   └── logging.yaml
├── data/
│   ├── source/             # generated inputs; normally gitignored
│   ├── raw/<run_id>/        # immutable extracted Parquet snapshots
│   ├── processed/<run_id>/ # cleaned, typed Parquet tables
│   └── rejected/<run_id>/  # quarantined records and quality report
├── docs/
│   ├── 01-implementation-roadmap.md
│   ├── 02-architecture-and-design.md
│   ├── 03-technology-and-setup.md
│   ├── 04-delivery-operations-and-open-decisions.md
│   ├── 05-local-codex-build-prompt.md
│   └── diagrams/*.puml
├── reports/                # report source, screenshots, benchmark output
├── scripts/
│   ├── generate_data.py
│   └── serve_api.py
├── src/retail_bi/
│   ├── config.py
│   ├── logging_config.py
│   ├── models.py            # typed config/run result dataclasses
│   ├── extract/             # protocol + CSV/XLSX/SQLite/HTTP adapters
│   ├── transform.py
│   ├── validate.py
│   ├── load.py
│   ├── warehouse.py
│   ├── kpis.py
│   ├── filters.py
│   ├── pipeline.py
│   └── orchestration.py
├── dashboard/
│   ├── app.py
│   └── pages/               # five required views
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── warehouse/               # versioned DBs/manifests; gitignored
├── logs/                     # run logs; gitignored
├── pyproject.toml
├── README.md
└── .gitignore
```

Keep generated large inputs, snapshots, warehouse files, secrets and local logs out of Git. Commit the generator, small deterministic fixtures, manifests, schema docs and config example.

## Interfaces and responsibility boundaries

- `Extractor` protocol exposes a stable `extract(config, run_context) -> ExtractResult` contract; concrete file/API adapters implement it.
- `Pipeline` composes extraction, transformation, validation and loading. It receives typed config rather than reading arbitrary globals.
- `RunContext` carries run ID, start time, source metadata and structured logger; `RunResult` records end status and counts.
- Transformation functions are deterministic and testable; vectorized Pandas/NumPy arithmetic handles financial columns.
- Validation functions return typed findings or raise a domain-specific critical validation exception. No broad exception suppression.
- KPI functions accept a filtered fact/dimension population or filter object and return typed metric results with numerator/denominator context where useful. Streamlit only renders those results.
- Use context managers for SQLite/DuckDB/files and a decorator or task wrapper to measure durations.

## Data contracts

### Source requirements

| Source | Required fields | Important rules |
|---|---|---|
| `sales.csv` | `line_id`, `order_id`, `order_date`, `product_id`, `customer_id`, `store_id`, `quantity`, `unit_price_mad`, `discount_rate`, `status` | Unique line ID in clean set; ISO dates; positive integer quantity; price >= 0; discount 0..1; status completed/cancelled. One order shares customer/date/store/status. |
| `products.xlsx` | `product_id`, `product_name`, `category`, `unit_cost_mad` | Unique product ID; nonnegative cost; stable cost assumption for this assignment. |
| `customers.sqlite` | `customer_id`, `customer_name`, `segment`, `city` | Unique synthetic customer ID; city describes residence, not store location. |
| Stores endpoint | `store_id`, `store_name`, `city`, `region` | Unique store ID. Serve from local Python HTTP server and retrieve with Requests. |

Dirty cases live in separate data and are repeatable from a seed. Keep the clean reference independent, and store a manifest containing anomaly type, target count, actual count, seed and rationale.

### Quality outcomes and reconciliation

Define mutually exclusive record outcomes in a fixed precedence: exact duplicate removal; conflicting primary-key quarantine; invalid/schema/business rejection; valid cancelled record; accepted completed fact. Reconciliation must count original raw sales lines exactly once across those outcomes. Dimension rejects and orphan foreign keys are separately reported and must not leak into facts. Expose rejection reason codes, not just a free-text message.

Quality policy must distinguish critical failures (schema/key corruption, invalid staged schema, unreconciled financial totals) from configurable thresholds (for example, rejected-row proportion). On critical failure, preserve the previous published warehouse.

## Financial model and rounding

Store money in MAD and use integer centimes internally (or `Decimal` consistently). Do not use binary floating point for persisted totals. Recommended per-line formula:

```text
gross_amount_centimes = quantity * unit_price_centimes
net_revenue_centimes = round_half_up(gross_amount_centimes * (1 - discount_rate))
cost_centimes = quantity * unit_cost_centimes
gross_profit_centimes = net_revenue_centimes - cost_centimes
```

The assignment says “round at line level” but does not specify half-up vs banker's rounding. Adopt and document one policy (half-up recommended), and ensure test fixtures assert it. Preserve the unit cost applied on the transaction in `fact_sales`, even though source cost is constant for this project.

## Star schema

**Fact grain:** one valid, completed order line. Cancelled/rejected records do not enter the fact. Retain cancelled counts in quality/operations reporting.

| Table | Logical key | Required columns |
|---|---|---|
| `dim_date` | `date_id = YYYYMMDD` | date, year, quarter, month, day, weekday; one row per day 2025-01-01 to 2026-11-30 |
| `dim_product` | `product_id` | product_name, category, unit_cost_mad |
| `dim_customer` | `customer_id` | customer_name, segment, city (residence) |
| `dim_store` | `store_id` | store_name, city, region |
| `fact_sales` | `line_id` | order_id; date/product/customer/store FKs; quantity; unit price; discount; transaction unit cost; net revenue; cost; gross profit |

Use stable business keys as specified; validate uniqueness and FK integrity in Python before publish. DuckDB logical constraints may supplement but do not replace validation. Keep a run/snapshot manifest outside the dimensional grain.

## KPI and filter contract

All metrics use the same completed fact population under the active filter context (date, store city, category, customer segment). Make explicit that store city means branch location while customer city means residence. Global filter changes must affect all relevant charts, tables and cards.

| KPI | Formula / behavior |
|---|---|
| Net revenue | Sum line-level net revenue |
| Cost of goods sold | Sum quantity x transaction unit cost |
| Gross profit | Revenue - cost |
| Gross margin | 100 x gross profit / revenue; N/A when revenue is zero |
| Orders | Distinct `order_id` in filtered records |
| Average order value | Filtered revenue / distinct orders; N/A with zero orders. It can change when only some lines of an order remain after filters; label as filtered AOV. |
| Units sold | Sum quantity |
| Active customers | Distinct `customer_id` |
| Repeat purchase rate | Customers with >=2 distinct orders / active customers; N/A when none |
| Monthly revenue growth | 100 x (current month - previous calendar month) / previous month; N/A if prior month is missing/unverified or zero |

Show continuous calendar months, including partial first/last months and selected-period labels. Distinguish a verified zero-sales month (source coverage confirmed) from a month with absent/incomplete data; do not turn missing source coverage into zero. KPI results must reconcile to filtered exported transactions.

## Dashboard requirements

1. **Executive overview:** at least six KPI cards; monthly revenue/profit trends; year/month selection; prior-period comparison.
2. **Product performance:** category revenue/profit; top ten products; quantity versus margin; category-to-product drill-down and low-margin/loss analysis.
3. **Store performance:** revenue and margin by store city; region/store comparison; city-category pivot heatmap with totals.
4. **Customer analytics:** active customers, repeat rate, segment breakdown and top customers by revenue.
5. **Data quality and detail:** last successful ETL timestamp, accepted/rejected counts, searchable transaction detail and filtered CSV export. Protect rejected identifiers from any public deployment.

Use Plotly, readable labels, MAD formatting, consistent palette, metric definitions, freshness, reset filters, actionable empty states and safe cache invalidation when snapshot ID changes.

## Safe refresh and reader coordination

Build a new, versioned database in staging; validate it while the current published file remains available. Serialize writers with a process lock/Prefect concurrency policy. Publish only after validation by atomically updating a small current-snapshot manifest/pointer. Keep at least one prior successful snapshot for rollback. Dashboard reads a stable snapshot ID and opens read-only connections; do not overwrite a DuckDB file that active readers may hold. Invalidate Streamlit cache by snapshot ID. Document cleanup/retention so disk use stays bounded.

## Diagram sources

PlantUML sources are under [`diagrams/`](diagrams/):

- [System context and containers](diagrams/01-system-architecture.puml)
- [ETL sequence and quality-gated publication](diagrams/02-etl-sequence.puml)
- [Dimensional model](diagrams/03-star-schema.puml)
- [Local deployment and refresh/read coordination](diagrams/04-deployment.puml)

Render them with PlantUML or a compatible PlantUML extension. The `.puml` files are the editable diagram source; no diagram image is required for implementation to start.

