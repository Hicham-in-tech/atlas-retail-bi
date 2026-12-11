from __future__ import annotations

import pandas as pd
import pytest

from retail_bi.errors import ValidationError
from retail_bi.transform.finance import compute_line_financials, financial_identity_holds


def _frame(**overrides: list[int]) -> pd.DataFrame:
    base = {
        "quantity": [2, 1, 5, 1],
        "unit_price_cents": [129999, 249995, 9999, 1005],
        "discount_bp": [1000, 1500, 500, 5000],
        "unit_cost_cents": [80000, 150000, 9500, 12050],
    }
    base.update(overrides)
    return pd.DataFrame(base)


def test_line_financials_match_fixture() -> None:
    out = compute_line_financials(_frame())
    assert out["net_revenue_cents"].tolist() == [233998, 212496, 47495, 503]
    assert out["cost_cents"].tolist() == [160000, 150000, 47500, 12050]
    assert out["gross_profit_cents"].tolist() == [73998, 62496, -5, -11547]
    assert out["net_revenue_cents"].dtype == "int64"
    assert financial_identity_holds(out)


def test_identity_detects_corruption() -> None:
    out = compute_line_financials(_frame())
    out.loc[0, "gross_profit_cents"] += 1
    assert not financial_identity_holds(out)


@pytest.mark.parametrize(
    "bad",
    [{"quantity": [0, 1, 1, 1]}, {"discount_bp": [10000, 0, 0, 0]},
     {"unit_cost_cents": [-1, 0, 0, 0]}, {"unit_price_cents": [10_000_001, 0, 0, 0]}],
)
def test_bounds_violations_raise(bad: dict[str, list[int]]) -> None:
    with pytest.raises(ValidationError):
        compute_line_financials(_frame(**bad))
