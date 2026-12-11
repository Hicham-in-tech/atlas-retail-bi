"""Small helpers shared by integration and reliability tests."""

from __future__ import annotations

from retail_bi.config import AppConfig
from retail_bi.models import RunContext, RunResult
from retail_bi.pipeline import Pipeline, PipelineState, dev_extractors


def run_pipeline(cfg: AppConfig, dataset: str | None = None) -> RunResult:
    """One full run with the dev readers (the real Excel/SQLite/HTTP extractors belong to teammates)."""
    ctx = RunContext(cfg, dataset=dataset)
    return Pipeline.standard(dev_extractors(ctx)).run(ctx)


def run_until(cfg: AppConfig, last_stage: str, dataset: str | None = None) -> tuple[RunContext, PipelineState]:
    """Run stages up to and including ``last_stage`` and return the context and in-memory state."""
    ctx = RunContext(cfg, dataset=dataset)
    state = PipelineState()
    for stage in Pipeline.standard(dev_extractors(ctx)).stages:
        stage.run(ctx, state)
        if stage.name == last_stage:
            break
    return ctx, state
