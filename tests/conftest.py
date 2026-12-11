"""Shared pytest fixtures. Builders here turn the hand-made mini fixture into any source format."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from retail_bi.demo import build_mini_sales_view

MINI = Path(__file__).parent / "fixtures" / "mini"


@pytest.fixture(scope="session")
def mini_dir() -> Path:
    return MINI


@pytest.fixture(scope="session")
def mini_expected() -> dict[str, Any]:
    return json.loads((MINI / "expected.json").read_text(encoding="utf-8"))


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
