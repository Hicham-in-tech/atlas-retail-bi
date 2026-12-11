"""Write generated tables in their real source formats, and hash them canonically."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path
from typing import Any

import pandas as pd

from retail_bi.contracts import CUSTOMERS, CUSTOMERS_TABLE, PRODUCTS, PRODUCTS_SHEET, STORES


def public_columns(frame: pd.DataFrame, columns: Sequence[str]) -> pd.DataFrame:
    """Keep only contract columns (drops every ``*_internal`` generator helper)."""
    return frame.loc[:, list(columns)].copy()


def canonical_sha256(frame: pd.DataFrame, key: str) -> str:
    """Content hash independent of file format: sorted by ``key``, all values as text, LF."""
    text = frame.astype(str).sort_values(key, kind="stable").to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def products_for_export(products: pd.DataFrame) -> pd.DataFrame:
    out = products.copy()
    out["unit_cost_mad"] = out["unit_cost_cents"] / 100  # numeric cell, like a real ERP export
    return public_columns(out, PRODUCTS.columns)


def write_products_xlsx(products: pd.DataFrame, path: Path) -> None:
    products.to_excel(path, sheet_name=PRODUCTS_SHEET, index=False)


def write_customers_sqlite(customers: pd.DataFrame, path: Path) -> None:
    path.unlink(missing_ok=True)  # the generator recreates its own output from the seed
    with closing(sqlite3.connect(path)) as conn:
        public_columns(customers, CUSTOMERS.columns).to_sql(CUSTOMERS_TABLE, conn, index=False)
        conn.commit()


def write_stores_json(stores: pd.DataFrame, path: Path, meta: dict[str, Any]) -> None:
    records = public_columns(stores, STORES.columns).to_dict(orient="records")
    payload = {"data": records, "meta": {**meta, "count": len(records)}}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
