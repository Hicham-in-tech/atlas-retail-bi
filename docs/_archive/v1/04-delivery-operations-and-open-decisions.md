# Atlas Retail BI - delivery, operations and open decisions

## Deliverables checklist

### Repository and application

- [ ] Complete modular Python source; dependency declaration and configuration example.
- [ ] Deterministic data generator, four local source types, clean reference data, dirty data, anomaly manifest and data dictionary.
- [ ] Immutable timestamped raw Parquet snapshots with run/source/time/count metadata.
- [ ] Transformation, quarantine reason codes, machine-readable quality report and balanced reconciliation.
- [ ] Validated DuckDB star schema at one completed sales line per fact.
- [ ] Reusable KPI/OLAP package and five-page Streamlit/Plotly application.
- [ ] Prefect flow, manual and scheduled operation instructions, locking, structured logging and failure-safe publication.
- [ ] Pytest unit/integration/reliability suite; reproducible benchmark for 50k and 250k+ rows.
- [ ] README with exact fresh setup, generate, API, ETL, test, dashboard and orchestration commands.

### Academic submission

- [ ] Technical report of 8-12 pages: business objective, architecture, model, ETL/quality, Python design, KPI formulas, quality results, screenshots, performance measurements, limits and recommendations.
- [ ] At least five evidence-based insights with numeric support and two actionable recommendations; describe observed association without asserting causation.
- [ ] Eight to ten presentation slides: problem, design, implementation, results, demo and individual contributions.
- [ ] Contribution log with each member's responsibilities, commits and tests.
- [ ] Each student can explain the whole pipeline and their own code; disclose AI assistance and cite external code as requested in the assignment.
- [ ] Demonstration: select Agadir plus category, reconcile KPI cards with exported transactions, change date, verify drill-down, show valid empty result, successful run and controlled failure preserving the prior warehouse.

## Required tests

1. Clean fixture has expected accepted rows and money values.
2. Exact duplicates are counted; same key with different payload is quarantined.
3. Invalid quantity/date/discount produces an explicit reason and never reaches the fact.
4. Unknown dimension keys are rejected or trigger documented critical failure.
5. Cancelled rows do not count as revenue or orders.
6. Multi-line order counts once; repeat purchase uses distinct orders.
7. Empty records and zero revenue do not divide by zero and produce N/A where defined.
8. Identical rerun preserves fact count and totals.
9. Failed validation preserves last published warehouse.
10. KPI filters reconcile with known fixture totals and exported transaction rows.
11. API timeout/transient failure behavior is bounded and reported clearly.
12. Store/customer city filters use the intended geography field.

## Operational run contract

Each flow run must log run ID, source extraction timestamps, input row counts, accepted/cancelled/duplicate/rejected counts, task duration, outcome, exception category and published snapshot ID. Avoid logging raw customer identifiers. Preserve rejected rows for academic diagnosis locally but do not expose them publicly.

Use one writer at a time. Extract/transform into run-scoped directories. Build the database in staging, close writer connections, validate, then publish the new version with an atomic manifest update. Keep prior snapshots for rollback; define cleanup/retention. Dashboard readers use a stable published snapshot and read-only access. A refresh should not corrupt a currently served warehouse.

The daily schedule is proposed for 06:00 `Africa/Casablanca`; document the actual Prefect serving/worker process that keeps it alive. A schedule configuration alone does not execute while the local machine/process is stopped.

## Assumptions already fixed by the brief

- Business is fictional Atlas Retail, Morocco; stores in Agadir, Casablanca, Marrakech and Rabat, but at least eight store records total.
- Synthetic records only; no paid service, credential or production PII.
- Dataset period: 2025-01-01 through 2026-11-30 inclusive.
- Minimum 50,000 lines, 15,000 orders, 100 products, 1,000 customers and 8 stores.
- Cancelled operational rows are retained in source/reporting but excluded from analytics facts.
- Full refresh is mandatory; incremental loading is optional.
- Forecasting is optional and must not delay core BI requirements.
- Source product cost is constant in the assignment, but fact records preserve the transaction-time unit cost.
- No tax, returns or operating expenses are included in KPI scope.

## Decisions the team should make and record before implementation

| Decision | Recommended starting point | Why/what to document |
|---|---|---|
| Currency precision | Integer centimes, half-up rounding at line level | Brief requires line rounding but does not specify rounding mode |
| Dirty anomaly precedence | Exact duplicate -> conflicting ID -> invalid row -> cancellation -> accepted | Makes mutually exclusive reconciliation possible; document how mixed-error rows count |
| Quality stop threshold | Critical schema/key/finance checks always stop; configurable rejection-rate threshold | Assignment suggests stop on critical or excessive errors, but leaves threshold open |
| Store API | Local standard-library HTTP server, fixed endpoint and documented port | No dependency/service cost and fulfills Requests/API requirement |
| Parquet organization | `data/raw/<run_id>/<source>/...` and `data/processed/<run_id>/...` | Immutable snapshots and reproducible lineage |
| Snapshot publication | Versioned DuckDB files + atomic manifest/pointer + one writer lock | Safer than replacing a DB that dashboard readers may hold |
| Missing month | Show continuous timeline; zero only with confirmed complete source coverage | Prevents a missing extract being interpreted as no sales |
| AOV under line filters | Label “filtered AOV”; count distinct orders among remaining fact rows | Category/store filters can leave only some lines per order |
| Customer list privacy | Synthetic names only; omit/export only permitted columns | Avoid unsafe exposure if dashboard is later hosted |
| Forecasting | Skip until mandatory acceptance gates pass | Explicitly optional; not a substitute for required features |

## Limits and production readiness boundary

The assignment requests a functioning local educational application. It does not specify a real business source, authentication, authorization, hosting, backup target, availability target, privacy/legal basis, data retention policy, observability service or disaster recovery. Do not load real customer data or expose this dashboard publicly until those are designed and approved. For the assessed local project, document that the API, data and dashboard are local and synthetic, and keep secrets and generated data out of Git.

## Evaluation rubric alignment (20 points)

| Criterion | Points | Evidence to make easy to find |
|---|---:|---|
| Source ingestion and dataset | 2 | Four sources, reproducible generator, source metadata |
| ETL and data quality | 4 | Normalization, quarantine, reconciliation, validation, failure preservation |
| Warehouse and modeling | 2.5 | Correct fact grain, dimensions, stable keys, snapshot integrity |
| Advanced Python design | 3.5 | Abstraction, typing, modularity, decorators, generators, resource handling, benchmark |
| Analytics and dashboard | 4 | Correct KPIs, global filters, OLAP, charts, export, evidence-backed insights |
| Automation and testing | 2 | Prefect flow/schedule, logs and automated tests |
| Report, demo and contributions | 2 | Reproducible docs, report, defense, contribution record |

