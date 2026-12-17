"""Inject documented anomalies into a clean sales frame and record the expected outcome of EVERY row.

The oracle is independent of the pipeline: outcomes are known by construction at injection time
(each corrupted row carries exactly one anomaly), and money is computed row by row with ``Decimal``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from retail_bi.contracts import Outcome, ReasonCode
from retail_bi.datagen import scenario as sc
from retail_bi.money import line_net_cents_reference

FULL_SCALE_LINES = 50_000  # at or above this size the counts below are used as written

#: code -> (kind, base count). "rows" = corrupt existing rows; "append" = add rows; "orders" = whole orders.
DIRTY_PLAN: dict[str, tuple[str, int]] = {
    "A01_EXACT_DUPLICATE": ("append", 300),
    "A02_KEY_CONFLICT": ("append", 100),
    "A03_MISSING_DATE": ("rows", 150),
    "A04_INVALID_DATE": ("rows", 50),
    "A05_DATE_OUT_OF_RANGE": ("rows", 30),
    "A06_INVALID_QUANTITY": ("rows", 200),
    "A07_INVALID_PRICE": ("rows", 50),
    "A08_INVALID_DISCOUNT": ("rows", 150),
    "A09_INVALID_STATUS": ("rows", 40),
    "A10_UNKNOWN_PRODUCT": ("rows", 100),
    "A11_UNKNOWN_CUSTOMER": ("rows", 100),
    "A12_UNKNOWN_STORE": ("rows", 50),
    "A13_ORDER_INCOHERENT": ("orders", 40),
    "N01_FORMAT_NOISE": ("rows", 500),
}
CORRUPT_EXTRA_QUANTITY_SHARE = 0.15

_BAD_VALUES: dict[str, tuple[str, tuple[str, ...], ReasonCode]] = {
    "A03_MISSING_DATE": ("order_date", ("",), ReasonCode.MISSING_DATE),
    "A04_INVALID_DATE": ("order_date", ("2025-02-30", "31/12/2025", "n/a"), ReasonCode.INVALID_DATE),
    "A05_DATE_OUT_OF_RANGE": ("order_date", ("2024-12-31", "2027-01-15"), ReasonCode.DATE_OUT_OF_RANGE),
    "A06_INVALID_QUANTITY": ("quantity", ("0", "-2", "2.5", "two"), ReasonCode.INVALID_QUANTITY),
    "A07_INVALID_PRICE": ("unit_price_mad", ("-5.00", ""), ReasonCode.INVALID_PRICE),
    "A08_INVALID_DISCOUNT": ("discount_rate", ("-0.10", "1.50", "0.125", "abc"), ReasonCode.INVALID_DISCOUNT),
    "A09_INVALID_STATUS": ("status", ("shipped", ""), ReasonCode.INVALID_STATUS),
    "A10_UNKNOWN_PRODUCT": ("product_id", ("P999",), ReasonCode.UNKNOWN_PRODUCT),
    "A11_UNKNOWN_CUSTOMER": ("customer_id", ("C9999",), ReasonCode.UNKNOWN_CUSTOMER),
    "A12_UNKNOWN_STORE": ("store_id", ("S99",), ReasonCode.UNKNOWN_STORE),
}
_DESCRIPTIONS = {
    "A01_EXACT_DUPLICATE": "exact copy of a clean row appended",
    "A02_KEY_CONFLICT": "row reusing an existing line_id with a different quantity (both versions rejected)",
    "A03_MISSING_DATE": "blank order_date",
    "A04_INVALID_DATE": "impossible or non-ISO date",
    "A05_DATE_OUT_OF_RANGE": "date outside 2025-01-01..2026-11-30",
    "A06_INVALID_QUANTITY": "quantity 0, negative, decimal or text",
    "A07_INVALID_PRICE": "negative or blank price",
    "A08_INVALID_DISCOUNT": "discount outside [0,1), more than 2 decimals, or text",
    "A09_INVALID_STATUS": "status other than completed/cancelled, or blank",
    "A10_UNKNOWN_PRODUCT": "product_id absent from products",
    "A11_UNKNOWN_CUSTOMER": "customer_id absent from customers",
    "A12_UNKNOWN_STORE": "store_id absent from stores",
    "A13_ORDER_INCOHERENT": "one line of a multi-line order has a different valid store; all lines rejected",
    "N01_FORMAT_NOISE": "padded / lower-case ids and status variants; normalized and ACCEPTED",
}
_ID_COLS = ("line_id", "order_id", "product_id", "customer_id", "store_id")


@dataclass(frozen=True)
class Injection:
    frame: pd.DataFrame  # dirty sales source, all strings, 1 row per CSV row
    expected: pd.DataFrame  # source_row_number, line_id, outcome, reason, net/cost/profit cents
    manifest: dict[str, Any]


def scaled_plan(n_lines: int, extra: dict[str, int] | None = None) -> dict[str, tuple[str, int]]:
    scale = min(1.0, n_lines / FULL_SCALE_LINES)
    plan = {k: (kind, max(2, round(n * scale))) for k, (kind, n) in DIRTY_PLAN.items()}
    for key, add in (extra or {}).items():
        kind, n = plan[key]
        plan[key] = (kind, n + add)
    return plan


def _reference_money(row_idx: np.ndarray, lines: pd.DataFrame, cost_by_product: dict[str, int]) -> pd.DataFrame:
    """Row-by-row ``Decimal`` money for the given row positions (the independent oracle)."""
    rows = lines.iloc[row_idx]
    net = [
        line_net_cents_reference(int(q), int(p), int(d) * 100)
        for q, p, d in zip(rows["quantity"], rows["unit_price_cents"], rows["discount_pct"], strict=True)
    ]
    cost = [int(q) * cost_by_product[str(pid)] for q, pid in zip(rows["quantity"], rows["product_id"], strict=True)]
    return pd.DataFrame({"net": net, "cost": cost, "profit": [n - c for n, c in zip(net, cost, strict=True)]},
                        index=row_idx)


def _noise(rng: np.random.Generator, frame: pd.DataFrame, idx: np.ndarray) -> None:
    for i in idx:
        variant = int(rng.integers(0, 4))
        if variant == 0:  # padded ids
            for col in _ID_COLS:
                frame.at[i, col] = f" {frame.at[i, col]!s} "
        elif variant == 1:  # lower-case ids
            for col in ("product_id", "customer_id", "store_id"):
                frame.at[i, col] = str(frame.at[i, col]).lower()
        elif variant == 2:  # status case / padding
            frame.at[i, "status"] = f" {str(frame.at[i, 'status']).capitalize()} "
        else:
            frame.at[i, "status"] = str(frame.at[i, "status"]).upper()
            frame.at[i, "line_id"] = str(frame.at[i, "line_id"]).lower()


def inject(
    rng: np.random.Generator,
    source: pd.DataFrame,
    lines: pd.DataFrame,
    products: pd.DataFrame,
    plan: dict[str, tuple[str, int]],
    dataset: str,
) -> Injection:
    """Corrupt ``source`` according to ``plan``; ``lines`` holds the clean numeric values (same index)."""
    n = len(source)
    frame = source.copy().reset_index(drop=True)
    lines = lines.reset_index(drop=True)
    cost_by_product = dict(zip(products["product_id"], products["unit_cost_cents"].astype(int), strict=True))

    outcome = np.where(frame["status"] == "completed", Outcome.ACCEPTED.value, Outcome.CANCELLED.value).astype(object)
    reason = np.full(n, None, dtype=object)
    used = np.zeros(n, dtype=bool)
    counts: dict[str, dict[str, int]] = {}

    # --- A13: whole multi-line orders (chosen first, from orders whose lines are all unused) -----
    sizes = frame.groupby("order_id").size()
    multi = sizes[sizes >= 2].index.to_numpy()
    k13 = plan["A13_ORDER_INCOHERENT"][1]
    store_ids = [s.store_id for s in sc.STORES]
    a13_rows = 0
    for order_id in rng.choice(multi, size=min(k13, len(multi)), replace=False):
        pos = np.flatnonzero((frame["order_id"] == order_id).to_numpy())
        first = pos[0]
        current = store_ids.index(str(frame.at[first, "store_id"]))
        frame.at[first, "store_id"] = store_ids[(current + 1) % len(store_ids)]
        outcome[pos] = Outcome.REJECTED.value
        reason[pos] = ReasonCode.ORDER_INCOHERENT.value
        used[pos] = True
        a13_rows += len(pos)
    counts["A13_ORDER_INCOHERENT"] = {"orders": min(k13, len(multi)), "rows": a13_rows}

    pool = rng.permutation(np.flatnonzero(~used))
    cursor = 0

    def take(count: int) -> np.ndarray:
        nonlocal cursor
        picked = pool[cursor: cursor + count]
        cursor += count
        if len(picked) < count:
            raise ValueError("not enough clean rows left to inject the requested anomalies")
        return picked

    # --- in-place single-row anomalies ---------------------------------------------------------
    for code, (column, values, code_reason) in _BAD_VALUES.items():
        idx = take(plan[code][1])
        frame.loc[idx, column] = rng.choice(np.array(values, dtype=object), size=len(idx))
        outcome[idx] = Outcome.REJECTED.value
        reason[idx] = code_reason.value
        counts[code] = {"rows": len(idx)}

    # --- format noise: accepted after normalization ----------------------------------------------
    noise_idx = take(plan["N01_FORMAT_NOISE"][1])
    _noise(rng, frame, noise_idx)
    counts["N01_FORMAT_NOISE"] = {"rows": len(noise_idx)}

    # --- key conflicts: original AND the conflicting copy are rejected --------------------------
    conflict_src = take(plan["A02_KEY_CONFLICT"][1])
    conflict_rows = frame.iloc[conflict_src].copy()
    conflict_rows["quantity"] = (conflict_rows["quantity"].astype(int) + 1).astype(str)
    outcome[conflict_src] = Outcome.REJECTED.value
    reason[conflict_src] = ReasonCode.KEY_CONFLICT.value
    counts["A02_KEY_CONFLICT"] = {"rows_appended": len(conflict_rows), "rows_rejected": 2 * len(conflict_rows)}

    # --- exact duplicates: appended copies of untouched rows -------------------------------------
    dup_src = take(plan["A01_EXACT_DUPLICATE"][1])
    dup_rows = frame.iloc[dup_src].copy()
    counts["A01_EXACT_DUPLICATE"] = {"rows_appended": len(dup_rows)}

    full = pd.concat([frame, conflict_rows, dup_rows], ignore_index=True)
    full_outcome = np.concatenate([
        outcome,
        np.full(len(conflict_rows), Outcome.REJECTED.value, dtype=object),
        np.full(len(dup_rows), Outcome.DUPLICATE_REMOVED.value, dtype=object),
    ])
    full_reason = np.concatenate([
        reason,
        np.full(len(conflict_rows), ReasonCode.KEY_CONFLICT.value, dtype=object),
        np.full(len(dup_rows), ReasonCode.EXACT_DUPLICATE.value, dtype=object),
    ])

    expected = pd.DataFrame({
        "source_row_number": np.arange(1, len(full) + 1),
        "line_id": full["line_id"].str.strip().str.upper(),
        "outcome": full_outcome,
        "reason": full_reason,
    })
    accepted_idx = np.flatnonzero(full_outcome[:n] == Outcome.ACCEPTED.value)  # only original rows can be accepted
    money = _reference_money(accepted_idx, lines, cost_by_product)
    for col in ("net", "cost", "profit"):
        expected[col] = pd.array([pd.NA] * len(expected), dtype="Int64")
        expected.loc[money.index, col] = money[col].to_numpy()

    summary = summarize(expected)
    manifest = {
        "dataset": dataset,
        "clean_lines": n,
        "raw_lines": len(full),
        "anomalies": {
            code: {"kind": plan[code][0], "description": _DESCRIPTIONS[code], "expected": counts[code]}
            for code in plan
        },
        "expected": summary,
    }
    return Injection(full, expected, manifest)


def summarize(expected: pd.DataFrame) -> dict[str, Any]:
    """Aggregate an expected-row table into the reconciliation, reasons and financial totals."""
    outcomes = expected["outcome"].value_counts()
    rejected = expected[expected["outcome"] == Outcome.REJECTED.value]["reason"].value_counts()
    acc = expected[expected["outcome"] == Outcome.ACCEPTED.value]
    return {
        "reconciliation": {
            "raw_lines": len(expected),
            "accepted": int(outcomes.get(Outcome.ACCEPTED.value, 0)),
            "cancelled": int(outcomes.get(Outcome.CANCELLED.value, 0)),
            "duplicate_removed": int(outcomes.get(Outcome.DUPLICATE_REMOVED.value, 0)),
            "rejected": int(outcomes.get(Outcome.REJECTED.value, 0)),
        },
        "rejected_by_reason": {str(k): int(v) for k, v in rejected.items()},
        "financials_cents": {
            "net_revenue": int(acc["net"].astype("int64").sum()),
            "cost": int(acc["cost"].astype("int64").sum()),
            "gross_profit": int(acc["profit"].astype("int64").sum()),
        },
    }


def clean_expected(lines: pd.DataFrame, products: pd.DataFrame, source: pd.DataFrame) -> pd.DataFrame:
    """Expected outcomes of the clean dataset: every row accepted or cancelled."""
    cost_by_product = dict(zip(products["product_id"], products["unit_cost_cents"].astype(int), strict=True))
    n = len(source)
    outcome = np.where(source["status"] == "completed", Outcome.ACCEPTED.value, Outcome.CANCELLED.value)
    expected = pd.DataFrame({
        "source_row_number": np.arange(1, n + 1),
        "line_id": source["line_id"].to_numpy(),
        "outcome": outcome,
        "reason": pd.Series([None] * n, dtype=object),
    })
    accepted_idx = np.flatnonzero(outcome == Outcome.ACCEPTED.value)
    money = _reference_money(accepted_idx, lines.reset_index(drop=True), cost_by_product)
    for col in ("net", "cost", "profit"):
        expected[col] = pd.array([pd.NA] * n, dtype="Int64")
        expected.loc[money.index, col] = money[col].to_numpy()
    return expected


def dimension_noise(
    rng: np.random.Generator, products: pd.DataFrame, customers: pd.DataFrame, stores: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Mild dimension anomalies (docs/06 section 4.2): label noise + one exact duplicate each for products/customers."""
    p, c, s = products.copy(), customers.copy(), stores.copy()
    p["category"] = p["category"].astype(object)
    c["segment"] = c["segment"].astype(object)
    pi = rng.choice(len(p), size=15, replace=False)
    p.loc[p.index[pi], "category"] = [
        str(v).upper() if j % 2 else f" {str(v).lower()} " for j, v in enumerate(p.iloc[pi]["category"])
    ]
    ci = rng.choice(len(c), size=20, replace=False)
    c.loc[c.index[ci], "segment"] = [
        str(v).lower() if j % 2 else f" {str(v).upper()}" for j, v in enumerate(c.iloc[ci]["segment"])
    ]
    s.at[s.index[0], "city"] = str(s.iloc[0]["city"]).lower()
    s.at[s.index[1], "region"] = f" {s.iloc[1]['region']} "
    p = pd.concat([p, p.iloc[[int(rng.integers(0, len(p)))]]], ignore_index=True)
    c = pd.concat([c, c.iloc[[int(rng.integers(0, len(c)))]]], ignore_index=True)
    manifest = {
        "products": {"label_noise": 15, "exact_duplicates": 1},
        "customers": {"label_noise": 20, "exact_duplicates": 1},
        "stores": {"label_noise": 2},
    }
    return p, c, s, manifest
