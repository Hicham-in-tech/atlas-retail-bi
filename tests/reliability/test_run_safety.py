"""A failed run must not damage what is published; a repeated run must give identical facts."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest

from retail_bi.config import AppConfig
from retail_bi.warehouse.publish import MANIFEST_NAME
from retail_bi.warehouse.reader import read_manifest
from tests.helpers import run_pipeline

pytestmark = pytest.mark.reliability


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - change detection only


def test_critical_failure_keeps_previous_snapshot(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    good = make_cfg(small_generated, "dirty")
    assert run_pipeline(good).status == "success"
    pointer = good.path("warehouse") / MANIFEST_NAME
    before = _md5(pointer)
    versions = sorted(p.name for p in (good.path("warehouse") / "versions").glob("*.duckdb"))

    bad = make_cfg(small_generated, "corrupt")
    result = run_pipeline(bad)
    assert result.status == "failed"
    assert _md5(pointer) == before  # current.json byte-identical
    assert sorted(p.name for p in (bad.path("warehouse") / "versions").glob("*.duckdb")) == versions  # no stray file


def test_failure_on_empty_warehouse_publishes_nothing(
    small_generated: Path, make_cfg: Callable[..., AppConfig]
) -> None:
    cfg = make_cfg(small_generated, "corrupt")
    assert run_pipeline(cfg).status == "failed"
    assert read_manifest(cfg.path("warehouse")) is None


def test_rerun_is_idempotent(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    assert run_pipeline(cfg).status == "success"
    first = read_manifest(cfg.path("warehouse"))
    assert run_pipeline(cfg).status == "success"
    second = read_manifest(cfg.path("warehouse"))
    assert first is not None and second is not None
    assert first["fact_content_sha256"] == second["fact_content_sha256"]
    assert first["totals_cents"] == second["totals_cents"]
    history = (cfg.path("warehouse") / "publications.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(history) == 2 and all(json.loads(line) for line in history)


def test_retention_keeps_only_three_snapshots(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    for _ in range(5):
        assert run_pipeline(cfg).status == "success"
    assert len(list((cfg.path("warehouse") / "versions").glob("*.duckdb"))) <= 3
