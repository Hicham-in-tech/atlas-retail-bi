"""Dimension cleaning (products, customers, stores) and the generated ``dim_date``.

Policy (docs/06 section 4.2): normalize labels, remove exact duplicates, quarantine EVERY version of a
conflicting key, reject unusable records with a ``DimensionReason``. Quarantined keys disappear from the
clean dimension, so sales lines that reference them become UNKNOWN_* rejects.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from retail_bi.contracts import (
    CANONICAL_CATEGORIES,
    CANONICAL_SEGMENTS,
    CUSTOMERS,
    ID_PATTERNS,
    PRODUCTS,
    STORES,
    DimensionReason,
    SourceSchema,
)
from retail_bi.money import parse_cents


@dataclass(frozen=True)
class DimensionResult:
    name: str
    clean: pd.DataFrame
    rejected: pd.DataFrame  # original-normalized fields + reason_code
    raw_rows: int
    duplicate_removed: int

    def stats(self) -> dict[str, int]:
        return {"raw": self.raw_rows, "accepted": len(self.clean), "duplicate_removed": self.duplicate_removed,
                "rejected": len(self.rejected)}


def _strip_all(raw: pd.DataFrame, schema: SourceSchema) -> pd.DataFrame:
    out = raw.loc[:, list(schema.columns)].copy()
    for col in schema.columns:
        out[col] = out[col].astype("string").fillna("").str.strip()
    return out.astype({c: "object" for c in schema.columns})


def _finish(name: str, schema: SourceSchema, norm: pd.DataFrame, raw_rows: int, bad: dict[DimensionReason, np.ndarray],
            id_col: str) -> DimensionResult:
    dup = norm.duplicated(keep="first").to_numpy()
    nondup = ~dup
    key = norm[id_col]
    counts = key[nondup & (key != "").to_numpy()].value_counts()
    conflict = nondup & key.isin(counts[counts > 1].index).to_numpy()

    reason = pd.Series(None, index=norm.index, dtype=object)
    reason = reason.mask(conflict, DimensionReason.KEY_CONFLICT.value)
    for code, mask in bad.items():
        reason = reason.mask(mask & nondup & reason.isna().to_numpy(), code.value)
    rejected_mask = reason.notna().to_numpy() & nondup
    rejected = norm.loc[rejected_mask].copy()
    rejected["reason_code"] = reason[rejected_mask].to_numpy()
    clean = norm.loc[nondup & ~rejected_mask].reset_index(drop=True)
    return DimensionResult(name, clean, rejected.reset_index(drop=True), raw_rows, int(dup.sum()))


def _common_bad(norm: pd.DataFrame, id_col: str, required: tuple[str, ...]) -> dict[DimensionReason, np.ndarray]:
    missing = np.zeros(len(norm), dtype=bool)
    for col in required:
        missing |= (norm[col] == "").to_numpy()
    fmt = (~norm[id_col].str.fullmatch(ID_PATTERNS[id_col].pattern).fillna(False)).to_numpy() & ~missing
    return {DimensionReason.MISSING_REQUIRED: missing, DimensionReason.INVALID_ID_FORMAT: fmt}


def clean_products(raw: pd.DataFrame) -> DimensionResult:
    norm = _strip_all(raw, PRODUCTS)
    norm["product_id"] = norm["product_id"].str.upper()
    canon = norm["category"].str.lower().map({k: v.value for k, v in CANONICAL_CATEGORIES.items()})
    cost, cost_ok = parse_cents(norm["unit_cost_mad"])
    bad = _common_bad(norm, "product_id", ("product_id", "product_name", "category", "unit_cost_mad"))
    bad[DimensionReason.INVALID_CATEGORY] = canon.isna().to_numpy() & (norm["category"] != "").to_numpy()
    bad[DimensionReason.INVALID_COST] = ~cost_ok & (norm["unit_cost_mad"] != "").to_numpy()
    norm["category"] = canon.fillna(norm["category"]).astype(object)
    norm["unit_cost_cents"] = cost
    # identical after normalization => exact duplicate (compare on normalized cents, not the raw text)
    norm["unit_cost_mad"] = [f"{c // 100}.{c % 100:02d}" for c in cost]
    res = _finish("products", PRODUCTS, norm, len(raw), bad, "product_id")
    clean = res.clean.copy()
    clean["unit_cost_cents"] = clean["unit_cost_cents"].astype("int64")
    return DimensionResult(res.name, clean, res.rejected, res.raw_rows, res.duplicate_removed)


def clean_customers(raw: pd.DataFrame) -> DimensionResult:
    norm = _strip_all(raw, CUSTOMERS)
    norm["customer_id"] = norm["customer_id"].str.upper()
    canon = norm["segment"].str.lower().map({k: v.value for k, v in CANONICAL_SEGMENTS.items()})
    bad = _common_bad(norm, "customer_id", ("customer_id", "customer_name", "segment", "city"))
    bad[DimensionReason.INVALID_SEGMENT] = canon.isna().to_numpy() & (norm["segment"] != "").to_numpy()
    norm["segment"] = canon.fillna(norm["segment"]).astype(object)
    norm["city"] = norm["city"].str.title()
    return _finish("customers", CUSTOMERS, norm, len(raw), bad, "customer_id")


def clean_stores(raw: pd.DataFrame) -> DimensionResult:
    norm = _strip_all(raw, STORES)
    norm["store_id"] = norm["store_id"].str.upper()
    bad = _common_bad(norm, "store_id", ("store_id", "store_name", "city", "region"))
    norm["city"] = norm["city"].str.title()
    return _finish("stores", STORES, norm, len(raw), bad, "store_id")


def build_dim_date(start: date, end: date) -> pd.DataFrame:
    """One row per calendar day in ``[start, end]`` (docs/06 section 3, brief section 04)."""
    days = pd.date_range(start, end, freq="D")
    return pd.DataFrame(
        {
            "date_id": (days.year * 10000 + days.month * 100 + days.day).to_numpy(dtype="int64"),
            "date": days.to_numpy(),
            "year": days.year.to_numpy(dtype="int64"),
            "quarter": days.quarter.to_numpy(dtype="int64"),
            "month": days.month.to_numpy(dtype="int64"),
            "day": days.day.to_numpy(dtype="int64"),
            "weekday": np.asarray(days.day_of_week + 1, dtype="int64"),  # ISO: 1 = Monday
            "year_month": days.strftime("%Y-%m").to_numpy(),
            "month_name": days.strftime("%B").to_numpy(),
            "weekday_name": days.strftime("%A").to_numpy(),
            "is_weekend": np.asarray(days.day_of_week >= 5),
        }
    )
