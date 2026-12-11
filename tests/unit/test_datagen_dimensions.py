from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

from retail_bi import contracts
from retail_bi.datagen import dimensions, generate


def test_dimension_sizes_and_ids() -> None:
    rng = np.random.default_rng(2026)
    stores = dimensions.generate_stores()
    products = dimensions.generate_products(rng)
    customers = dimensions.generate_customers(rng)
    assert (len(stores), len(products), len(customers)) == (8, 100, 1000)
    for frame, col in ((stores, "store_id"), (products, "product_id"), (customers, "customer_id")):
        assert frame[col].is_unique
        assert frame[col].str.match(contracts.ID_PATTERNS[col].pattern).all()
    assert set(products["category"]) == {c.value for c in contracts.Category}
    assert set(customers["segment"]) <= {s.value for s in contracts.Segment}
    assert set(stores["city"]) == {"Agadir", "Casablanca", "Marrakech", "Rabat"}
    assert abs(stores["weight"].sum() - 1.0) < 1e-9


def test_planted_margin_patterns() -> None:
    products = dimensions.generate_products(np.random.default_rng(2026))
    flags = products.set_index("product_name")["margin_flag_internal"]
    assert (flags == "loss").sum() == 2 and (flags == "low_margin").sum() == 3
    loss = products[products["margin_flag_internal"] == "loss"]
    assert (loss["unit_cost_cents"] > loss["list_price_cents_internal"]).all()
    assert (products["unit_cost_cents"] >= 0).all()


def test_generate_is_deterministic_and_writes_sources(tmp_path: Path) -> None:
    m1 = generate(2026, tmp_path / "a", ["clean"])
    m2 = generate(2026, tmp_path / "b", ["clean"])
    m3 = generate(7, tmp_path / "c", ["clean"])
    assert m1["clean"]["sha256"] == m2["clean"]["sha256"]
    assert m1["clean"]["sha256"]["customers"] != m3["clean"]["sha256"]["customers"]

    folder = tmp_path / "a" / "clean"
    products = pd.read_excel(folder / "products.xlsx", sheet_name="products", dtype=str)
    assert list(products.columns) == list(contracts.PRODUCTS.columns)
    assert products["unit_cost_mad"].str.match(r"^\d+(\.\d{1,2})?$").all()
    with closing(sqlite3.connect(folder / "customers.sqlite")) as conn:
        customers = pd.read_sql_query("SELECT * FROM customers", conn)
    assert list(customers.columns) == list(contracts.CUSTOMERS.columns)
    stores = json.loads((folder / "stores.json").read_text(encoding="utf-8"))
    assert stores["meta"]["count"] == 8 and len(stores["data"]) == 8
    assert json.loads((folder / "_manifest.json").read_text(encoding="utf-8"))["seed"] == 2026
