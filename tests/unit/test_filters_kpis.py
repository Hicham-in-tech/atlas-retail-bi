from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pandas as pd
import pytest

from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.analytics.kpis import compute_kpis

ALL = FilterSpec(date(2025, 1, 1), date(2026, 11, 30))


def test_kpis_on_full_fixture(mini_sales_view: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    k = compute_kpis(apply_filters(mini_sales_view, ALL))
    exp, tot = mini_expected["kpis_all"], mini_expected["totals_cents"]
    assert k["net_revenue"].value == Decimal(tot["net_revenue"]) / 100
    assert k["cogs"].value == Decimal(tot["cost"]) / 100
    assert k["gross_profit"].value == Decimal(tot["gross_profit"]) / 100
    assert k["orders"].value == exp["orders"]  # distinct orders, not 7 lines
    assert k["units"].value == exp["units"]
    assert k["active_customers"].value == exp["active_customers"]
    assert k["repeat_rate_pct"].value == Decimal(str(exp["repeat_rate_pct"]))
    assert k["gross_margin_pct"].value == Decimal(str(exp["gross_margin_pct"]))
    assert k["aov"].value == Decimal(exp["aov_cents"]) / 100


def test_store_city_filter(mini_sales_view: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    exp = mini_expected["kpis_agadir"]
    spec = FilterSpec(ALL.date_from, ALL.date_to, store_cities=frozenset({"Agadir"}))
    k = compute_kpis(apply_filters(mini_sales_view, spec))
    assert k["net_revenue"].value == Decimal(exp["net_revenue"]) / 100
    assert k["orders"].value == exp["orders"]
    assert k["repeat_rate_pct"].value == Decimal("100.00")


def test_store_city_is_not_customer_city(mini_sales_view: pd.DataFrame) -> None:
    # C0002 lives in Casablanca and buys in Casablanca; C0003 lives in Rabat.
    # Filtering store city = Rabat must keep only S07 lines.
    spec = FilterSpec(ALL.date_from, ALL.date_to, store_cities=frozenset({"Rabat"}))
    assert set(apply_filters(mini_sales_view, spec)["store_id"]) == {"S07"}


def test_empty_selection_gives_na_not_errors(mini_sales_view: pd.DataFrame) -> None:
    spec = FilterSpec(date(2026, 1, 1), date(2026, 1, 31))
    k = compute_kpis(apply_filters(mini_sales_view, spec))
    assert k["net_revenue"].value == Decimal("0.00")
    assert k["orders"].value == 0
    for key in ("gross_margin_pct", "aov", "repeat_rate_pct"):
        assert k[key].is_na


def test_zero_revenue_margin_is_na() -> None:
    frame = pd.DataFrame({"net_revenue_cents": [0], "cost_cents": [100], "order_id": ["O1"],
                          "customer_id": ["C1"], "quantity": [1]})
    k = compute_kpis(frame)
    assert k["gross_margin_pct"].is_na
    assert k["aov"].value == Decimal("0.00")


def test_category_filter_and_spec_validation(mini_sales_view: pd.DataFrame) -> None:
    spec = FilterSpec(ALL.date_from, ALL.date_to, categories=frozenset({"Furniture"}))
    assert set(apply_filters(mini_sales_view, spec)["product_id"]) == {"P002"}
    with pytest.raises(ValueError):
        FilterSpec(date(2026, 1, 2), date(2026, 1, 1))
