# Atlas Retail BI - 15-day implementation roadmap

## Goal and acceptance boundary

Deliver the assignment's reproducible Python BI repository for synthetic Atlas Retail data. A fresh clone must be able to generate all four source types, run a quality-gated full-refresh pipeline, publish a DuckDB star schema, start the dashboard, run tests, and reproduce the documented benchmark. Submission includes source, tests, technical report, presentation, and contribution log.

The brief says 15 days while its milestone table says weeks 1-4. Treat the 15-day duration as the schedule constraint and use the week labels as milestone groupings, not as four calendar weeks. The schedule below assumes 15 working days; shift dates to match the class calendar.

## Work map

| Days | Milestone | Work and owner focus | Exit evidence |
|---|---|---|---|
| 1 | Scope and repository | Agree KPI definitions and quality policy; create package/repo/environment; assign five owners; create issue board and contribution log | Clean repo, `pyproject.toml`, agreed contracts, architecture decision notes |
| 2-3 | Data generation and sources | Build deterministic generator; export clean and dirty CSV/Excel/SQLite; serve store JSON locally; write dictionary and anomaly manifest | Same seed recreates same logical records; four sources read locally; counts and anomaly expectations documented |
| 4-5 | Extraction and raw snapshots | Define extractor protocol and implementations; chunk sales CSV; add Requests timeout/retry; timestamped immutable Parquet snapshots and run metadata | Four extractor tests; raw source snapshots are never overwritten |
| 6-7 | Transform and quality gate | Normalize types/labels; deduplicate; quarantine with reasons; resolve foreign keys; isolate cancellations; calculate money using agreed rounding | Reconciliation balances; machine-readable quality report; critical failures stop publication |
| 8 | Warehouse | Build date/product/customer/store dimensions and line-grain fact in staging DuckDB; validate keys and totals; publish only after success | Star-schema checks pass; identical full refresh is idempotent; failed refresh preserves last valid snapshot |
| 9-10 | KPI and OLAP package | Implement reusable filtered KPI functions, continuous monthly series, rankings, pivot and drill paths | Fixture-level expected values; all KPI formulas reconcile to facts; no Streamlit dependency in domain package |
| 11-12 | Dashboard | Build five required pages, global filters, reset/empty states, CSV export, MAD formatting, definitions and freshness | Agadir + category acceptance walkthrough; exported transactions reconcile to cards |
| 13 | Orchestration and reliability | Prefect flow/tasks, retry only transient API errors, lock overlapping writers, structured logs; demonstrate success and controlled failure | Manual flow works; schedule instructions documented; prior warehouse survives failed run |
| 14 | Testing, benchmark, report | Complete minimum suite; measure baseline/vectorized or chunked at 50k and 250k+; collect screenshots; write evidence-based insights | Tests and benchmark reproducible; report draft cites actual measurements and limitations |
| 15 | Fresh setup and defense | Clone/fresh environment rehearsal, regenerate all data, ETL, dashboard, tests and demo; finalize slides and member contributions | Evaluator-ready setup commands; 8-12 page report, 8-10 slides, contribution log; each member can explain pipeline |

## Suggested five-person ownership

| Member | Primary ownership | Required cross-review |
|---|---|---|
| A - Data generation and sources | Deterministic generator, source files, local API, dictionary/anomaly manifest | Member B reviews source contracts and reproducibility |
| B - ETL and quality | Extractors, raw Parquet, normalization, quarantine and reconciliation | Member C reviews money calculations and quality policy |
| C - Warehouse | DuckDB staging, dimensions/fact, publication and integrity checks | Member D reviews KPI-to-fact lineage |
| D - Analytics and dashboard | KPI package, OLAP helpers, Streamlit pages and exports | Member E checks filters, usability and acceptance walkthrough |
| E - Orchestration and delivery | Prefect, tests coordination, logging, benchmark, README/report/slides | Member A reviews fresh-clone commands |

These are ownership boundaries, not silos: everyone should review at least one other area, contribute commits/tests, and be able to explain the full pipeline as required by the brief. Record actual assignment, commits and test evidence in the contribution log.

## Merge gates

1. **Source contract gate:** schemas, keys, units, date range, seed, store endpoint and anomaly counts are fixed before ETL work proceeds.
2. **Quality gate:** each raw line is assigned exactly one mutually exclusive outcome (accepted completed, valid cancelled, exact duplicate, rejected/quarantined); counts reconcile to source rows. Conflicting IDs do not get silently resolved.
3. **Financial gate:** use integer centimes or Decimal with a documented policy. Recommended policy: round each line's net revenue to the nearest centime using half-up rounding; cost is quantity times stored unit cost in centimes; gross profit is rounded line revenue minus line cost. Confirm with the team and apply everywhere.
4. **Publication gate:** validate staged snapshot first. Replace/publish the warehouse only on success; record snapshot ID and input/run metadata. A failure leaves the last good version addressable.
5. **Analytics gate:** filtered totals are recomputed for the same filtered population, and order count is distinct orders, never line count. Empty denominators yield N/A.
6. **Release gate:** run all scripted fresh-setup commands from a clean environment and demonstrate both success and controlled failure.

## Minimum definition of done

- Four runnable local sources: `sales.csv`, `products.xlsx`, `customers.sqlite`, and a Python-served stores JSON endpoint fetched with Requests.
- At least 50,000 sales lines, 15,000 orders, 100 products, 1,000 customers, and 8 stores, covering 2025-01-01 through 2026-11-30.
- Clean reference fixtures plus separate dirty data with documented expected counts for duplicates, conflicting IDs, missing dates, bad quantities, orphan IDs and invalid discounts.
- Quality report, rejected-row quarantine and balanced reconciliation.
- Star schema at one valid completed order line per fact, with every required KPI supported by traceable facts.
- Five dashboard pages and consistent global filters; no crash on valid empty selection.
- Prefect flow, scheduled-refresh instructions, no overlapping writes, structured logs, retry policy and failure-preservation demonstration.
- Test suite covers each minimum case from the brief; benchmark covers 50k and 250k+ rows with method and environment recorded.
- Technical report (8-12 pages), presentation (8-10 slides), screenshots, at least five numeric evidence-based insights, two actionable recommendations and contribution log.

## Risks and schedule controls

- **Fifteen-day compression:** prioritize mandatory descriptive BI; forecasting is explicitly optional. Freeze features by day 10.
- **Cross-source key drift:** generate all entities from one seed/config and validate key coverage before publishing.
- **Conflicting duplicate semantics:** quarantine same-key/different-payload records; do not pick a winner arbitrarily.
- **Money inconsistencies:** define a single rounding unit and rounding mode before implementing dashboard cards.
- **DuckDB file replacement/readers:** keep versioned snapshots, coordinate refresh and dashboard reads, and publish a small current-snapshot pointer/manifest only after validation.
- **Misleading zero months:** show a continuous calendar series and distinguish confirmed zero-sales from absent/incomplete source data.
- **Late report data:** collect screenshots, run counts and measured benchmark results during implementation, not on the last day.

