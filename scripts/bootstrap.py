"""Prepare a fresh machine or container: generate the data if missing, then run the ETL once.

The stores API is started in a background thread for the duration of the run, so one command gives a
published warehouse. Usage: ``python scripts/bootstrap.py [--dataset dirty] [--force]``
"""

from __future__ import annotations

import argparse
import runpy
import sys
import threading
from dataclasses import replace
from pathlib import Path

from retail_bi.config import load_config
from retail_bi.contracts import DATASETS
from retail_bi.datagen import generate
from retail_bi.logging_utils import configure_logging
from retail_bi.models import RunContext
from retail_bi.pipeline import Pipeline, default_extractors
from retail_bi.warehouse.reader import read_manifest

SERVE_API = Path(__file__).resolve().parent / "serve_api.py"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Génère les données et publie l'entrepôt.")
    parser.add_argument("--config", type=Path, default=None)
    parser.add_argument("--dataset", choices=DATASETS, help="forcer les données de démonstration")
    parser.add_argument("--force", action="store_true", help="recharger même si un snapshot existe déjà")
    args = parser.parse_args(argv)
    cfg = load_config(args.config, overrides={"project": {"dataset": args.dataset}} if args.dataset else None)
    if read_manifest(cfg.path("warehouse")) and not args.force:
        print("Un snapshot est déjà publié (utiliser --force pour recharger).")
        return 0
    if not (cfg.source_dir() / "sales.csv").is_file():
        generate(cfg.project.seed, cfg.path("source"), DATASETS)
    make_server = runpy.run_path(str(SERVE_API))["make_server"]
    server = make_server((cfg.source_dir() / "stores.json").read_bytes(), "127.0.0.1", 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        served = replace(cfg, api=replace(cfg.api, base_url=url))
        ctx = RunContext(served, dataset=args.dataset)
        configure_logging(cfg.logging.level, cfg.path("logs") / "runs" / f"{ctx.run_id}.jsonl")
        result = Pipeline.standard(default_extractors(ctx)).run(ctx)
    finally:
        server.shutdown()
        server.server_close()
    if not result.ok:
        print(f"ÉCHEC {result.error_type}: {result.error}", file=sys.stderr)
        return 1
    print(f"OK snapshot {result.snapshot_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
