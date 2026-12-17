"""Every one of the 28 mini-fixture lines gets the outcome and reason computed by hand in expected.json."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import pytest

from retail_bi.contracts import Outcome, ReasonCode
from retail_bi.transform.classify import build_fact, classify_sales, rejected_rows
from retail_bi.transform.dimensions import clean_products
from retail_bi.transform.rules import RULES, RuleContext

CTX = RuleContext(frozenset({"P001", "P002", "P003", "P004"}), frozenset({"C0001", "C0002", "C0003"}),
                  frozenset({"S01", "S03", "S07"}), date(2025, 1, 1), date(2026, 11, 30))


@pytest.fixture
def raw(mini_dir: Path) -> pd.DataFrame:
    frame = pd.read_csv(mini_dir / "sales.csv", dtype=str, keep_default_na=False)
    frame["source_row_number"] = range(1, len(frame) + 1)
    return frame


def test_every_row_matches_hand_computed_outcome(raw: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    cls = classify_sales(raw, CTX)
    for key, want in mini_expected["rows"].items():
        i = int(key) - 1
        assert cls.outcome.iloc[i] == want["outcome"], f"row {key}: outcome"
        got = cls.reason.iloc[i]
        assert (None if pd.isna(got) or got == "" else got) == want["reason"], f"row {key}: reason"


def test_reconciliation_identity(raw: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    counts = classify_sales(raw, CTX).counts()
    assert counts == {k: v for k, v in mini_expected["reconciliation"].items() if k != "raw_lines"}
    assert sum(counts.values()) == len(raw)  # every raw line counted exactly once


def test_registry_covers_all_row_level_reasons() -> None:
    handled_elsewhere = {ReasonCode.EXACT_DUPLICATE, ReasonCode.KEY_CONFLICT, ReasonCode.ORDER_INCOHERENT}
    assert set(RULES) == set(ReasonCode) - handled_elsewhere


def test_conflicting_keys_are_quarantined_not_resolved(raw: pd.DataFrame) -> None:
    cls = classify_sales(raw, CTX)
    conflict = cls.normalized["line_id"] == "L00000009"
    assert conflict.sum() == 2 and (cls.outcome[conflict] == Outcome.REJECTED.value).all()
    assert "L00000009" not in set(build_fact(cls, _products(raw))["line_id"])  # no arbitrary winner


def _products(raw: pd.DataFrame) -> pd.DataFrame:
    products = pd.read_csv(Path(__file__).parents[1] / "fixtures" / "mini" / "products.csv", dtype=str)
    return clean_products(products).clean


def test_money_of_accepted_lines_matches_fixture(raw: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    fact = build_fact(classify_sales(raw, CTX), _products(raw))
    assert len(fact) == 7
    for _, row in fact.iterrows():
        want = mini_expected["rows"][str(int(row["source_row_number"]))]
        assert (row["net_revenue_cents"], row["cost_cents"], row["gross_profit_cents"]) == (
            want["net"], want["cost"], want["profit"])
    totals = mini_expected["totals_cents"]
    assert (fact["net_revenue_cents"].sum(), fact["cost_cents"].sum(), fact["gross_profit_cents"].sum()) == (
        totals["net_revenue"], totals["cost"], totals["gross_profit"])


def test_cancelled_never_reaches_fact_and_noise_is_normalized(raw: pd.DataFrame) -> None:
    cls = classify_sales(raw, CTX)
    fact = build_fact(cls, _products(raw))
    assert not {"L00000006", "L00000007"} & set(fact["line_id"])  # cancelled order 5
    assert "L00000026" in set(fact["line_id"])  # " l00000026 " / " Completed " normalized and accepted


def test_rejected_rows_keep_original_text_and_reasons(raw: pd.DataFrame) -> None:
    cls = classify_sales(raw, CTX)
    rej = rejected_rows(raw, cls, "run-x")
    assert len(rej) == 18 and set(rej["run_id"]) == {"run-x"}
    row = rej[rej["line_id"] == "L00000016"].iloc[0]
    assert row["quantity"] == "2.5" and row["reason_code"] == "INVALID_QUANTITY"


def test_invalid_rows_report_all_violated_rules() -> None:
    row = {"line_id": "L00000001", "order_id": "O0000001", "order_date": "2025-02-30", "product_id": "P001",
           "customer_id": "C0001", "store_id": "S01", "quantity": "0", "unit_price_mad": "1.00",
           "discount_rate": "0.10", "status": "completed", "source_row_number": 1}
    cls = classify_sales(pd.DataFrame([row]), CTX)
    assert cls.reason.iloc[0] == "INVALID_DATE"  # first by precedence
    assert cls.all_reasons.iloc[0] == "INVALID_DATE|INVALID_QUANTITY"  # but nothing is hidden
