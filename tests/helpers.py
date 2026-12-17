"""Small helpers shared by integration and reliability tests."""

from __future__ import annotations

import runpy
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from retail_bi.config import AppConfig
from retail_bi.models import RunContext, RunResult
from retail_bi.pipeline import Pipeline, PipelineState, default_extractors

_SERVE = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts" / "serve_api.py"))


@contextmanager
def stores_api(cfg: AppConfig, dataset: str | None = None) -> Iterator[AppConfig]:
    """Serve the dataset's stores on a free port and yield the config pointing at it."""
    path = cfg.source_dir(dataset) / "stores.json"
    payload = path.read_bytes() if path.is_file() else b"{}"
    server = _SERVE["make_server"](payload, "127.0.0.1", 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}"
        yield replace(cfg, api=replace(cfg.api, base_url=url, backoff_factor=0.0))
    finally:
        server.shutdown()
        server.server_close()


def run_pipeline(cfg: AppConfig, dataset: str | None = None) -> RunResult:
    """One full run with the real four extractors."""
    with stores_api(cfg, dataset) as served:
        ctx = RunContext(served, dataset=dataset)
        return Pipeline.standard(default_extractors(ctx)).run(ctx)


def run_until(cfg: AppConfig, last_stage: str, dataset: str | None = None) -> tuple[RunContext, PipelineState]:
    """Run stages up to and including ``last_stage`` and return the context and in-memory state."""
    with stores_api(cfg, dataset) as served:
        ctx = RunContext(served, dataset=dataset)
        state = PipelineState()
        for stage in Pipeline.standard(default_extractors(ctx)).stages:
            stage.run(ctx, state)
            if stage.name == last_stage:
                break
    return ctx, state
