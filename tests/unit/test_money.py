from __future__ import annotations

from decimal import Decimal
from typing import Any

import numpy as np
import pandas as pd
import pytest

from retail_bi import money


@pytest.mark.parametrize(
    ("text", "cents"),
    [("1299.99", 129999), ("0", 0), ("12.5", 1250), (".5", 50), (" 10.05 ", 1005), ("7", 700)],
)
def test_to_cents_valid(text: str, cents: int) -> None:
    assert money.to_cents(text) == cents


@pytest.mark.parametrize("text", ["-5.00", "1.234", "abc", "", "nan", "inf"])
def test_to_cents_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        money.to_cents(text)


@pytest.mark.parametrize(("text", "bp"), [("0", 0), ("0.10", 1000), ("0.5", 5000), ("0.99", 9900)])
def test_to_basis_points_valid(text: str, bp: int) -> None:
    assert money.to_basis_points(text) == bp


@pytest.mark.parametrize("text", ["1", "1.50", "-0.10", "0.125", "abc"])
def test_to_basis_points_invalid(text: str) -> None:
    with pytest.raises(ValueError):
        money.to_basis_points(text)


def test_vectorized_parsers_match_scalar() -> None:
    raw = pd.Series(["1299.99", "-5.00", "", "12.5", "1.234", "abc", None, "0", ".5"])
    cents, valid = money.parse_cents(raw)
    assert valid.tolist() == [True, False, False, True, False, False, False, True, True]
    assert cents[valid].tolist() == [129999, 1250, 0, 50]

    disc = pd.Series(["0.10", "1.50", "0.125", "0", "abc", "0.99", "1"])
    bp, ok = money.parse_discount_bp(disc)
    assert ok.tolist() == [True, False, False, True, False, True, False]
    assert bp[ok].tolist() == [1000, 0, 9900]


def test_half_up_rounding_cases() -> None:
    # (quantity, price_c, bp) -> expected net: .2 down, .75 up, .25 down, exact .5 up
    q = np.array([2, 1, 5, 1])
    p = np.array([129999, 249995, 9999, 1005])
    bp = np.array([1000, 1500, 500, 5000])
    assert money.net_revenue_cents(q, p, bp).tolist() == [233998, 212496, 47495, 503]


def test_vectorized_equals_decimal_reference() -> None:
    rng = np.random.default_rng(7)
    q = rng.integers(1, 50, 5000)
    p = rng.integers(0, 2_000_000, 5000)
    bp = rng.integers(0, 100, 5000) * 100
    fast = money.net_revenue_cents(q, p, bp)
    slow = [money.line_net_cents_reference(int(a), int(b), int(c)) for a, b, c in zip(q, p, bp, strict=True)]
    assert fast.tolist() == slow


def test_net_revenue_rejects_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        money.net_revenue_cents([1], [100], [10000])
    with pytest.raises(ValueError):
        money.net_revenue_cents([-1], [100], [0])


def test_cents_to_decimal_is_exact() -> None:
    assert money.cents_to_decimal(878460) == Decimal("8784.60")
    assert money.cents_to_decimal(-5) == Decimal("-0.05")


def test_mini_fixture_money(mini_expected: dict[str, Any]) -> None:
    """Hand-computed fixture values agree with the production formula."""
    sales = pd.read_csv("tests/fixtures/mini/sales.csv", dtype=str, keep_default_na=False)
    costs = {"P001": 80000, "P002": 150000, "P003": 12050, "P004": 9500}
    for key, row in mini_expected["rows"].items():
        if row["outcome"] != "accepted":
            continue
        line = sales.iloc[int(key) - 1].str.strip()
        q = int(line["quantity"])
        net = money.net_revenue_cents(
            [q], [money.to_cents(line["unit_price_mad"])], [money.to_basis_points(line["discount_rate"])]
        )[0]
        cost = money.line_cost_cents([q], [costs[line["product_id"].upper()]])[0]
        assert (net, cost, net - cost) == (row["net"], row["cost"], row["profit"]), key
