"""Shared pytest fixtures. Builders here turn the hand-made mini fixture into any source format."""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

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
def mini_sales_view(mini_expected: dict[str, Any]) -> pd.DataFrame:
    """Denormalized accepted fact rows of the mini fixture, using the hand-computed money.

    This mirrors what ``WarehouseReader.sales_view()`` will return, so KPI tests can run
    before the warehouse exists.
    """
    sales = pd.read_csv(MINI / "sales.csv", dtype=str, keep_default_na=False)
    sales = sales.apply(lambda col: col.str.strip())
    for col in ("line_id", "order_id", "product_id", "customer_id", "store_id"):
        sales[col] = sales[col].str.upper()
    sales["source_row_number"] = range(1, len(sales) + 1)

    rows = mini_expected["rows"]
    accepted = [int(k) for k, v in rows.items() if v["outcome"] == "accepted"]
    fact = sales[sales["source_row_number"].isin(accepted)].copy()
    fact["net_revenue_cents"] = [rows[str(n)]["net"] for n in fact["source_row_number"]]
    fact["cost_cents"] = [rows[str(n)]["cost"] for n in fact["source_row_number"]]
    fact["gross_profit_cents"] = [rows[str(n)]["profit"] for n in fact["source_row_number"]]
    fact["quantity"] = fact["quantity"].astype("int64")
    fact["date"] = pd.to_datetime(fact["order_date"]).dt.date

    products = pd.read_csv(MINI / "products.csv", dtype=str)
    customers = pd.read_csv(MINI / "customers.csv", dtype=str).rename(
        columns={"city": "customer_city"}
    )
    stores = pd.DataFrame(json.loads((MINI / "stores.json").read_text(encoding="utf-8"))["data"])
    stores = stores.rename(columns={"city": "store_city", "region": "store_region"})
    view = (
        fact.merge(products, on="product_id", how="left", validate="many_to_one")
        .merge(customers, on="customer_id", how="left", validate="many_to_one")
        .merge(stores, on="store_id", how="left", validate="many_to_one")
    )
    return view.reset_index(drop=True)
