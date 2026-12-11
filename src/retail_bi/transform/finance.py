"""Vectorized line financials on accepted, already-typed sales rows (docs/06 section 6)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from retail_bi.contracts import BASIS_POINTS, MAX_QUANTITY, MAX_UNIT_PRICE_CENTS
from retail_bi.errors import ValidationError
from retail_bi.money import line_cost_cents, net_revenue_cents

REQUIRED = ("quantity", "unit_price_cents", "discount_bp", "unit_cost_cents")
OUTPUT = ("net_revenue_cents", "cost_cents", "gross_profit_cents")


def check_bounds(frame: pd.DataFrame) -> None:
    """Guard the int64 arithmetic. Violations here mean a classification bug: fail loudly."""
    missing = set(REQUIRED) - set(frame.columns)
    if missing:
        raise ValidationError(f"finance input lacks column(s) {sorted(missing)}")
    q, p, bp, c = (frame[col].to_numpy(dtype=np.int64) for col in REQUIRED)
    problems = {
        "quantity outside 1..MAX_QUANTITY": int(((q < 1) | (q > MAX_QUANTITY)).sum()),
        "price outside 0..MAX_UNIT_PRICE_CENTS": int(((p < 0) | (p > MAX_UNIT_PRICE_CENTS)).sum()),
        "discount outside [0, 10000)": int(((bp < 0) | (bp >= BASIS_POINTS)).sum()),
        "negative unit cost": int((c < 0).sum()),
    }
    bad = {k: v for k, v in problems.items() if v}
    if bad:
        raise ValidationError(f"finance bounds violated: {bad}")


def compute_line_financials(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a copy with ``net_revenue_cents``, ``cost_cents`` and ``gross_profit_cents`` (int64)."""
    check_bounds(frame)
    out = frame.copy()
    out["net_revenue_cents"] = net_revenue_cents(
        out["quantity"], out["unit_price_cents"], out["discount_bp"]
    )
    out["cost_cents"] = line_cost_cents(out["quantity"], out["unit_cost_cents"])
    out["gross_profit_cents"] = out["net_revenue_cents"] - out["cost_cents"]
    return out


def financial_identity_holds(frame: pd.DataFrame) -> bool:
    """Line identity ``net - cost == profit`` on every row (a CRITICAL quality check)."""
    lhs = frame["net_revenue_cents"].to_numpy(np.int64) - frame["cost_cents"].to_numpy(np.int64)
    return bool(np.array_equal(lhs, frame["gross_profit_cents"].to_numpy(np.int64)))
