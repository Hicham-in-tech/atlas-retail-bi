"""Text normalization applied before any rule: whitespace, identifier case, status case (ADR-06)."""

from __future__ import annotations

import pandas as pd

from retail_bi.contracts import SALES, SOURCE_ROW

ID_COLUMNS = ("line_id", "order_id", "product_id", "customer_id", "store_id")


def normalize_sales(raw: pd.DataFrame) -> pd.DataFrame:
    """Strip every text column, upper-case ids, lower-case status. Keeps ``source_row_number``.

    Values stay strings: typing happens only for rows that pass the rules.
    """
    cols = [*SALES.columns, SOURCE_ROW] if SOURCE_ROW in raw.columns else list(SALES.columns)
    out = raw.loc[:, cols].copy()
    for col in SALES.columns:
        out[col] = out[col].astype("string").fillna("").str.strip()
    for col in ID_COLUMNS:
        out[col] = out[col].str.upper()
    out["status"] = out["status"].str.lower()
    return out.astype({c: "object" for c in SALES.columns})


def count_changed_rows(raw: pd.DataFrame, normalized: pd.DataFrame) -> pd.Series:
    """Boolean mask of rows where normalization altered at least one value (format noise)."""
    changed = pd.Series(False, index=raw.index)
    for col in SALES.columns:
        changed |= raw[col].astype("string").fillna("") != normalized[col].astype("string")
    return changed
