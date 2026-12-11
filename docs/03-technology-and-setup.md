# Atlas Retail BI - technology and local setup (v2)

## 1. Stack

| Area | Choice | Why / note |
|---|---|---|
| Runtime | **Python 3.12** (3.11 compatible), venv, Git | `StrEnum`, `tomllib`, better typing; required by the brief |
| Dataframes | pandas ≥ 2.2, NumPy | Vectorized int64 finance; `dtype=str` ingestion |
| Columnar | PyArrow | Raw / processed Parquet snapshots |
| Warehouse | DuckDB (Python API) | Reads Parquet natively; one versioned file per run |
| Dashboard | Streamlit ≥ 1.40 (`st.navigation`), Plotly | One entry script owns the global filters |
| API client | Requests + `urllib3.util.Retry` | Timeout `(3.05, 10)` s, 3 retries on connect/502/503/504, GET only |
| API server | stdlib `http.server.ThreadingHTTPServer` | No extra dependency |
| Excel | openpyxl | Write and read `products.xlsx` |
| SQLite | stdlib `sqlite3` | `contextlib.closing` |
| Orchestration | Prefect 3.x | Flow + 4 tasks; `serve()` with a cron schedule |
| Timezone | **`tzdata`** | Windows has no IANA database; needed for `Africa/Casablanca` |
| Tests | pytest, pytest-cov | unit / integration / reliability markers |
| Quality | ruff (lint + format), mypy (+ `pandas-stubs`, `types-requests`) | Points for code quality |
| Benchmark | stdlib `time.perf_counter`, `tracemalloc`; optional `psutil` for RSS | Peak-memory method documented |
| Optional | statsmodels **or** scikit-learn (ML extension only) | Only if the team adopts the extension |

Pandera is **not** used: the rule registry in `transform/rules.py` already produces per-row reason codes, which Pandera does not do well. Write that justification in the report.

**Versions:** pin at day 1 with lower bounds in `pyproject.toml`, and commit `requirements.lock` from `pip freeze`. The report lists the **actual** installed versions (`reports/versions.txt`), never versions copied from this doc.

## 2. `pyproject.toml` skeleton

```toml
[project]
name = "retail-bi"
requires-python = ">=3.11,<3.13"
dependencies = ["pandas>=2.2", "numpy", "pyarrow", "duckdb>=1.1", "streamlit>=1.40",
                "plotly", "requests", "openpyxl", "prefect>=3,<4", "tzdata"]
[project.optional-dependencies]
dev = ["pytest", "pytest-cov", "ruff", "mypy", "pandas-stubs", "types-requests", "psutil"]
[project.scripts]
retail-bi = "retail_bi.cli:main"
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"
[tool.setuptools.packages.find]
where = ["src"]
[tool.pytest.ini_options]
testpaths = ["tests"]
markers = ["integration", "reliability", "slow"]
```

## 3. Configuration (`config/config.example.toml`)

```toml
[project]
root = "."                       # all paths resolve against this; no absolute paths in code
dataset = "dirty"                # clean | dirty | corrupt
seed = 2026
period_start = "2025-01-01"
period_end   = "2026-11-30"

[paths]
source = "data/source"
raw = "data/raw"
processed = "data/processed"
rejected = "data/rejected"
warehouse = "warehouse"
logs = "logs"

[api]
base_url = "http://127.0.0.1:8000"
connect_timeout_s = 3.05
read_timeout_s = 10
retries = 3
backoff_factor = 0.5

[quality]
warn_reject_rate = 0.02
max_reject_rate = 0.10
cancel_rate_range = [0.01, 0.10]

[extract]
csv_chunksize = 20000

[warehouse]
keep_snapshots = 3
stale_lock_hours = 2

[dashboard]
public_mode = false

[schedule]
cron = "0 6 * * *"
timezone = "Africa/Casablanca"
```

Precedence: defaults in `config.py` < TOML file < environment variables `RETAIL_BI__SECTION__KEY` < CLI flags (`--dataset`).

## 4. Fresh-clone setup (Windows PowerShell; macOS/Linux equivalents in README)

```powershell
git clone <repo> ; cd <repo>
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1          # if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item config\config.example.toml config\config.toml
```

## 5. Command interface (all of it goes in the README)

```powershell
# 1. Generate the clean, dirty and corrupt datasets + manifests + oracle (deterministic)
python scripts/generate_data.py --seed 2026 --output data/source

# 2. Stores API (dedicated terminal)
python scripts/serve_api.py --dataset dirty --port 8000
#    reliability demos:  --fail-first 2   (503 twice → retries succeed)
#                        --delay 15       (exceeds read timeout → TransientSourceError)

# 3. Run the ETL once (no Prefect needed)
retail-bi run                      # = python -m retail_bi run --config config/config.toml
retail-bi run --dataset corrupt    # controlled failure: gate stops, current snapshot kept
retail-bi status                   # print current.json + last run summary

# 4. Tests
pytest                             # all
pytest -m "not slow"               # quick loop

# 5. Dashboard
streamlit run dashboard/app.py

# 6. Orchestration
prefect server start                                       # terminal A (UI at http://127.0.0.1:4200)
prefect config set PREFECT_API_URL=http://127.0.0.1:4200/api
python -m retail_bi.orchestration run                      # one manual flow run
python -m retail_bi.orchestration serve                    # terminal B: keeps the 06:00 schedule alive

# 7. Benchmark
python scripts/generate_data.py --seed 2026 --orders 100000 --output data/bench --only clean
python scripts/benchmark.py --sizes 50000 250000 --repeat 5 --out reports/benchmark
```

**Schedule truth:** the 06:00 Africa/Casablanca schedule only fires while `serve` (and the Prefect server) are running. Say this in the README and report; do not claim an unattended schedule. In Prefect 3 the schedule is declared in code, e.g. `flow.serve(name="daily-refresh", schedules=[Cron("0 6 * * *", timezone="Africa/Casablanca")])` (`from prefect.schedules import Cron`; on early 3.0 releases use `CronSchedule` from `prefect.client.schemas.schedules`). Check against the installed version on day 5.

**Retry policy (one layer only):** HTTP retries live in the extractor (`urllib3 Retry`). Prefect tasks use `retries=0`, except the extract task, which retries once only when `retry_condition_fn` sees a `TransientSourceError`. Schema or validation errors are never retried.

## 6. Performance evidence (brief §07)

`scripts/benchmark.py` measures, on the generated 50k and 250k line datasets:

| Variant | What runs |
|---|---|
| Baseline | `iterrows()` + `Decimal` per line for net / cost / profit |
| Vectorized | int64 NumPy centime math (production path) |
| Full read vs chunked read | `read_csv` whole file vs `iter_chunks(20000)` + per-chunk transform |

Method: 1 warm-up + 5 timed repeats, report median and min. `time.perf_counter` around the transform only (I/O measured separately). Peak memory comes from `tracemalloc` (Python + NumPy allocations; it **does not** see Arrow buffers), with psutil RSS before/after as a secondary measure. The results JSON includes the CPU, RAM, OS, Python and library versions. Also assert that both variants produce **identical totals** (the benchmark is also a correctness check). Numbers go in the report exactly as measured.

## 7. Repository hygiene

`.gitignore`: `.venv/`, `data/**` (keep `.gitkeep`), `warehouse/`, `logs/`, `config/config.toml`, `.streamlit/secrets.toml`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`, `*.duckdb`, `*.parquet`. Commit the generator, the mini fixtures, the docs, the config example and the benchmark summary (JSON + markdown).
