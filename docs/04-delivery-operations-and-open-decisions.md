# Atlas Retail BI - decisions, tests, operations and delivery (v2)

## 1. Architecture decision log (decided; change only through a new ADR row)

| # | Decision | Choice | Rejected alternative | Rationale |
|---|---|---|---|---|
| ADR-01 | Money representation | int64 **centimes**; discount in **basis points**; half-up at line level | float; Decimal column ops | Exact *and* vectorized; `Decimal` would force row loops |
| ADR-02 | Rejection precedence | Fixed 12-step order (06 §5); first failure = `reason_code`, all failures kept | Multi-label outcome | Mutually exclusive counts make reconciliation possible |
| ADR-03 | Key conflicts | Quarantine **all** versions of a conflicting `line_id` | Keep first / latest | The brief says "do not silently discard"; no basis for picking a winner |
| ADR-04 | Unknown FK policy | Reject the line (`UNKNOWN_*`); CRITICAL only if total reject rate > 10 % | Fail the whole run on the first orphan | The brief allows either; per-line keeps a dirty run useful |
| ADR-05 | Order coherence | Lines of an order disagreeing on date/customer/store/status → reject the whole order | Majority vote | Same reasoning as ADR-03 |
| ADR-06 | Ingestion typing | Extract everything as **strings**; type in transform | Let pandas infer | Bad values must reach the rules, not crash the reader |
| ADR-07 | Raw immutability | `data/raw/<run_id>/<source>.parquet` + `.meta.json` opened in exclusive-create mode (`"xb"`) | Overwrite latest | Mechanically immutable |
| ADR-08 | Publication | New DuckDB file per run + atomic `current.json` swap + keep 3 | In-place table replace | Readers never see partial state; failure is harmless; Windows-safe |
| ADR-09 | Writer exclusion | Lock file (`O_EXCL`) + Prefect tag concurrency limit 1 | Only Prefect limit | The CLI path also needs protection |
| ADR-10 | Validation tooling | Own rule registry (`@rule`) | Pandera | Per-row reason codes; shows decorators (rubric) |
| ADR-11 | Dashboard data path | Load the denormalized view once per snapshot; filter in pandas | SQL per widget | ~57k rows; one filter function means cards and charts can't diverge |
| ADR-12 | Cache invalidation | `st.cache_data` keyed on `snapshot_id` | TTL | Exact invalidation on publish |
| ADR-13 | Datasets | clean / dirty / corrupt from one seed | Dirty only | Reference (brief), demo, failure demo |
| ADR-14 | Test oracle | Generator writes expected outcomes computed independently | Assert on pipeline output snapshots | Independent check of the vectorized code |
| ADR-15 | Retry layer | HTTP-level retries only; Prefect retries only on `TransientSourceError` | Retries at both levels | Avoids multiplicative retries; satisfies "transient only" |
| ADR-16 | Missing vs zero month | Coverage-driven: inside coverage with no rows = verified 0; outside = NaN gap | Fill all with 0 | Brief requirement; S06 Aug 2026 is the demo case |
| ADR-17 | Prior period | Same-length window immediately before; N/A if before coverage | Previous calendar month only | Works for any date range |
| ADR-18 | Forecasting | Optional, after day-12 freeze; naive + seasonal naive + linear | Prophet / deep learning | Simple, explainable, no heavy dependencies |

## 2. Test matrix (brief minimum ↔ test file)

| Brief test | Test file | Fixture | Assertion |
|---|---|---|---|
| Clean fixture | `unit/test_finance.py`, `integration/test_clean_run.py` | mini, clean | Hand-computed centimes; clean run has 0 rejected, matches oracle |
| Duplicate / conflicting key | `unit/test_classify.py::test_duplicates_and_conflicts` | mini | 1 dup removed; both conflict rows rejected `KEY_CONFLICT` |
| Invalid numeric / date | `unit/test_rules.py` (parametrized per reason) | mini | Correct reason code; none in fact |
| Unknown FK | `unit/test_classify.py::test_unknown_fk` | mini | `UNKNOWN_*`; CRITICAL when the rate exceeds the threshold |
| Cancellation | `unit/test_kpis.py::test_cancelled_excluded` | mini | Not in revenue or order count |
| Multi-line order | `unit/test_kpis.py::test_orders_distinct_and_repeat_rate` | mini | Orders = distinct; repeat rate hand-computed |
| Empty / zero revenue | `unit/test_kpis.py::test_empty_and_zero` | empty frame, zero-price row | N/A, no `ZeroDivisionError` |
| Idempotent reload | `integration/test_idempotency.py` | clean (small scale) | Same `fact_content_sha256` and totals |
| Failed validation | `reliability/test_failed_run_preserves.py` | corrupt | `current.json` unchanged; old DB still opens |
| KPI filter | `integration/test_kpi_filters.py` + `test_kpi_vs_duckdb.py` | dirty | pandas KPIs = DuckDB SQL; Agadir+category = sum of the export |
| *Extra* dirty reconciliation | `integration/test_dirty_vs_oracle.py` | dirty | Every outcome count and the centime totals equal the oracle |
| *Extra* API retries / timeout | `reliability/test_http_extractor.py` | local server on port 0 | `--fail-first 2` succeeds; `--delay` raises `TransientSourceError` |
| *Extra* writer lock | `reliability/test_lock.py` | tmp dir | Second writer gets `LockBusyError`; stale lock reclaimed |
| *Extra* determinism | `integration/test_generator_determinism.py` | 2 runs, same seed | Identical canonical hashes |
| *Extra* geography | `unit/test_filters.py::test_store_vs_customer_city` | mini | City filter uses `store_city` |

Integration tests generate a **small-scale** dataset (`--orders 3000`) into `tmp_path`, so the suite stays under ~1 minute. Mark full-size runs `@pytest.mark.slow`.

## 3. Operational run contract

Each run logs (JSON lines, `logs/runs/<run_id>.jsonl` + summary in `logs/runs.jsonl`): run_id, dataset, per-stage start/end/duration, rows in/out per source, outcome counts, quality status, findings, published snapshot_id (or `null`), exception type and message. Customer IDs and names are never logged.

Failure semantics:

| Failure | Where | Effect |
|---|---|---|
| Source missing or schema | Extract | `SourceSchemaError`, run failed, nothing written beyond raw |
| API down / slow | Extract | Retries → `TransientSourceError` → Prefect retries once → failed |
| CRITICAL quality | Validate | Report written (`status: failed`), no warehouse build |
| Staged DB check fails | Load | Staged file deleted, `current.json` untouched |
| Lock busy | Load | `LockBusyError`, exits without building |

## 4. Deliverables checklist

### Repository
- [ ] `pyproject.toml`, `requirements.lock`, `config/config.example.toml`, `.gitignore`, README with every command (03 §5)
- [ ] Generator + three datasets + `_manifest.json` + `anomaly_manifest.json` + `expected_outcomes.json`
- [ ] Data dictionary (`docs/06` + auto-generated `reports/data_dictionary.md`)
- [ ] Four extractors, raw snapshots with metadata, chunked CSV generator
- [ ] Rule registry, classification, quarantine Parquet, quality report, reconciliation
- [ ] DuckDB star schema, staged checks, atomic publish, retention, lock
- [ ] Analytics package (KPIs, OLAP, time series) with no Streamlit import
- [ ] Five-page dashboard, global filters, reset, empty states, export, definitions, freshness
- [ ] Prefect flow + serve schedule + manual run; success and failure evidence (screenshots of the Prefect UI)
- [ ] Test suite green; ruff and mypy clean; benchmark JSON + summary

### Academic
- [ ] Report 8–12 pages (outline below) → PDF
- [ ] ≥ 5 numeric insights + 2 recommendations, observational wording ("is associated with", not "causes"); state that the patterns were planted by the generator
- [ ] One screenshot per dashboard page
- [ ] Slides 8–10: problem, architecture, data & quality, warehouse, dashboard, engineering, results, demo, contributions
- [ ] Contribution log: responsibilities, commit counts (`git shortlog -sn`), tests owned
- [ ] AI-assistance disclosure section (the brief requires it)

### Report outline (≈ 10 pages)
1. Business objectives & questions (½) · 2. Architecture (1, diagram 01) · 3. Data generation & dictionary (1) · 4. ETL & quality rules, precedence, reconciliation results (1½) · 5. Warehouse model & publication (1, diagrams 03/04) · 6. Python design: rubric table from 02 §3 (1½) · 7. KPI formulas (½) · 8. Dashboard + screenshots + insights (2) · 9. Orchestration, tests, benchmark (1) · 10. Limitations, recommendations, AI disclosure, contributions (½)

## 5. Rubric → where the evidence is

| Criterion (pts) | Evidence a grader can open in < 1 min |
|---|---|
| Sources & dataset (2) | `generate_data.py`, `_manifest.json`, the API at `/api/v1/stores`, `data/raw/<run>/<source>.meta.json` |
| ETL & quality (4) | `quality_report.json`, `rejected_sales.parquet`, dashboard page 5 waterfall, `test_dirty_vs_oracle.py` |
| Warehouse (2.5) | `current.json`, `publications.jsonl`, `warehouse/checks.py`, idempotency + failure tests |
| Advanced Python (3.5) | 02 §3 table, `extract/base.py`, `rules.py` decorators, `reader.py` context manager, benchmark report |
| Analytics & dashboard (4) | `analytics/`, 5 pages, acceptance demo (07 §6), insights section |
| Automation & testing (2) | Prefect UI screenshots, `logs/runs.jsonl`, `pytest` output |
| Report, demo, contributions (2) | README commands, report PDF, contribution log, defense |

## 6. Boundary

This is a local educational system on synthetic data. It has no authentication, hosting, backups, legal basis for real PII, or SLA. Do not load real customer data or expose it publicly. The report states this explicitly.
