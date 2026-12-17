from __future__ import annotations

from typing import Any

import pandas as pd
import pytest

from retail_bi.analytics import olap


def test_rollup_drill_and_pivot_reconcile_with_the_fixture(mini_sales_view: pd.DataFrame, mini_expected: dict[str, Any]) -> None:
    total = mini_expected["totals_cents"]["net_revenue"]
    for level in ("month", "quarter", "year"):
        assert olap.rollup(mini_sales_view, level)["net_revenue_cents"].sum() == total
    assert olap.drill(mini_sales_view, ["category", "product_name"])["net_revenue_cents"].sum() == total
    assert round(olap.pivot(mini_sales_view).loc["Total", "Total"] * 100) == total


def test_drill_goes_one_level_down_and_checks_the_path(mini_sales_view: pd.DataFrame) -> None:
    category = mini_sales_view["category"].iloc[0]
    products = olap.drill(mini_sales_view, ["category", "product_name"], (category,))
    assert set(products["product_name"]) == set(mini_sales_view.query("category == @category")["product_name"])
    with pytest.raises(ValueError):
        olap.drill(mini_sales_view, ["category"], (category,))


def test_rank_low_margin_and_empty(mini_sales_view: pd.DataFrame) -> None:
    top = olap.rank(mini_sales_view, "product_name", n=2)
    assert list(top["rank"]) == [1, 2] and top["net_revenue_cents"].is_monotonic_decreasing
    low = olap.low_margin_products(mini_sales_view, 1000.0)
    assert (low["units"] >= olap.drill(mini_sales_view, ["product_id"])["units"].quantile(0.75)).all()
    empty = mini_sales_view.iloc[0:0]
    assert olap.rollup(empty, "month").empty and olap.pivot(empty).empty and olap.low_margin_products(empty).empty
    assert list(olap.rank(empty, "category").columns)[0] == "rank"
