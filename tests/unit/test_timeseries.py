from __future__ import annotations

from datetime import date
from decimal import Decimal

import pandas as pd

from retail_bi.analytics.timeseries import monthly_series, period_delta_pct, prior_period


def _frame() -> pd.DataFrame:
    return pd.DataFrame({
        "date": pd.to_datetime(["2025-01-10", "2025-01-20", "2025-03-05"]),
        "order_id": ["O1", "O2", "O3"],
        "net_revenue_cents": [1000, 1000, 3000],
        "gross_profit_cents": [100, 100, 300],
    })


def test_months_are_continuous_and_gaps_are_verified_zero() -> None:
    s = monthly_series(_frame(), date(2025, 1, 1), date(2025, 3, 31))
    assert [str(m) for m in s["month"]] == ["2025-01", "2025-02", "2025-03"]
    assert s["net_revenue_cents"].tolist() == [2000, 0, 3000]
    assert s["orders"].tolist() == [2, 0, 1]
    assert not s["partial"].any()


def test_mom_growth_is_undefined_after_zero_month() -> None:
    s = monthly_series(_frame(), date(2025, 1, 1), date(2025, 3, 31))
    assert s["mom_pct"].tolist() == [None, Decimal("-100.0"), None]


def test_partial_months_are_flagged_and_excluded_from_growth() -> None:
    s = monthly_series(_frame(), date(2025, 1, 15), date(2025, 3, 10))
    assert s["partial"].tolist() == [True, False, True]
    assert s["mom_pct"].tolist() == [None, None, None]


def test_empty_frame_still_gives_zero_rows() -> None:
    s = monthly_series(_frame().iloc[0:0], date(2025, 1, 1), date(2025, 2, 28))
    assert s["net_revenue_cents"].tolist() == [0, 0]


def test_prior_period_and_delta() -> None:
    assert prior_period(date(2025, 3, 1), date(2025, 3, 31)) == (date(2025, 1, 29), date(2025, 2, 28))
    assert period_delta_pct(1100, 1000) == Decimal("10.0")
    assert period_delta_pct(5, 0) is None
