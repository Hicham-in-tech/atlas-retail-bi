"""Give every raw sales line exactly ONE outcome with a reason code (docs/06 section 5, ADR-02).

Order: exact duplicate → key conflict → row rules (registry order) → order coherence → cancelled → accepted.
The first failing rule becomes ``reason``; every violated rule is kept in ``all_reasons``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from retail_bi.contracts import ORDER_LEVEL_COLUMNS, REASON_PRECEDENCE, SALES, SOURCE_ROW, Outcome, ReasonCode
from retail_bi.errors import ValidationError
from retail_bi.money import parse_cents, parse_discount_bp
from retail_bi.transform.finance import compute_line_financials
from retail_bi.transform.normalize import normalize_sales
from retail_bi.transform.rules import RULES, RuleContext


@dataclass(frozen=True)
class Classification:
    normalized: pd.DataFrame
    outcome: pd.Series  # Outcome values (str)
    reason: pd.Series  # first failing ReasonCode value, else None
    all_reasons: pd.Series  # '|'-joined ReasonCode values ('' when none)

    def counts(self) -> dict[str, int]:
        vc = self.outcome.value_counts()
        return {o.value: int(vc.get(o.value, 0)) for o in Outcome}

    def rejected_by_reason(self) -> dict[str, int]:
        rej = self.reason[self.outcome == Outcome.REJECTED.value].value_counts()
        return {str(k): int(v) for k, v in rej.items()}


def _append_reason(all_reasons: pd.Series, mask: np.ndarray, code: ReasonCode) -> pd.Series:
    if mask.any():
        all_reasons = all_reasons.copy()
        all_reasons.loc[mask] = [(a + "|" if a else "") + code.value for a in all_reasons[mask]]
    return all_reasons


def classify_sales(raw: pd.DataFrame, ctx: RuleContext) -> Classification:
    norm = normalize_sales(raw)
    n = len(norm)
    dup = norm.duplicated(subset=list(SALES.columns), keep="first").to_numpy()
    nondup = ~dup

    ids = norm["line_id"]
    counts = ids[nondup & (ids != "").to_numpy()].value_counts()
    conflict = nondup & ids.isin(counts[counts > 1].index).to_numpy()

    masks: dict[ReasonCode, np.ndarray] = {ReasonCode.KEY_CONFLICT: conflict}
    for code, fn in RULES.items():
        masks[code] = fn(norm, ctx) & nondup & ~conflict  # conflicts are decided by step 2

    first = pd.Series(None, index=norm.index, dtype=object)
    allr = pd.Series("", index=norm.index, dtype=object)
    for code in REASON_PRECEDENCE:
        if code in (ReasonCode.EXACT_DUPLICATE, ReasonCode.ORDER_INCOHERENT):
            continue
        mask = masks[code]
        first = first.mask(mask & first.isna().to_numpy(), code.value)
        allr = _append_reason(allr, mask, code)

    survivors = (first.isna().to_numpy()) & nondup
    sub = norm.loc[survivors]
    spread = sub.groupby("order_id")[list(ORDER_LEVEL_COLUMNS)].nunique().max(axis=1)
    bad_orders = spread[spread > 1].index
    incoherent = survivors & norm["order_id"].isin(bad_orders).to_numpy()
    first = first.mask(incoherent, ReasonCode.ORDER_INCOHERENT.value)
    allr = _append_reason(allr, incoherent, ReasonCode.ORDER_INCOHERENT)

    first = first.mask(dup, ReasonCode.EXACT_DUPLICATE.value)
    allr = allr.mask(dup, ReasonCode.EXACT_DUPLICATE.value)

    outcome = pd.Series(
        np.select(
            [dup, first.notna().to_numpy(), (norm["status"] == "cancelled").to_numpy()],
            [Outcome.DUPLICATE_REMOVED.value, Outcome.REJECTED.value, Outcome.CANCELLED.value],
            default=Outcome.ACCEPTED.value,
        ),
        index=norm.index,
        dtype=object,
    )
    if len(outcome) != n:  # pragma: no cover - defensive
        raise ValidationError("classification lost rows")
    return Classification(norm, outcome, first, allr)


def rejected_rows(raw: pd.DataFrame, cls: Classification, run_id: str) -> pd.DataFrame:
    """Original (un-normalized) fields of every rejected line with its reason codes."""
    mask = (cls.outcome == Outcome.REJECTED.value).to_numpy()
    out = raw.loc[mask].copy()
    out["reason_code"] = cls.reason[mask].to_numpy()
    out["all_reasons"] = cls.all_reasons[mask].to_numpy()
    out["run_id"] = run_id
    return out.reset_index(drop=True)


def cancelled_rows(cls: Classification) -> pd.DataFrame:
    """Valid cancelled lines: reported, never part of the fact table."""
    return cls.normalized.loc[(cls.outcome == Outcome.CANCELLED.value).to_numpy()].reset_index(drop=True)


def build_fact(cls: Classification, products: pd.DataFrame) -> pd.DataFrame:
    """Typed accepted lines + transaction-time unit cost + exact line financials (int64 centimes)."""
    acc = cls.normalized.loc[(cls.outcome == Outcome.ACCEPTED.value).to_numpy()].copy()
    price, price_ok = parse_cents(acc["unit_price_mad"])
    bp, bp_ok = parse_discount_bp(acc["discount_rate"])
    if not (price_ok.all() and bp_ok.all()):
        raise ValidationError("an accepted line failed to parse: rules and parsers disagree")
    dates = pd.to_datetime(acc["order_date"], format="%Y-%m-%d")
    fact = pd.DataFrame(
        {
            "line_id": acc["line_id"].to_numpy(),
            "order_id": acc["order_id"].to_numpy(),
            "date": dates.to_numpy(),
            "date_id": (dates.dt.year * 10000 + dates.dt.month * 100 + dates.dt.day).to_numpy(dtype="int64"),
            "product_id": acc["product_id"].to_numpy(),
            "customer_id": acc["customer_id"].to_numpy(),
            "store_id": acc["store_id"].to_numpy(),
            "quantity": acc["quantity"].astype("int64").to_numpy(),
            "unit_price_cents": price,
            "discount_bp": bp,
            SOURCE_ROW: acc[SOURCE_ROW].to_numpy() if SOURCE_ROW in acc else np.arange(len(acc)),
        }
    )
    costs = products[["product_id", "unit_cost_cents"]]
    fact = fact.merge(costs, on="product_id", how="left", validate="many_to_one")
    if fact["unit_cost_cents"].isna().any():
        raise ValidationError("accepted line references a product without a cost (orphan)")
    fact["unit_cost_cents"] = fact["unit_cost_cents"].astype("int64")
    fact = compute_line_financials(fact)
    return fact.sort_values("line_id", kind="stable").reset_index(drop=True)
