"""Demo sales view built from the hand-checked mini fixture.

Used by the tests, and by the dashboard until a real warehouse snapshot is published, so every
member can run their page from Day 2. The money values come from ``expected.json``.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from retail_bi.contracts import SOURCE_ROW

DEFAULT_MINI_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "mini"
ID_COLUMNS = ("line_id", "order_id", "product_id", "customer_id", "store_id")


def build_mini_sales_view(mini_dir: Path = DEFAULT_MINI_DIR) -> pd.DataFrame:
    """Accepted fact rows of the mini fixture joined to their dimensions (``sales_view`` shape)."""
    expected = json.loads((mini_dir / "expected.json").read_text(encoding="utf-8"))
    rows = expected["rows"]

    sales = pd.read_csv(mini_dir / "sales.csv", dtype=str, keep_default_na=False)
    sales = sales.apply(lambda col: col.str.strip())
    for col in ID_COLUMNS:
        sales[col] = sales[col].str.upper()
    sales[SOURCE_ROW] = range(1, len(sales) + 1)

    accepted = [int(k) for k, v in rows.items() if v["outcome"] == "accepted"]
    fact = sales[sales[SOURCE_ROW].isin(accepted)].copy()
    for target, key in (("net_revenue_cents", "net"), ("cost_cents", "cost"),
                        ("gross_profit_cents", "profit")):
        fact[target] = [int(rows[str(n)][key]) for n in fact[SOURCE_ROW]]
        fact[target] = fact[target].astype("int64")
    fact["quantity"] = fact["quantity"].astype("int64")
    fact["date"] = pd.to_datetime(fact["order_date"])

    products = pd.read_csv(mini_dir / "products.csv", dtype=str)
    customers = pd.read_csv(mini_dir / "customers.csv", dtype=str).rename(
        columns={"city": "customer_city"}
    )
    stores = pd.DataFrame(json.loads((mini_dir / "stores.json").read_text(encoding="utf-8"))["data"])
    stores = stores.rename(columns={"city": "store_city", "region": "store_region"})
    view = (
        fact.merge(products, on="product_id", how="left", validate="many_to_one")
        .merge(customers, on="customer_id", how="left", validate="many_to_one")
        .merge(stores, on="store_id", how="left", validate="many_to_one")
    )
    result: pd.DataFrame = view.drop(columns=["order_date"]).reset_index(drop=True)
    return result
