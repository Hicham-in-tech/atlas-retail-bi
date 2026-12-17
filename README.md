<p align="center"><img src="assets/brand/logo.png" alt="Atlas Retail BI" width="220"></p>

# Atlas Retail BI

**End-to-end business intelligence in pure Python** for *Atlas Retail*, a fictional Moroccan retailer
(electronics, furniture, clothing and accessories; stores in Agadir, Casablanca, Marrakech and Rabat).

Four heterogeneous synthetic sources go through a **quality-gated ETL** into a **DuckDB star schema**,
and on to a **five-page Streamlit + Plotly executive dashboard**. The pipeline is orchestrated with **Prefect**
and verified by **pytest**.

> Capstone project: Master Big Data & Artificial Intelligence, *Advanced Python Programming*, 2026–2027.
> Team of 5 · 15 days · assessed on code, report and live demo.

![python](https://img.shields.io/badge/python-3.12-3776ab)
![tests](https://img.shields.io/badge/tests-180%20passing-0aac23)
![typing](https://img.shields.io/badge/mypy-strict-257de0)
![lint](https://img.shields.io/badge/ruff-clean-f47230)
![status](https://img.shields.io/badge/progress-code%20complete-0aac23)

---

## Contents
[Why this design](#why-this-design) · [Architecture](#architecture) · [Status](#project-status) ·
[Quick start](#quick-start) · [Commands](#commands) · [Data & quality](#data-and-quality-rules) ·
[Warehouse](#warehouse-model) · [Dashboard](#dashboard) · [Repository layout](#repository-layout) ·
[Team & workflow](#team-and-git-workflow) · [Documentation](#documentation)

---

## Why this design

| Principle | How it shows up |
|---|---|
| **Exact money** | Integer centimes, discounts in basis points, half-up rounding per line. Exact *and* vectorized (NumPy int64); no `float` in persisted totals. |
| **Nothing silently dropped** | Every raw sales line gets exactly one outcome: `accepted`, `cancelled`, `duplicate_removed` or `rejected` + reason code. `raw = accepted + cancelled + duplicates + rejected` is a hard gate. |
| **Independent oracle** | The generator computes expected results row by row with `Decimal`; the vectorized pipeline must match to the centime. |
| **Safe publication** | Each run builds a *new* DuckDB file; publishing is an atomic swap of `current.json` under a single-writer lock. A failed run never touches the live warehouse. |
| **One pure core, thin shells** | Business rules are typed, tested functions. The CLI, Prefect and Streamlit only call them, so every number on screen is reproducible in a test. |

## Architecture

```mermaid
flowchart LR
    subgraph SRC["Sources (generated, seed 2026)"]
        CSV["sales.csv"]
        XLSX["products.xlsx"]
        SQL["customers.sqlite"]
        API["stores API<br/>GET /api/v1/stores"]
    end
    subgraph CORE["Pipeline core · retail_bi"]
        EX["Extract<br/>4 adapters · strings only"]
        RAW[("raw Parquet<br/>immutable per run")]
        TR["Transform<br/>normalize · rules · classify<br/>int64 centime finance"]
        QG{"Quality gate<br/>reconciliation · finance · FK"}
        REJ[("rejected rows<br/>+ quality_report.json")]
        WH[("DuckDB star schema<br/>versioned file")]
        PTR["current.json<br/>atomic pointer"]
    end
    AN["Analytics<br/>FilterSpec · KPIs · OLAP"]
    UI["Streamlit + Plotly<br/>5 pages"]
    PF["Prefect flow<br/>daily 06:00 Africa/Casablanca"]

    CSV & XLSX & SQL & API --> EX --> RAW --> TR --> QG
    QG -- "fail: stop, keep last snapshot" --> REJ
    QG -- pass --> WH --> PTR --> AN --> UI
    PF -. orchestrates .-> EX
```

Detailed PlantUML diagrams (system, ETL sequence, star schema, deployment, record lifecycle, classes) are in
[`docs/diagrams/`](docs/diagrams/). A one-page visual map is in [`docs/project-map.html`](docs/project-map.html).

## Project status

| Area | State |
|---|---|
| Generator, four extractors, stores API, classification, quality gate | ✅ |
| DuckDB warehouse, atomic publication, CLI, Prefect flow | ✅ |
| Six dashboard pages, exports, accessibility panel | ✅ |
| Export reconciliation, benchmark, data dictionary | ✅ |
| Deployment files (`Dockerfile`, `scripts/bootstrap.py`) | ✅ bootstrap tested; Docker image not built yet |
| Technical report, slides, rehearsal | ⏳ team |

Who produced what is recorded in [`reports/contribution_log.md`](reports/contribution_log.md).

## Quick start

Requires **Python 3.11 or 3.12** and Git. Windows PowerShell shown; on macOS/Linux use `python3 -m venv .venv`
and `source .venv/bin/activate`.

```powershell
git clone https://github.com/Hicham-in-tech/atlas-retail-bi.git
cd atlas-retail-bi
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item config\config.example.toml config\config.toml   # optional local overrides
pytest                                                      # 180 tests
python scripts/bootstrap.py                                 # generate data and publish the warehouse
streamlit run dashboard/app.py
```

## Commands

| Purpose | Command |
|---|---|
| Everything on a fresh clone (data, stores API, ETL) | `python scripts/bootstrap.py` (`--force` to reload) |
| Run the tests / lint / types | `pytest` · `ruff check .` · `mypy` |
| Generate source data | `python scripts/generate_data.py --seed 2026 --output data/source` |
| Stores API (needed by the two commands below, in another terminal) | `python scripts/serve_api.py --dataset dirty --port 8000` |
| ETL once | `python -m retail_bi run --dataset dirty` |
| Controlled failure (gate stops, old snapshot kept) | `python -m retail_bi run --dataset corrupt` |
| Published snapshot | `python -m retail_bi status` |
| Orchestrated run / daily schedule | `python -m retail_bi.orchestration run` · `python -m retail_bi.orchestration serve` |
| Dashboard | `streamlit run dashboard/app.py` |
| Check an exported CSV against the KPI cards | `python scripts/reconcile_export.py export.csv` |
| Benchmark / data dictionary | `python scripts/benchmark.py` · `python scripts/make_data_dictionary.py` |

## Deployment

```bash
docker build -t atlas-retail-bi .
docker run -p 8501:8501 atlas-retail-bi
```

The container generates the synthetic data, loads the warehouse, then serves the dashboard on port 8501
(`PORT` overrides it). It runs with `public_mode` on, which hides customer names and row identifiers.
The dashboard has a login with three roles. Set the first account and keep the data across restarts:

```bash
docker run -p 8501:8501 -e ATLAS_ADMIN_USER=admin -e ATLAS_ADMIN_PASSWORD='<10+ characters>' \
  -v atlas-data:/app/data -v atlas-warehouse:/app/warehouse atlas-retail-bi
```

There is no built-in HTTPS: put it behind an HTTPS reverse proxy before exposing it on the internet.

Configuration lives in [`config/config.example.toml`](config/config.example.toml). Values can be overridden with
`RETAIL_BI__SECTION__KEY` environment variables or CLI flags, and no path in the code is absolute.

## Accounts and data import

Three roles (super administrator, data manager, viewer). Data managers add data from CSV, Excel, SQLite,
JSON, an API or manual forms; every batch passes the quality gate before it is published, and the last
import can be undone. Details: [docs/10-accounts-and-import.md](docs/10-accounts-and-import.md).

## Data and quality rules

| Source | Format | Rows |
|---|---|---|
| Sales lines | CSV (chunked reader) | ≈ 60,000 lines, ≈ 24,000 orders, 2025-01-01 → 2026-11-30 |
| Products | Excel | 100 (4 categories, incl. low-margin and loss-making items) |
| Customers | SQLite | 1,000 synthetic (segment, residence city) |
| Stores | local REST API (Requests + timeout + retry) | 8 |

Three datasets come from one seed: **clean** (reference), **dirty** (13 documented anomaly types with exact
counts) and **corrupt** (used to demonstrate a controlled failure). Lines are classified by a fixed 12-step
precedence:

`EXACT_DUPLICATE → KEY_CONFLICT → MISSING_REQUIRED / INVALID_ID_FORMAT → *_DATE → INVALID_QUANTITY →
INVALID_PRICE → INVALID_DISCOUNT → INVALID_STATUS → UNKNOWN_PRODUCT/CUSTOMER/STORE → ORDER_INCOHERENT →
cancelled → accepted`

The quality gate **stops publication** when reconciliation or the financial identity fails, a foreign key
is unresolved, or rejects exceed 10 %. Above 2 % it publishes with a warning. Full contract:
[`docs/06`](docs/06-data-contracts-and-quality.md).

## Warehouse model

The grain of `fact_sales` is **one accepted, completed order line**.

```mermaid
erDiagram
    dim_date ||--o{ fact_sales : date_id
    dim_product ||--o{ fact_sales : product_id
    dim_customer ||--o{ fact_sales : customer_id
    dim_store ||--o{ fact_sales : store_id
    fact_sales {
        string line_id PK
        string order_id
        int quantity
        decimal net_revenue
        decimal cost
        decimal gross_profit
        bigint net_revenue_cents
    }
    dim_store {
        string store_id PK
        string city
        string region
    }
    dim_product {
        string product_id PK
        string category
        decimal unit_cost_mad
    }
    dim_customer {
        string customer_id PK
        string segment
        string city
    }
    dim_date {
        int date_id PK
        date date
        int year
        int month
    }
```

## Dashboard

Six pages share **one set of global filters** (date range, store city, category, customer segment, reset) and
**one KPI package**, so the cards, charts and CSV export always agree:

1. **Executive overview**: 8 KPI cards with change vs the prior period, monthly trend, roll-up, MoM / YoY
2. **Product performance**: category revenue and profit, top 10, quantity-vs-margin scatter, drill-down
3. **Store performance**: city revenue and margin, Region → City → Store drill-down, City × Category heatmap
4. **Customer analytics**: active customers, repeat rate, segments, top customers, residence vs store city
5. **Data quality & detail**: reconciliation waterfall, rejects by reason, searchable rows, CSV export

Visual rules (colour-blind-safe Okabe-Ito categories, French number formats, layout) are in
[`docs/08-design-system.md`](docs/08-design-system.md).

## Repository layout

```text
src/retail_bi/        core package (no Streamlit import)
  config.py contracts.py errors.py logging_utils.py money.py models.py
  datagen/            deterministic generator
  extract/            Extractor ABC + csv / excel / sqlite / http + raw snapshots
  transform/          normalization, rules, classification, finance
  analytics/          filters, KPIs, OLAP, formatting, alerts, forecast, exports
  warehouse/          DuckDB build, checks, lock + atomic publish, reader
dashboard/            app.py (filters, routing) · views/ (one file per page) · components/ · static/ (Manrope font)
scripts/              bootstrap · generate_data · serve_api · benchmark · reconcile_export · make_data_dictionary
tests/                unit · integration · reliability · fixtures/mini (hand-checked expectations)
docs/                 design docs 01–09, diagrams, project map, Nano Banana mock-up prompts
notion/               task board import (FR) + team Git guide
```

## Team and Git workflow

| Member | Branch | Owns |
|---|---|---|
| **Hicham** (lead) | `hicham` → `main` | Contracts, generator, ETL core, quality gate, warehouse, orchestration, executive page, integration |
| Noura | `noura` | Stores API, HTTP extractor, Stores page, sources section of the report |
| Aicha | `aicha` | Excel + SQLite extractors, data dictionary, Customers page |
| Fatim-Ezzehra | `fatim-ezzehra` | Formatting, OLAP operations, Products page |
| Sara | `sara` | Export reconciliation, benchmark, Data-quality page, contribution log |

- **One owner per file.** Each task has its own files, so branches do not conflict.
- Shared files (`pyproject.toml`, `contracts.py`, `config.py`, `dashboard/app.py`) are changed only by Hicham.
- Work on your branch → `pytest`, `ruff check .`, `mypy` → push → open a pull request to `main`, which Hicham reviews and merges.
- Daily commands (in French): [`notion/GUIDE-NOTION-ET-GIT.md`](notion/GUIDE-NOTION-ET-GIT.md).

## Documentation

| Doc | Topic |
|---|---|
| [01 Roadmap](docs/01-implementation-roadmap.md) | 15-day plan, parallel tracks, checkpoints, risks |
| [02 Architecture](docs/02-architecture-and-design.md) | Components, run lifecycle, concurrency |
| [03 Technology & setup](docs/03-technology-and-setup.md) | Stack, config, commands, benchmark method |
| [04 Decisions & tests](docs/04-delivery-operations-and-open-decisions.md) | 18 ADRs, test matrix, rubric evidence |
| [06 Data contracts](docs/06-data-contracts-and-quality.md) | IDs, schemas, anomalies, reason codes, money |
| [07 Analytics & dashboard](docs/07-analytics-and-dashboard-spec.md) | KPI formulas, filters, pages, acceptance demo |
| [08 Design system](docs/08-design-system.md) | Colours, formats, layout, components |

## Scope and limits

All data is **synthetic**. Business patterns (e.g. a November peak, low-margin accessories) are planted by the
generator, and the report says so. Everything runs locally with no paid service. Accounts are local; there is no
two-factor authentication, and the project has had no security review for real customer data.

## AI assistance

Parts of the design and code were produced with AI assistance (Claude) and reviewed by the team. This is
disclosed in the technical report, as the assignment requires.
