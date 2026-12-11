# Atlas Retail BI - technology and local setup

## Required technologies from the assignment

Use Python for all application, pipeline and orchestration logic. Use only synthetic data and local services; do not add paid APIs or external ETL/BI services.

| Area | Required choice | Purpose |
|---|---|---|
| Runtime | Python 3.11 or 3.12, isolated environment, Git | Reproducible development |
| Tabular processing | Pandas, NumPy | Typed cleaning, vectorized transformations and KPIs |
| Columnar files | PyArrow | Parquet snapshots |
| Analytical warehouse | DuckDB Python API | Local star-schema database |
| Dashboard/charts | Streamlit, Plotly | Five interactive executive views |
| API extraction | Requests | Fetch local store JSON with timeout and limited retry |
| Orchestration | Prefect | Ordered extract/transform/validate/load flow and daily schedule |
| Testing | Pytest | Unit/integration/reliability suite |
| Data-source support | Python standard library (`sqlite3`, `http.server`), Excel reader/writer library such as `openpyxl` | SQLite and local JSON endpoint; `.xlsx` handling |

Pandera is optional for schema validation; plain typed validation functions are sufficient. Keep dependencies to the minimum that the implementation uses. Pin compatible versions in `pyproject.toml` or a lockfile and record actual versions in the report. Do not invent benchmark results or claim an unverified version set.

## Local source formats

- Generate `sales.csv`, `products.xlsx`, and `customers.sqlite` under `data/source/`.
- Generate separate clean reference records and dirty input variants with a fixed seed.
- Run `scripts/serve_api.py` to serve generated stores JSON from localhost; extract it using Requests with explicit connect/read timeout and bounded retries for transient failures only.
- Keep all secrets out of source. This exercise needs no credentials.

## Suggested developer setup

Exact commands should be tested and copied into the root README. A typical Windows PowerShell setup is:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

If Windows does not provide the `py` launcher, install Python 3.11/3.12 and use that executable. Put development tools and the selected Excel engine in the declared project dependencies.

## Suggested command interface

Implement commands in Python package entry points or documented scripts. Final names can vary, but README must document every operation:

```powershell
# Generate deterministic source data
python scripts/generate_data.py --seed 2026 --output data/source

# Start the local stores API in a dedicated terminal
python scripts/serve_api.py --host 127.0.0.1 --port 8000

# Run the complete ETL once
python -m retail_bi.pipeline run --config config/config.toml

# Run the minimum suite
pytest

# Start the dashboard
streamlit run dashboard/app.py

# Start Prefect orchestration / worker or serve process
python -m retail_bi.orchestration --config config/config.toml
```

The assignment proposes a daily schedule at 06:00 Africa/Casablanca. Document a Prefect-supported deployment/worker command and the schedule definition actually implemented. Do not imply that a schedule runs while no local process/worker is active. A manually triggered flow must remain available.

## Configuration

Provide `config/config.example.toml` and allow a user to copy it to an ignored local `config.toml`. Configure input paths, local API base URL, date range, random seed, output roots, quality rejection threshold, HTTP timeout/retry, logging level and snapshot retention. Resolve paths relative to the configured project root; do not bake in a developer's absolute path.

## Minimum engineering patterns

- A common `Extractor` ABC or Protocol, with separate CSV, Excel, SQLite and HTTP implementations.
- Typed dataclasses/config and public-function type annotations.
- Generator/chunked CSV iterator to avoid requiring all raw sales rows in memory.
- Vectorized Pandas/NumPy calculations; benchmark against a baseline or compare chunking.
- Context managers for DB and files; timing/logging decorator or equivalent reusable instrumentation.
- Custom extraction and validation exceptions; structured logs with run ID and task timings.
- No blanket exception suppression; retry only transient HTTP/network cases.

## Performance evidence

The brief requires a baseline versus vectorized or chunked comparison at 50,000 and 250,000+ rows. Record machine/runtime/library versions, data generation method, warm/cold run policy, repeated measurements, elapsed time and peak memory method. State exactly what is included in timing. Keep raw results under `reports/benchmark/` and summarize them in the technical report. Do not use made-up expected figures as results.

## Repository hygiene

Commit code, small fixtures, docs and config examples. Ignore `.venv/`, generated source data if large, Parquet snapshots, rejected raw rows, DuckDB files, logs, caches, secrets and local config. `README.md` must make a fresh clone reproducible without source edits.

