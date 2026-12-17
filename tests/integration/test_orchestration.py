"""The Prefect flow runs the same stages and publishes the same snapshot as the CLI."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from prefect.testing.utilities import prefect_test_harness

from retail_bi.config import AppConfig
from retail_bi.errors import RetailBIError, SourceMissingError, TransientSourceError
from retail_bi.orchestration import _retry_only_transient, etl_flow
from retail_bi.warehouse.reader import read_manifest
from tests.helpers import stores_api

pytestmark = [pytest.mark.integration, pytest.mark.slow]


@pytest.fixture(scope="module")
def harness() -> Iterator[None]:
    with prefect_test_harness():
        yield


def _write_config(cfg: AppConfig, tmp_path: Path, api_url: str) -> str:
    path = tmp_path / "config.toml"
    path.write_text(
        f'[project]\nroot = "{cfg.project.root.as_posix()}"\ndataset = "{cfg.project.dataset}"\n'
        f'[paths]\nsource = "{cfg.path("source").as_posix()}"\n'
        f'[api]\nbase_url = "{api_url}"\n',
        encoding="utf-8",
    )
    return str(path)


def test_flow_publishes_a_snapshot(
    harness: None, small_generated: Path, make_cfg: Callable[..., AppConfig], tmp_path: Path
) -> None:
    cfg = make_cfg(small_generated, "dirty")
    with stores_api(cfg) as served:
        summary = etl_flow(_write_config(cfg, tmp_path, served.api.base_url), None)
    assert summary["status"] == "success"
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None and manifest["snapshot_id"] == summary["snapshot_id"]


def test_flow_fails_on_critical_quality_and_keeps_warehouse_empty(
    harness: None, small_generated: Path, make_cfg: Callable[..., AppConfig], tmp_path: Path
) -> None:
    cfg = make_cfg(small_generated, "corrupt")
    with stores_api(cfg) as served, pytest.raises(RetailBIError):
        etl_flow(_write_config(cfg, tmp_path, served.api.base_url), None)
    assert read_manifest(cfg.path("warehouse")) is None


class _State:
    def __init__(self, error: BaseException) -> None:
        self._error = error

    def result(self) -> Any:
        raise self._error


def test_only_transient_errors_are_retried() -> None:
    assert _retry_only_transient(None, None, _State(TransientSourceError("503")))
    assert not _retry_only_transient(None, None, _State(SourceMissingError("no file")))
    assert not _retry_only_transient(None, None, _State(ValueError("bug")))
