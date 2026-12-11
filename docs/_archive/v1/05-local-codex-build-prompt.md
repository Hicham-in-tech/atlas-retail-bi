# Prompt for local Codex in VS Code

Copy this prompt into local Codex after opening the repository root. It tells Codex to inspect the assignment docs first and implement incrementally without inventing results.

```text
You are implementing the Atlas Retail Python Business Intelligence project in this repository. Start by reading `Description.txt`, `Advanced_Python_BI_Master_Project.pdf` if available, and all files under `docs/`, especially the architecture, roadmap, technology and delivery decision documents. Treat those files as the project contract. Do not replace requirements with guesses.

Goal: build a reproducible, local-first academic BI application in Python for synthetic Atlas Retail data. The required source formats are sales CSV, products XLSX, customers SQLite, and stores JSON fetched through Requests from a local Python HTTP endpoint. Use Python 3.11 or 3.12, Pandas, NumPy, PyArrow, DuckDB, Streamlit, Plotly, Pytest and Prefect. Keep all logic local and do not require paid services or credentials.

Work method:
1. Inspect the current repository and git status before editing. Preserve existing useful work. Do not overwrite user files without inspecting them.
2. Create a short implementation checklist and map each task to the 15-day roadmap. Then implement the mandatory scope in small, coherent changes.
3. Use a modular package with explicit extractor interfaces; typed configuration and run-result dataclasses; chunked/generator CSV reading; vectorized financial calculations; context managers; custom extraction/validation exceptions; structured run logging; and a timing decorator or equivalent.
4. Generate deterministic clean reference data and a separate dirty dataset from a fixed seed. Cover 2025-01-01 through 2026-11-30 and include at least 50,000 sales lines, 15,000 distinct orders, 100 products, 1,000 customers and 8 stores. Preserve coherent order attributes. Create a data dictionary and anomaly manifest with expected and actual counts. Do not commit unnecessarily large generated data.
5. Build immutable run-scoped raw Parquet snapshots. Normalize and validate rows; remove exact duplicates; quarantine conflicting keys and invalid/orphan rows with explicit reason codes; retain cancelled records for operational reporting but exclude them from analytical fact rows. Reconcile every input sales row into mutually exclusive outcomes. Do not silently discard records.
6. Use integer centimes or Decimal for money. Adopt and document a single line-level rounding policy (half-up unless the existing docs specify otherwise). Preserve transaction-time unit cost. Validate line and aggregate financial reconciliation.
7. Build a versioned DuckDB staging database with `dim_date`, `dim_product`, `dim_customer`, `dim_store`, and `fact_sales` at one valid completed order line per fact. Validate keys, foreign keys, grain and totals before publication. Identical inputs must be idempotent. A failed refresh must preserve the last valid snapshot. Use one writer lock and a snapshot manifest/pointer; readers use a stable published snapshot.
8. Keep KPI and OLAP logic independent from Streamlit. Implement every definition in the docs, including distinct order count, filtered AOV, repeat purchase rate, N/A zero-denominator behavior, continuous month series and the missing-versus-verified-zero distinction. Use a consistent filter context and distinguish store city from customer residence.
9. Implement the five required Streamlit pages using Plotly, global filters, reset, empty states, correct MAD/date/percent formatting, definitions, freshness, safe cache invalidation and filtered CSV export. Ensure all relevant visualizations and KPIs update consistently.
10. Implement a Prefect flow with extract, transform, validate and load tasks; retry only transient failures; prevent overlapping writers; document how to run manually and how the 06:00 Africa/Casablanca daily schedule is actually kept alive.
11. Add the minimum tests from the docs, including clean values, duplicates/conflicts, invalids, unknown keys, cancellation, multi-line/repeat orders, empty/zero revenue, idempotency, failed-publish safety, filters and API failures. Run tests and fix failures. Do not claim success unless commands actually pass.
12. Benchmark baseline versus vectorized or chunked processing at 50,000 and 250,000+ rows; record environment, method, elapsed time and peak-memory method. Never invent benchmark numbers.
13. Finish README fresh-clone commands, config example, `.gitignore`, report outline/evidence checklist, contribution log template, and diagram sources in PlantUML. Keep all generated/source-specific paths relative/configurable.

Acceptance checks: a fresh setup can generate sources, start the local API, run ETL, inspect a validated DuckDB snapshot, run tests, launch the dashboard and start orchestration using only documented commands. Demonstrate Agadir plus one category, reconcile displayed KPIs with the exported filtered transactions, change the date range, drill down, show a valid empty selection, and demonstrate that a controlled failed run preserves the previous published warehouse.

Before making large architectural changes, explain the issue and propose a minimal fix. If a required detail is unspecified, use the documented recommendation, record it as an assumption, and keep moving. Ask me only if the choice blocks safe implementation. Keep a concise changelog of what you implement and the exact validation commands/results.
```

