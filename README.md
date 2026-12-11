# Atlas Retail BI

End-to-end retail BI platform in Python (Master Big Data & AI, Advanced Python Programming capstone):
synthetic heterogeneous sources → quality-gated ETL → DuckDB star schema → Streamlit dashboard,
orchestrated with Prefect.

> Status: **Day 2 of 15**. Design docs are in [`docs/`](docs/README.md); the visual overview is in
> [`docs/project-map.html`](docs/project-map.html); the team workflow (FR) is in
> [`notion/GUIDE-NOTION-ET-GIT.md`](notion/GUIDE-NOTION-ET-GIT.md).

## Setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
Copy-Item config\config.example.toml config\config.toml
```

## Commands available today

```powershell
pytest                     # unit tests
ruff check .               # lint
mypy                       # strict typing on src/
python scripts/generate_data.py --seed 2026 --output data/source   # dimensions (Day 2)
streamlit run dashboard/app.py                                      # dashboard shell
```

The remaining commands (API, ETL, orchestration and benchmark) are listed in
[`docs/03-technology-and-setup.md`](docs/03-technology-and-setup.md) and are added here as they land.

## Team

| Member | Branch | Scope |
|---|---|---|
| Hicham (lead) | `hicham` → `main` | Contracts, generator, ETL core, quality gate, warehouse, orchestration, executive page |
| Noura | `noura` | Stores API, HTTP extractor, Stores page |
| Aicha | `aicha` | Excel + SQLite extractors, data dictionary, Customers page |
| Fatim-Ezzehra | `fatim-ezzehra` | Formatting, OLAP, Products page |
| Sara | `sara` | Export reconciliation, benchmark, Data-quality page, contribution log |

AI assistance (Claude) is used and is disclosed in the report, as the brief requires.
