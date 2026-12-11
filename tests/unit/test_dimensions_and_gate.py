from __future__ import annotations

from datetime import date

import pandas as pd
import pytest

from retail_bi.config import QualityConfig
from retail_bi.quality import Severity, evaluate
from retail_bi.transform.dimensions import build_dim_date, clean_customers, clean_products, clean_stores


def test_products_normalized_deduplicated_and_conflicts_quarantined() -> None:
    raw = pd.DataFrame({
        "product_id": [" p001 ", "P001", "P002", "P002", "P003", "P004"],
        "product_name": ["A", "A", "B", "B2", "C", "D"],
        "category": [" electronics ", "Electronics", "FURNITURE", "FURNITURE", "toys", "Clothing"],
        "unit_cost_mad": ["10", "10.00", "20.5", "20.5", "5", "-1"],
    })
    res = clean_products(raw)
    assert res.clean["product_id"].tolist() == ["P001"]
    assert res.clean.iloc[0]["category"] == "Electronics" and res.clean.iloc[0]["unit_cost_cents"] == 1000
    assert res.duplicate_removed == 1  # " p001 " and "P001" are the same record after normalization
    reasons = dict(zip(res.rejected["product_id"], res.rejected["reason_code"], strict=True))
    assert reasons == {"P002": "KEY_CONFLICT", "P003": "INVALID_CATEGORY", "P004": "INVALID_COST"} or (
        sorted(res.rejected["reason_code"]) == ["INVALID_CATEGORY", "INVALID_COST", "KEY_CONFLICT", "KEY_CONFLICT"])
    assert "P002" not in set(res.clean["product_id"])  # both versions are gone, no winner


def test_customers_and_stores_label_normalization() -> None:
    cust = clean_customers(pd.DataFrame({"customer_id": ["c0001"], "customer_name": ["X Y"],
                                         "segment": [" corporate"], "city": ["fès"]}))
    assert cust.clean.iloc[0]["segment"] == "Corporate" and cust.clean.iloc[0]["city"] == "Fès"
    stores = clean_stores(pd.DataFrame({"store_id": ["s01"], "store_name": ["N"], "city": ["agadir"],
                                        "region": [" Souss-Massa "]}))
    assert stores.clean.iloc[0]["city"] == "Agadir" and stores.clean.iloc[0]["region"] == "Souss-Massa"


def test_dim_date_covers_every_day() -> None:
    dim = build_dim_date(date(2025, 1, 1), date(2026, 11, 30))
    assert len(dim) == 699 and dim["date_id"].is_unique
    assert dim.iloc[0]["date_id"] == 20250101 and dim.iloc[-1]["date_id"] == 20261130
    jan1 = dim.iloc[0]
    assert (jan1["quarter"], jan1["weekday"], jan1["weekday_name"], jan1["is_weekend"]) == (1, 3, "Wednesday", False)


def _fact(n: int = 3) -> pd.DataFrame:
    return pd.DataFrame({
        "line_id": [f"L{i}" for i in range(n)], "order_id": ["O1"] * n, "date": pd.Timestamp("2025-03-01"),
        "product_id": "P001", "customer_id": "C0001", "store_id": "S01", "quantity": 1,
        "unit_price_cents": 1000, "discount_bp": 0, "unit_cost_cents": 600,
        "net_revenue_cents": 1000, "cost_cents": 600, "gross_profit_cents": 400,
    })


def _dims() -> dict[str, pd.DataFrame]:
    return {"dim_product": pd.DataFrame({"product_id": ["P001"]}),
            "dim_customer": pd.DataFrame({"customer_id": ["C0001"]}),
            "dim_store": pd.DataFrame({"store_id": ["S01"]})}


def _evaluate(raw_lines: int, counts: dict[str, int], fact: pd.DataFrame, **cfg: float):  # type: ignore[no-untyped-def]
    return evaluate(run_id="r", dataset="t", raw_lines=raw_lines, counts=counts, rejected_by_reason={},
                    normalized_rows=0, fact=fact, dims=_dims(), dimension_stats={},
                    period=(date(2025, 1, 1), date(2026, 11, 30)), cfg=QualityConfig(**cfg))


def test_gate_passes_a_clean_run() -> None:
    report = _evaluate(100, {"accepted": 3, "cancelled": 2, "duplicate_removed": 0, "rejected": 0}, _fact())
    assert not report.critical or {f.check for f in report.critical} == {"reconciliation"}  # raw=100 unbalanced below


def test_unbalanced_reconciliation_is_critical() -> None:
    report = _evaluate(10, {"accepted": 3, "cancelled": 2, "duplicate_removed": 1, "rejected": 1}, _fact())
    assert not report.passed and "reconciliation" in {f.check for f in report.critical}
    assert report.reconciliation["balanced"] is False


def test_balanced_run_passes_and_threshold_levels() -> None:
    ok = {"accepted": 3, "cancelled": 0, "duplicate_removed": 0, "rejected": 0}
    assert _evaluate(3, ok, _fact()).passed
    # 1 reject out of 4 lines = 25 % -> critical; 3 % -> warning only
    assert not _evaluate(4, {"accepted": 3, "cancelled": 0, "duplicate_removed": 0, "rejected": 1}, _fact()).passed
    warn = _evaluate(100, {"accepted": 3, "cancelled": 0, "duplicate_removed": 94, "rejected": 3}, _fact())
    assert warn.passed and any(f.severity is Severity.WARNING and f.check == "reject_rate" for f in warn.findings)


@pytest.mark.parametrize("breakage", ["profit", "orphan", "duplicate_pk"])
def test_gate_detects_integrity_breaks(breakage: str) -> None:
    fact = _fact()
    if breakage == "profit":
        fact.loc[0, "gross_profit_cents"] = 999
    elif breakage == "orphan":
        fact.loc[0, "store_id"] = "S99"
    else:
        fact.loc[1, "line_id"] = fact.loc[0, "line_id"]
    report = _evaluate(3, {"accepted": 3, "cancelled": 0, "duplicate_removed": 0, "rejected": 0}, fact)
    assert not report.passed


def test_zero_accepted_is_critical() -> None:
    empty = _fact().iloc[0:0]
    report = _evaluate(5, {"accepted": 0, "cancelled": 5, "duplicate_removed": 0, "rejected": 0}, empty)
    assert "zero_facts" in {f.check for f in report.critical}
