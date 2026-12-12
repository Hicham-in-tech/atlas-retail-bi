# Atlas Retail BI - architecture and design

**v2: upgraded design.** The archived v1 is in `docs/_archive/v1/`. Exact schemas, IDs, anomalies and thresholds live in [`06-data-contracts-and-quality.md`](06-data-contracts-and-quality.md), and KPIs and pages live in [`07-analytics-and-dashboard-spec.md`](07-analytics-and-dashboard-spec.md). This file explains **how the pieces fit and why**.

## 0. Design principles

1. **Contracts first, code second.** Day 1 freezes schemas, IDs and reason codes in `contracts.py`, so five people can work in parallel against fixtures.
2. **One pure core, thin shells.** Every business rule is a plain, typed, testable function. The CLI, Prefect and Streamlit are thin shells around that core. The pipeline therefore runs identically with `python -m retail_bi run` and through Prefect.
3. **Integers for money.** Centimes in `int64` and discounts in basis points mean all financial math is exact *and* vectorized (see 06 §6).
4. **Nothing is silently dropped.** Every raw line gets exactly one outcome with a reason code, and the reconciliation identity is a hard gate.
5. **Publish = pointer swap.** Each run builds a *new* DuckDB file. Publication is an atomic replace of a tiny JSON manifest. Readers never see a half-built warehouse, and a failed run cannot harm the current one.
6. **Independent oracles.** The generator computes expected outcomes row by row with `Decimal`, and tests compare them with the vectorized pipeline. KPIs in pandas are cross-checked against DuckDB SQL.

## 1. Architecture at a glance

```text
 scripts/generate_data.py (seed 2026)
   ├─► data/source/{clean,dirty,corrupt}/  sales.csv · products.xlsx · customers.sqlite · stores.json
   └─► expected_outcomes.json + anomaly_manifest.json (test oracle)
 scripts/serve_api.py ──► http://127.0.0.1:8000/api/v1/stores

 ┌──────────────── Pipeline (pure Python; wrapped by CLI or Prefect) ─────────────────┐
 │ EXTRACT   4 Extractors (Strategy) ─► data/raw/<run_id>/<source>.parquet (strings)  │
 │ TRANSFORM normalize → dedup → rule masks → classify outcomes → finance (int64)     │
 │ VALIDATE  quality gate: reconciliation, financial identity, FK, thresholds         │
 │           ├─► data/processed/<run_id>/*.parquet                                    │
 │           └─► data/rejected/<run_id>/rejected_sales.parquet + quality_report.json │
 │ LOAD      [writer lock] build warehouse/versions/atlas_<run_id>.duckdb            │
 │           → validate staged DB → os.replace(current.json) → retention cleanup      │
 └────────────────────────────────────────────────────────────────────────────────────┘
 analytics/ (pure pandas KPI + OLAP) ◄── WarehouseReader (read-only, snapshot-pinned)
 dashboard/ (Streamlit + Plotly, 5 pages, cache keyed by snapshot_id)
 orchestration.py (Prefect 3 flow, 4 tasks, daily 06:00 Africa/Casablanca)
```

## 2. Repository layout (final)

```text
.
├── pyproject.toml                 # deps + [project.scripts] retail-bi = retail_bi.cli:main
├── README.md                      # exact fresh-clone commands
├── config/config.example.toml     # copied to config/config.toml (gitignored)
├── scripts/
│   ├── generate_data.py           # thin wrapper over retail_bi.datagen
│   ├── serve_api.py               # stdlib ThreadingHTTPServer
│   ├── benchmark.py               # 50k / 250k baseline vs vectorized vs chunked
│   └── reconcile_export.py        # demo helper: sums an exported CSV
├── src/retail_bi/
│   ├── __init__.py  __main__.py  cli.py
│   ├── config.py                  # frozen dataclasses + tomllib loader + path resolution
│   ├── contracts.py               # schemas, regexes, enums, ReasonCode (StrEnum), precedence
│   ├── errors.py                  # exception hierarchy (below)
│   ├── logging_utils.py           # JSON-lines logger, run_id ContextVar, @timed decorator
│   ├── money.py                   # Decimal parsing → centimes, half-up integer math
│   ├── datagen/                   # scenario.py, sales.py, anomalies.py, writers.py, oracle.py
│   ├── extract/
│   │   ├── base.py                # Extractor ABC (template method) + ExtractResult
│   │   ├── csv_source.py          # chunked generator iter_chunks(chunksize)
│   │   ├── excel_source.py  sqlite_source.py  http_source.py
│   │   └── snapshot.py            # immutable raw Parquet + <source>.meta.json
│   ├── transform/
│   │   ├── normalize.py           # ids, labels, whitespace, case
│   │   ├── rules.py               # @rule registry → boolean masks per ReasonCode
│   │   ├── classify.py            # precedence → outcome + reason_code + all_reasons
│   │   ├── dimensions.py          # dim builders incl. dim_date
│   │   └── finance.py             # vectorized centime math
│   ├── quality/gate.py  quality/report.py
│   ├── warehouse/
│   │   ├── build.py               # DuckDB staging build from processed Parquet
│   │   ├── checks.py              # grain, PK/FK, totals on staged DB
│   │   ├── publish.py             # WriterLock, manifest swap, retention
│   │   └── reader.py              # WarehouseReader context manager
│   ├── analytics/  filters.py kpis.py olap.py timeseries.py formatting.py   # team + shared logic
│   ├── pipeline.py                # Pipeline composes Stage objects; returns RunResult
│   └── orchestration.py           # Prefect flow/tasks + serve()
├── dashboard/
│   ├── app.py                     # st.navigation + global sidebar + freshness banner
│   ├── components/  theme.py ui.py a11y.py datasets.py context.py   # tokens, helpers, accessibility, French tables
│   └── views/  overview.py products.py stores.py customers.py quality.py exports.py
├── tests/  unit/ integration/ reliability/ fixtures/ conftest.py
├── data/ warehouse/ logs/         # all gitignored (except .gitkeep)
├── reports/  benchmark/ screenshots/ report.md slides/ contribution_log.md
└── docs/
```

## 3. Core abstractions (advanced-Python rubric map)

| Rubric item | Where it is demonstrated |
|---|---|
| OOP / ABC | `Extractor(ABC)` with a template-method `extract()` → `_read()` (abstract) → `_check_schema()` → snapshot. Four concrete subclasses. `Stage` protocol for pipeline steps. |
| Composition | `Pipeline(stages=[ExtractStage, TransformStage, ValidateStage, LoadStage])`. Each stage receives a `RunContext` and returns a typed result. |
| Dataclasses / typing | `AppConfig`, `QualityConfig`, `HttpConfig` (frozen). `RunContext`, `ExtractResult`, `StageResult`, `RunResult`, `FilterSpec`, `Metric`. `ReasonCode(StrEnum)`. Full annotations; `mypy --strict` on `src/`. |
| Collections / generators | `CsvExtractor.iter_chunks()` yields DataFrames. Reason-code registry is a `dict[ReasonCode, RuleFn]`. FK checks use `set`s / `isin`. `Counter` for reasons. |
| Decorators | `@timed` (duration + row counts → structured log). `@rule(ReasonCode.X, order=n)` registers validation rules. |
| Context managers | `WriterLock` (exclusive create of a lock file, with stale-PID detection), `WarehouseReader`, `duckdb_connection()`, `sqlite3` via `contextlib.closing`, `atomic_write()` for JSON. |
| Exceptions | `RetailBIError` → `ExtractionError` (`SourceMissingError`, `SourceSchemaError`, `TransientSourceError`), `ValidationError` → `CriticalQualityError`, `PublicationError`, `LockBusyError`. No bare `except`. Only `TransientSourceError` is retried. |
| Logging | JSON lines: `ts, level, run_id, stage, event, duration_ms, rows_in, rows_out, status, error_type`. `run_id` comes from a `ContextVar`. Customer identifiers are never logged. |
| Vectorization | All masks and finance in NumPy/pandas. The benchmark compares against an `iterrows` + `Decimal` baseline. |
| Patterns documented | Strategy (extractors), Template Method (extract), Pipeline/Chain (stages), Registry (rules), Repository-like reader. |

## 4. Run lifecycle

1. `RunContext` is created (run_id, config, start time, logger).
2. **Extract**: each extractor reads strings only and writes `data/raw/<run_id>/<source>.parquet` plus `<source>.meta.json` (run_id, source, location, extracted_at, row_count, columns, sha256). Both files are opened in exclusive-create mode (`"xb"`), so a second write raises `SnapshotExistsError`: the immutability is mechanical, not a convention.
3. **Transform**: normalize, then classify every line by the precedence in 06 §5, then compute finance for accepted rows. Dimensions are built and deduplicated, and `dim_date` is generated from config coverage.
4. **Validate**: the gate evaluates findings. It always writes `quality_report.json`; on CRITICAL it raises `CriticalQualityError` after writing the report.
5. **Load**: acquire the `WriterLock` (fail fast with `LockBusyError` if it is held). Build `atlas_<run_id>.duckdb` from processed Parquet. **Close** the connection, reopen it read-only, and run the staged checks. Atomically replace `current.json`, append to `publications.jsonl`, and release the lock. Retention keeps the last 3 snapshots; deleting a file a reader holds (Windows `PermissionError`) is logged and retried next run.
6. `RunResult` is logged (`logs/runs.jsonl`) and returned. The exit code is non-zero on failure.

## 5. Warehouse model

The star schema is exactly as the brief requires (see `diagrams/03-star-schema.puml`). The **grain** is one accepted completed order line. Additions beyond the brief:
* `dim_date`: `year_month` (`2026-03`), `month_name`, `weekday_name`, `is_weekend` (Sat/Sun).
* `fact_sales`: `net_revenue_cents`, `cost_cents`, `gross_profit_cents`, `unit_price_cents`, `unit_cost_cents` (BIGINT source of truth), plus `run_id`.
* `meta_run` table: run_id, dataset, counts, totals, created_at. The snapshot is therefore self-describing even without the manifest.
* DuckDB `PRIMARY KEY` / `FOREIGN KEY` constraints are declared **as documentation and a second line of defence**. Python checks run first and produce readable errors.

## 6. Concurrency and Windows specifics

* **Single writer**: `WriterLock` on `warehouse/.lock` (`os.open(O_CREAT | O_EXCL)`), holding `{pid, run_id, started_at}`. A lock whose PID is dead, or older than 2 h, is treated as stale and reclaimed with a WARNING. Prefect also gets a `tags=["warehouse-writer"]` concurrency limit of 1.
* **Readers** open `duckdb.connect(path, read_only=True)` on an immutable versioned file. Writers never write to a file a reader holds, which avoids DuckDB's cross-process file-lock conflict.
* **Atomic publish**: write `current.json.tmp`, call `os.replace()` (atomic on NTFS and POSIX), and `fsync` where available.
* **Timezone**: Windows has no IANA tz database, so add the `tzdata` dependency for `Africa/Casablanca`.

## 7. Security and privacy boundary

All data is synthetic, everything runs on localhost, and there are no credentials. The dashboard binds to `localhost` by default. `public_mode` hides customer names and rejected-row identifiers. The design is **not** approved for real customer data or internet exposure (no authN/Z, no backups, no retention policy). The report states this as a limitation.

## 8. Diagrams

PlantUML sources in [`diagrams/`](diagrams/):
1. `01-system-architecture.puml`: containers and data flow
2. `02-etl-sequence.puml`: run lifecycle, quality gate, publication
3. `03-star-schema.puml`: dimensional model with types
4. `04-deployment.puml`: local processes, ports, files, lock/manifest
5. `05-record-lifecycle.puml`: per-line outcome classification (precedence)
6. `06-package-classes.puml`: key classes, protocols and exceptions

Render them with the VS Code "PlantUML" extension (`Alt+D`) or `java -jar plantuml.jar docs/diagrams/*.puml`. The visual project map is in `docs/project-map.html`.
