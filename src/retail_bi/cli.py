"""Command line: ``retail-bi run`` and ``retail-bi status`` (also ``python -m retail_bi``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from retail_bi.config import AppConfig, load_config
from retail_bi.contracts import DATASETS
from retail_bi.errors import ConfigError
from retail_bi.logging_utils import configure_logging
from retail_bi.models import RunContext
from retail_bi.pipeline import Pipeline, default_extractors, dev_extractors
from retail_bi.warehouse.reader import read_manifest


def _load(args: argparse.Namespace) -> AppConfig:
    overrides = {"project": {"dataset": args.dataset}} if getattr(args, "dataset", None) else None
    return load_config(args.config, overrides=overrides)


def cmd_run(args: argparse.Namespace) -> int:
    cfg = _load(args)
    ctx = RunContext(cfg)
    configure_logging(cfg.logging.level, cfg.path("logs") / "runs" / f"{ctx.run_id}.jsonl")
    extractors = dev_extractors(ctx) if args.dev_readers else default_extractors(ctx)
    result = Pipeline.standard(extractors).run(ctx)
    print(json.dumps(result.to_dict(), indent=2, default=str))
    if result.ok:
        print(f"\nOK  snapshot {result.snapshot_id}", file=sys.stderr)
        return 0
    print(f"\nFAILED  {result.error_type}: {result.error}\nThe previously published snapshot is unchanged.",
          file=sys.stderr)
    return 1


def cmd_status(args: argparse.Namespace) -> int:
    cfg = _load(args)
    manifest = read_manifest(cfg.path("warehouse"))
    if manifest is None:
        print("no snapshot published yet")
        return 1
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="retail-bi", description="Atlas Retail BI pipeline")
    parser.add_argument("--config", type=Path, default=None, help="config TOML (default: config/config.toml)")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run the ETL once and publish a snapshot on success")
    run.add_argument("--dataset", choices=DATASETS, help="override project.dataset")
    run.add_argument("--dev-readers", action="store_true",
                     help="temporary: read xlsx/sqlite/stores.json from disk instead of the real extractors")
    run.set_defaults(func=cmd_run)
    status = sub.add_parser("status", help="print the current snapshot manifest")
    status.set_defaults(func=cmd_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        code: int = args.func(args)
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    return code


if __name__ == "__main__":
    raise SystemExit(main())
