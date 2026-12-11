"""Prefect 3 orchestration: the same four stages as the CLI, as a scheduled flow.

* Retries apply to ``extract`` only and only for ``TransientSourceError`` (a flaky HTTP source);
  a data problem (quality gate, schema) is never retried, it fails the run and keeps the old snapshot.
* Overlap protection is the single-writer file lock in ``warehouse.publish`` (works with or without
  a Prefect server); the ``warehouse-writer`` tag lets a server add a concurrency limit of 1.
* A schedule only fires while ``serve`` is running.

    python -m retail_bi.orchestration run             # one run through Prefect
    python -m retail_bi.orchestration serve           # long-lived process with the daily cron
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from prefect import flow, get_run_logger, task
from prefect.schedules import Cron

from retail_bi.config import AppConfig, load_config
from retail_bi.errors import RetailBIError, TransientSourceError
from retail_bi.logging_utils import configure_logging
from retail_bi.models import RunContext, RunResult, StageResult
from retail_bi.pipeline import (
    ExtractStage,
    LoadStage,
    PipelineState,
    Stage,
    TransformStage,
    ValidateStage,
    default_extractors,
    dev_extractors,
    record_run,
)

WRITER_TAG = "warehouse-writer"
FLOW_NAME = "atlas-retail-etl"


def _retry_only_transient(task_: Any, task_run: Any, state: Any) -> bool:
    """Retry a failed task only when the failure was a transient source error."""
    try:
        state.result()
    except TransientSourceError:
        return True
    except Exception:  # noqa: BLE001 - anything else is a real failure: do not retry
        return False
    return False


def _run_stage(stage: Stage, ctx: RunContext, state: PipelineState) -> StageResult:
    t0 = time.perf_counter()
    outcome = stage.run(ctx, state)
    get_run_logger().info("%s done in %.2fs (%s rows)", stage.name, time.perf_counter() - t0, outcome.rows_out)
    return outcome


@task(name="extract", retries=2, retry_delay_seconds=[5, 30], retry_condition_fn=_retry_only_transient)
def extract_task(stage: Stage, ctx: RunContext, state: PipelineState) -> StageResult:
    return _run_stage(stage, ctx, state)


@task(name="transform")
def transform_task(stage: Stage, ctx: RunContext, state: PipelineState) -> StageResult:
    return _run_stage(stage, ctx, state)


@task(name="validate")
def validate_task(stage: Stage, ctx: RunContext, state: PipelineState) -> StageResult:
    return _run_stage(stage, ctx, state)


@task(name="load", tags=[WRITER_TAG])
def load_task(stage: Stage, ctx: RunContext, state: PipelineState) -> StageResult:
    return _run_stage(stage, ctx, state)


@flow(name=FLOW_NAME, log_prints=True)
def etl_flow(config_path: str | None = None, dataset: str | None = None, dev_readers: bool = False) -> dict[str, Any]:
    """One ETL run. Returns the run summary; raises when a stage fails so Prefect shows the run as Failed."""
    cfg = _config(config_path, dataset)
    ctx = RunContext(cfg)
    configure_logging(cfg.logging.level, cfg.path("logs") / "runs" / f"{ctx.run_id}.jsonl")
    extractors = dev_extractors(ctx) if dev_readers else default_extractors(ctx)
    stages: Sequence[tuple[Any, Stage]] = (
        (extract_task, ExtractStage(extractors)), (transform_task, TransformStage()),
        (validate_task, ValidateStage()), (load_task, LoadStage()),
    )
    state = PipelineState()
    result = RunResult(ctx.run_id, ctx.active_dataset, "success", ctx.started_at)
    try:
        for prefect_task, stage in stages:
            result.stages.append(prefect_task(stage, ctx, state))
    except RetailBIError as exc:
        result.status, result.error_type, result.error = "failed", type(exc).__name__, str(exc)
    finally:
        if state.classification is not None:
            result.counts = {"raw_lines": len(state.raw["sales"]), **state.classification.counts()}
        result.snapshot_id = state.snapshot_id
        result.finished_at = datetime.now(UTC)
        record_run(ctx, result)
    if not result.ok:
        raise RetailBIError(f"{result.error_type}: {result.error}")
    return result.to_dict()


def _config(config_path: str | None, dataset: str | None) -> AppConfig:
    overrides = {"project": {"dataset": dataset}} if dataset else None
    return load_config(Path(config_path) if config_path else None, overrides=overrides)


def serve(config_path: str | None = None, dev_readers: bool = False) -> None:
    """Long-lived process: registers the flow with the daily cron from ``[schedule]`` and runs it on time."""
    cfg = _config(config_path, None)
    schedule = Cron(cfg.schedule.cron, timezone=cfg.schedule.timezone)
    etl_flow.serve(
        name="atlas-daily", schedules=[schedule], tags=[WRITER_TAG],
        parameters={"config_path": config_path, "dev_readers": dev_readers},
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="retail_bi.orchestration")
    parser.add_argument("--config", default=None)
    parser.add_argument("--dev-readers", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="one run through Prefect")
    run.add_argument("--dataset", default=None)
    sub.add_parser("serve", help="serve the flow with its daily schedule")
    args = parser.parse_args(argv)
    if args.command == "serve":
        serve(args.config, args.dev_readers)
        return 0
    try:
        etl_flow(args.config, args.dataset, args.dev_readers)
    except RetailBIError as exc:
        print(f"FAILED  {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
