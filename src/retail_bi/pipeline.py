"""The ETL pipeline: four composable stages (extract, transform, validate, load) and a runner.

Stages share a ``PipelineState`` and are plain objects, so the CLI and the Prefect flow run the exact same
code (docs/02 section 4). Only ``RetailBIError`` subclasses are turned into a failed ``RunResult``.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol

import pandas as pd

from retail_bi.contracts import SOURCE_FILES, Outcome
from retail_bi.errors import CriticalQualityError, RetailBIError, ValidationError
from retail_bi.extract import CsvExtractor, ExcelExtractor, Extractor, HttpExtractor, SqliteExtractor, write_snapshot
from retail_bi.extract.dev_readers import DevExcelExtractor, DevFileStoresExtractor, DevSqliteExtractor
from retail_bi.logging_utils import get_logger, log_context
from retail_bi.models import RunContext, RunResult, StageResult
from retail_bi.quality import QualityReport, Severity, evaluate, write_report
from retail_bi.transform.classify import Classification, build_fact, cancelled_rows, classify_sales, rejected_rows
from retail_bi.transform.dimensions import (
    DimensionResult,
    build_dim_date,
    clean_customers,
    clean_products,
    clean_stores,
)
from retail_bi.transform.normalize import count_changed_rows
from retail_bi.transform.rules import RuleContext
from retail_bi.warehouse.build import build_snapshot
from retail_bi.warehouse.checks import check_snapshot
from retail_bi.warehouse.publish import WriterLock, publish_snapshot, snapshot_path

REQUIRED_SOURCES = frozenset(SOURCE_FILES)
FACT_COLUMNS = ("line_id", "order_id", "date_id", "product_id", "customer_id", "store_id", "quantity",
                "unit_price_cents", "discount_bp", "unit_cost_cents", "net_revenue_cents", "cost_cents",
                "gross_profit_cents")


@dataclass
class PipelineState:
    """Mutable hand-over between stages (frames stay in memory; Parquet is the durable record)."""

    raw: dict[str, pd.DataFrame] = field(default_factory=dict)
    dimensions: dict[str, DimensionResult] = field(default_factory=dict)
    classification: Classification | None = None
    fact: pd.DataFrame | None = None
    tables: dict[str, pd.DataFrame] = field(default_factory=dict)
    report: QualityReport | None = None
    report_path: Path | None = None
    snapshot_id: str | None = None


class Stage(Protocol):
    name: str

    def run(self, ctx: RunContext, state: PipelineState) -> StageResult: ...


def _result(name: str, start: float, rows_in: int | None = None, rows_out: int | None = None,
            **detail: Any) -> StageResult:
    return StageResult(name, "ok", round(time.perf_counter() - start, 3), rows_in, rows_out, detail)


# --- extract -----------------------------------------------------------------------------------------
def default_extractors(ctx: RunContext) -> list[Extractor]:
    """The four real extractors (CSV, Excel, SQLite, HTTP)."""
    src, cfg = ctx.source_dir, ctx.config
    return [CsvExtractor(src / SOURCE_FILES["sales"], cfg.extract.csv_chunksize),
            ExcelExtractor(src / SOURCE_FILES["products"]),
            SqliteExtractor(src / SOURCE_FILES["customers"]),
            HttpExtractor(cfg.api)]


def dev_extractors(ctx: RunContext) -> list[Extractor]:
    """Temporary plain-file readers (see ``extract/dev_readers.py``) for the three non-CSV sources."""
    src, cfg = ctx.source_dir, ctx.config
    return [CsvExtractor(src / SOURCE_FILES["sales"], cfg.extract.csv_chunksize),
            DevExcelExtractor(src / SOURCE_FILES["products"]),
            DevSqliteExtractor(src / SOURCE_FILES["customers"]),
            DevFileStoresExtractor(src / SOURCE_FILES["stores"])]


@dataclass
class ExtractStage:
    extractors: Sequence[Extractor]
    name: str = "extract"

    def run(self, ctx: RunContext, state: PipelineState) -> StageResult:
        start, total = time.perf_counter(), 0
        for extractor in self.extractors:
            result = extractor.extract(ctx)
            write_snapshot(result, ctx)
            state.raw[result.source] = result.frame
            total += result.row_count
        missing = REQUIRED_SOURCES - set(state.raw)
        if missing:
            raise ValidationError(f"sources not extracted: {sorted(missing)}")
        return _result(self.name, start, rows_out=total, rows={k: len(v) for k, v in state.raw.items()})


# --- transform -----------------------------------------------------------------------------------------
@dataclass
class TransformStage:
    name: str = "transform"

    def run(self, ctx: RunContext, state: PipelineState) -> StageResult:
        start, cfg = time.perf_counter(), ctx.config
        products = clean_products(state.raw["products"])
        customers = clean_customers(state.raw["customers"])
        stores = clean_stores(state.raw["stores"])
        state.dimensions = {"dim_product": products, "dim_customer": customers, "dim_store": stores}
        rule_ctx = RuleContext(frozenset(products.clean["product_id"]), frozenset(customers.clean["customer_id"]),
                               frozenset(stores.clean["store_id"]), cfg.project.period_start, cfg.project.period_end)
        cls = classify_sales(state.raw["sales"], rule_ctx)
        fact = build_fact(cls, products.clean)
        state.classification, state.fact = cls, fact
        state.tables = {
            "dim_date": build_dim_date(cfg.project.period_start, cfg.project.period_end),
            "dim_product": products.clean[["product_id", "product_name", "category", "unit_cost_cents"]],
            "dim_customer": customers.clean[["customer_id", "customer_name", "segment", "city"]],
            "dim_store": stores.clean[["store_id", "store_name", "city", "region"]],
            "fact_sales": fact[list(FACT_COLUMNS)],
        }
        return _result(self.name, start, len(state.raw["sales"]), len(fact), **cls.counts())


# --- validate ------------------------------------------------------------------------------------------
@dataclass
class ValidateStage:
    name: str = "validate"

    def run(self, ctx: RunContext, state: PipelineState) -> StageResult:
        start, cfg = time.perf_counter(), ctx.config
        cls, fact = state.classification, state.fact
        if cls is None or fact is None:
            raise ValidationError("validate stage ran before transform")
        raw_sales = state.raw["sales"]
        counts = cls.counts()
        kept = cls.outcome.isin([Outcome.ACCEPTED.value, Outcome.CANCELLED.value]).to_numpy()
        normalized_rows = int((count_changed_rows(raw_sales, cls.normalized).to_numpy() & kept).sum())
        dim_stats = {name: res.stats() for name, res in state.dimensions.items()}
        report = evaluate(
            run_id=ctx.run_id, dataset=ctx.active_dataset, raw_lines=len(raw_sales), counts=counts,
            rejected_by_reason=cls.rejected_by_reason(), normalized_rows=normalized_rows, fact=fact,
            dims={"dim_product": state.tables["dim_product"], "dim_customer": state.tables["dim_customer"],
                  "dim_store": state.tables["dim_store"]},
            dimension_stats=dim_stats, period=(cfg.project.period_start, cfg.project.period_end), cfg=cfg.quality)
        state.report = report

        out = ctx.rejected_dir
        out.mkdir(parents=True, exist_ok=True)
        rejected_rows(raw_sales, cls, ctx.run_id).to_parquet(out / "rejected_sales.parquet", index=False)
        dim_rej = [r.rejected.assign(dimension=name) for name, r in state.dimensions.items() if len(r.rejected)]
        (pd.concat(dim_rej, ignore_index=True) if dim_rej else pd.DataFrame({"dimension": [], "reason_code": []})
         ).astype(str).to_parquet(out / "rejected_dimensions.parquet", index=False)
        state.report_path = write_report(report, out)
        if not report.passed:
            reasons = "; ".join(f"{f.check}: {f.message}" for f in report.critical)
            raise CriticalQualityError(f"quality gate failed ({reasons})")

        proc = ctx.processed_dir
        proc.mkdir(parents=True, exist_ok=True)
        for name, table in state.tables.items():
            table.to_parquet(proc / f"{name}.parquet", index=False)
        cancelled_rows(cls).to_parquet(proc / "cancelled_sales.parquet", index=False)
        warnings = [f.check for f in report.findings if f.severity is Severity.WARNING]
        return _result(self.name, start, len(raw_sales), len(fact), warnings=warnings, status=report.status)


# --- load --------------------------------------------------------------------------------------------------
def _relative(path: Path, base: Path) -> str:
    try:
        return os.path.relpath(path, base).replace("\\", "/")
    except ValueError:  # different drive on Windows
        return str(path)


@dataclass
class LoadStage:
    name: str = "load"

    def run(self, ctx: RunContext, state: PipelineState) -> StageResult:
        start, cfg = time.perf_counter(), ctx.config
        report, fact = state.report, state.fact
        if report is None or fact is None or state.report_path is None:
            raise ValidationError("load stage ran before validate")
        wh = cfg.path("warehouse")
        db = snapshot_path(wh, ctx.run_id)
        published = False
        with WriterLock(wh / ".lock", ctx.run_id, timedelta(hours=cfg.warehouse.stale_lock_hours)):
            try:
                build_snapshot(ctx.processed_dir, db, ctx.run_id, ctx.active_dataset, report.reconciliation,
                               report.financials_cents)
                days = (cfg.project.period_end - cfg.project.period_start).days + 1
                expected = {name: len(table) for name, table in state.tables.items()}
                staged = check_snapshot(db, expected, report.financials_cents, days)
                manifest = {
                    "snapshot_id": ctx.run_id,
                    "db_file": f"versions/{db.name}",
                    "published_at": datetime.now(UTC).isoformat(),
                    "dataset": ctx.active_dataset,
                    "row_counts": staged.row_counts,
                    "totals_cents": staged.totals_cents,
                    "fact_content_sha256": staged.fact_content_sha256,
                    "coverage": staged.coverage,
                    "reconciliation": report.reconciliation,
                    "warnings": [f.check for f in report.findings if f.severity is Severity.WARNING],
                    "quality_report": _relative(state.report_path, wh),
                }
                publish_snapshot(wh, manifest, cfg.warehouse.keep_snapshots)
                published = True
            finally:
                if not published:  # a failed candidate must never linger next to the live snapshot
                    db.unlink(missing_ok=True)
                    db.with_name(db.name + ".wal").unlink(missing_ok=True)
        state.snapshot_id = ctx.run_id
        return _result(self.name, start, len(fact), staged.row_counts["fact_sales"], snapshot_id=ctx.run_id)


# --- runner ----------------------------------------------------------------------------------------------------
def record_run(ctx: RunContext, result: RunResult) -> None:
    """Append the run summary to ``logs/runs.jsonl`` (one JSON object per run)."""
    logs = ctx.config.path("logs")
    logs.mkdir(parents=True, exist_ok=True)
    with (logs / "runs.jsonl").open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(result.to_dict(), ensure_ascii=False, default=str) + "\n")


class Pipeline:
    """Composition of stages; ``run`` never raises for domain errors, it returns a failed ``RunResult``."""

    def __init__(self, stages: Sequence[Stage]) -> None:
        self.stages = list(stages)

    @classmethod
    def standard(cls, extractors: Sequence[Extractor]) -> Pipeline:
        return cls([ExtractStage(extractors), TransformStage(), ValidateStage(), LoadStage()])

    def run(self, ctx: RunContext) -> RunResult:
        log = get_logger("pipeline")
        result = RunResult(ctx.run_id, ctx.active_dataset, "success", ctx.started_at)
        state = PipelineState()
        with log_context(run_id=ctx.run_id):
            log.info("run_started", extra={"dataset": ctx.active_dataset})
            for stage in self.stages:
                t0 = time.perf_counter()
                with log_context(stage=stage.name):
                    try:
                        outcome = stage.run(ctx, state)
                    except RetailBIError as exc:
                        result.stages.append(StageResult(stage.name, "failed", round(time.perf_counter() - t0, 3)))
                        result.status, result.error_type, result.error = "failed", type(exc).__name__, str(exc)
                        log.error("stage_failed", extra={"error_type": type(exc).__name__, "error": str(exc)})
                        break
                    result.stages.append(outcome)
                    log.info("stage_done", extra={"duration_s": outcome.duration_s, "rows_out": outcome.rows_out})
            if state.classification is not None:
                result.counts = {"raw_lines": len(state.raw["sales"]), **state.classification.counts()}
            result.snapshot_id = state.snapshot_id
            result.finished_at = datetime.now(UTC)
            log.info("run_finished", extra={"status": result.status, "snapshot_id": result.snapshot_id})
        record_run(ctx, result)
        return result
