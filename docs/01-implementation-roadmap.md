# Atlas Retail BI - 15-day implementation roadmap (v2)

## Goal

A fresh clone must, with documented commands only, **generate** the four sources, **serve** the stores API, **run** the quality-gated full-refresh ETL, **publish** a validated DuckDB star schema, **launch** the 5-page dashboard, **pass** the test suite, **reproduce** the benchmark, and **demonstrate** one controlled failure that preserves the previous warehouse. Submission = repo + 8–12 page report + 8–10 slides + contribution log.

The brief says "15 days" but its milestone table says "weeks 1–4". We treat the 15 days as the hard constraint and the four "weeks" as **checkpoints** (end of days 4, 8, 12, 15).

## What changed from v1, and why

| v1 | v2 | Why |
|---|---|---|
| Sequential days (generator → ETL → warehouse → dashboard) | **5 parallel tracks from day 2**, unblocked by frozen contracts and tiny hand-made fixtures | In the sequential plan the dashboard team waits ~9 days; in v2 everyone codes from day 2 |
| Rounding "to be decided" | Decided: integer centimes + basis points + half-up (06 §6) | Exact *and* vectorized; no debate on day 7 |
| Anomaly counts "documented later" | Exact counts and precedence fixed (06 §4–5) | Reconciliation tests can be written on day 2 |
| Tests derived from code | **Generator oracle** (`expected_outcomes.json`) + hand-computed mini fixture | Catches bugs a test written from the same code would share |
| Failure demo improvised | `corrupt` dataset + `--fail-first` API flag | Repeatable demo of gate failure and retries |
| Insights written at the end | Planted patterns P1–P7 known up front; `reports/insights.py` computes numbers from the warehouse | No invented numbers; the report is honest about synthetic data |

## Critical path

```text
contracts.py (D1) ─► generator + oracle (D2-4) ─► classify/finance on real data (D5-6) ─► warehouse publish (D7) ─► dashboard on real snapshot (D9-11) ─► freeze (D12)
```
Off the critical path (in parallel, against fixtures): extractors, KPI/OLAP, dashboard skeleton, Prefect, lock/manifest, test harness.

## Day-by-day plan

| Day | All-team / checkpoint | A: Data & API | B: Extract & Transform | C: Quality & Warehouse | D: Analytics & Dashboard | E: Platform, Orchestration & Delivery |
|---|---|---|---|---|---|---|
| **1** | Kick-off. `git init`, repo skeleton, `pyproject.toml`, venv. **Freeze `contracts.py`, `config.py`, `errors.py`.** Hand-build `tests/fixtures/mini/` (≈ 25 lines covering every reason code, with hand-computed expected money). | Scenario parameters | Extractor ABC signature | ReasonCode enum + precedence | `FilterSpec`, `Metric` dataclasses | Logging, `@timed`, ruff/mypy/pytest config, README stub |
| 2 | Stand-up 15 min/day | Dimensions generator (stores, products, customers) | CSV chunked extractor + snapshot writer | `money.py` + `finance.py` (tests on mini fixture) | `filters.py`, `kpis.py` on a fixture frame | `WriterLock`, `atomic_write`, `RunContext` |
| 3 | | Sales generator (orders, seasonality P1–P7) | Excel + SQLite extractors | `rules.py` registry (steps 3–9) | `timeseries.py` (continuous months, partial, verified zero) | `serve_api.py` with `--fail-first/--delay` (pairs with A) |
| 4 | **Checkpoint 1 (Week 1): four sources extracted to raw Parquet.** | Clean writers + `_manifest.json`; requirement asserts | HTTP extractor (timeout, Retry, `TransientSourceError`) | `classify.py` (dedup, conflict, coherence, outcomes) | `olap.py` (roll-up, drill, pivot, rank, low-margin) | `Pipeline` + `Stage` composition, CLI `retail-bi run` |
| 5 | | Anomaly injector (A01–A13, N01) + `anomaly_manifest.json` | `normalize.py` (ids, labels, statuses) | Dimension builders + `dim_date` | Dashboard shell: `app.py`, sidebar filters, reset, freshness | Prefect flow (4 tasks) calling the same stages |
| 6 | Integration day | **Oracle** `expected_outcomes.json` (row-wise Decimal) + `corrupt` dataset | End-to-end transform on dirty data; fix mismatches vs oracle | Quality gate + `quality_report.json` + rejected Parquet | Page 1 Executive on fixture snapshot | Structured run log `logs/runs.jsonl`; test conftest builders |
| 7 | | Data dictionary appendix (auto-generated from contracts) | Perf pass: chunked path, dtypes | DuckDB staging build + staged checks + publish + retention | Page 2 Products | Reliability tests: failed run keeps snapshot; lock busy |
| **8** | **Checkpoint 2 (Week 2): dirty run reconciles to oracle to the centime; warehouse published; rerun gives identical `fact_content_sha256`.** | Review B's transform | Review C's checks | Idempotency test | Page 3 Stores (heatmap) | Prefect `serve()` with daily 06:00 Africa/Casablanca |
| 9 | | `reconcile_export.py` | Help D: KPI vs DuckDB cross-check test | Help E: failure demos | Page 4 Customers | Benchmark script (baseline / vectorized / chunked) |
| 10 | | Review dashboard numbers vs planted patterns | Edge-case tests (empty, zero revenue, multi-line) | Snapshot-change cache invalidation test | Page 5 Quality & detail, CSV export, search | Benchmark runs at 50k + 250k; save raw JSON |
| 11 | | `reports/insights.py`: compute ≥ 5 insights with numbers | Polish types (`mypy --strict` clean) | Public-mode privacy check | UX polish: formats, palettes, definitions, empty states | README fresh-clone commands, verified |
| **12** | **Checkpoint 3 (Week 3): FEATURE FREEZE.** Full acceptance demo rehearsal (07 §6). Only bug fixes after this. | Screenshots | Bug fixes | Bug fixes | Bug fixes | Optional: forecast module if everything is green |
| 13 | Failure + schedule demo recorded | Report: data & generator | Report: ETL & quality | Report: warehouse & integrity | Report: KPIs, dashboard, insights | Report: Python design, orchestration, benchmark |
| 14 | Report assembled → PDF; slides 8–10 | Slides | Slides | Slides | Slides | Contribution log from `git shortlog` + test ownership |
| **15** | **Checkpoint 4: fresh clone on a different laptop**, full command run, final defense rehearsal (each member explains the whole pipeline) | | | | | |

## Ownership (five members)

| Track | Owns (code + tests + report section) | Cross-reviews |
|---|---|---|
| **A: Data & API** | `datagen/`, `generate_data.py`, `serve_api.py`, data dictionary, anomaly manifest, oracle, insights script | B |
| **B: Extract & Transform** | `extract/`, `transform/normalize.py`, `classify.py` integration, chunking | C |
| **C: Quality & Warehouse** | `money.py`, `finance.py`, `rules.py`, `quality/`, `warehouse/` | D |
| **D: Analytics & Dashboard** | `analytics/`, `dashboard/`, acceptance demo | E |
| **E: Platform & Delivery** | config, logging, errors, lock, `pipeline.py`, `orchestration.py`, benchmark, README, CI, report/slides integration | A |

Every member commits under their own Git identity, owns at least 3 tests, and must be able to explain the full pipeline (the brief grades individual understanding).

## Merge gates (a PR cannot merge if one fails)

1. `pytest` green, `ruff check` clean, `mypy src` clean.
2. Contract change → `contracts.py` and `06-...md` updated in the same PR.
3. Money code: no `float` in persisted totals (grep check in a test).
4. Dashboard code: imports only from `retail_bi.analytics` / `retail_bi.warehouse.reader`, never computes a KPI itself.
5. After day 8: full dirty run reconciles to the oracle.

## Risk register

| Risk | Signal | Mitigation |
|---|---|---|
| Generator late → everyone blocked | Day 4 checkpoint missed | Mini fixture lets B/C/D proceed; A pairs with E on day 3 |
| Oracle and pipeline disagree | Day 6 mismatch | Diff by `line_id` and reason code; the mini fixture isolates the rule at fault |
| Windows file locks on DuckDB | `PermissionError` on cleanup | Versioned files + deferred deletion (02 §6) |
| Prefect setup friction | Day 8 schedule not running | Pipeline already runs from the CLI; Prefect is a thin wrapper. Document `prefect server start` + `serve` |
| Scope creep (ML) | Started before day 12 green | Forecast only after freeze and all gates pass |
| Report written at the end | Day 13 with no evidence | Screenshots, benchmark JSON and insight numbers saved as they are produced (days 10–12) |
