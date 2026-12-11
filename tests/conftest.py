"""Shared pytest fixtures. Builders here turn the hand-made mini fixture into any source format."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from retail_bi.config import AppConfig, load_config
from retail_bi.contracts import DATASETS
from retail_bi.datagen import generate
from retail_bi.demo import build_mini_sales_view

MINI = Path(__file__).parent / "fixtures" / "mini"


@pytest.fixture(scope="session")
def mini_dir() -> Path:
    return MINI


@pytest.fixture(scope="session")
def mini_expected() -> dict[str, Any]:
    return json.loads((MINI / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def small_generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """clean/dirty/corrupt datasets at small scale (4,000 orders), generated once per test session."""
    out = tmp_path_factory.mktemp("small_source")
    generate(2026, out, DATASETS, n_orders=4_000)
    return out


@pytest.fixture(scope="session")
def full_generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The brief-sized datasets (about 60,000 lines), generated once per test session."""
    out = tmp_path_factory.mktemp("full_source")
    generate(2026, out, DATASETS, n_orders=24_000)
    return out


@pytest.fixture
def make_cfg(tmp_path: Path) -> Callable[..., AppConfig]:
    """Build an isolated config: all outputs under ``tmp_path``, sources under ``source``."""

    def build(source: Path, dataset: str = "dirty", **quality: float) -> AppConfig:
        overrides: dict[str, dict[str, Any]] = {
            "project": {"root": str(tmp_path), "dataset": dataset},
            "paths": {"source": str(source)},
        }
        if quality:
            overrides["quality"] = dict(quality)
        return load_config(overrides=overrides, environ={})

    return build


@pytest.fixture
def mini_sources(tmp_path: Path) -> Path:
    """The mini fixture written in the four real source formats (csv, xlsx, sqlite, json)."""
    out = tmp_path / "source" / "mini"
    out.mkdir(parents=True)
    (out / "sales.csv").write_bytes((MINI / "sales.csv").read_bytes())
    products = pd.read_csv(MINI / "products.csv", dtype=str)
    products.to_excel(out / "products.xlsx", sheet_name="products", index=False)
    customers = pd.read_csv(MINI / "customers.csv", dtype=str)
    with closing(sqlite3.connect(out / "customers.sqlite")) as conn:
        customers.to_sql("customers", conn, index=False)
        conn.commit()
    (out / "stores.json").write_bytes((MINI / "stores.json").read_bytes())
    return out


@pytest.fixture
def mini_sales_view() -> pd.DataFrame:
    """Denormalized accepted fact rows of the mini fixture, using the hand-computed money.

    Same shape as the future ``WarehouseReader.sales_view()``, so KPI/OLAP/page tests can run
    before the warehouse exists.
    """
    return build_mini_sales_view(MINI)
