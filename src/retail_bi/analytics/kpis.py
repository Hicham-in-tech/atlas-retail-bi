"""KPI definitions (docs/07 section 3). Every function takes the already-filtered fact view.

Money values are exact ``Decimal`` MAD. Percentages are ``Decimal`` rounded half-up to 0.01.
``value is None`` means N/A (zero denominator), and callers must display it as "N/A".
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

import pandas as pd

from retail_bi.money import cents_to_decimal

Unit = Literal["MAD", "%", "count"]
_TWO = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class Metric:
    key: str
    label: str
    value: Decimal | int | None
    unit: Unit
    numerator: Decimal | int | None = None
    denominator: Decimal | int | None = None

    @property
    def is_na(self) -> bool:
        return self.value is None


def _cents(frame: pd.DataFrame, column: str) -> int:
    return int(frame[column].sum()) if len(frame) else 0


def _pct(num: int, den: int) -> Decimal | None:
    if den == 0:
        return None
    return (Decimal(100) * Decimal(num) / Decimal(den)).quantize(_TWO, rounding=ROUND_HALF_UP)


def net_revenue(frame: pd.DataFrame) -> Metric:
    return Metric("net_revenue", "Net revenue", cents_to_decimal(_cents(frame, "net_revenue_cents")), "MAD")


def cogs(frame: pd.DataFrame) -> Metric:
    return Metric("cogs", "Cost of goods sold", cents_to_decimal(_cents(frame, "cost_cents")), "MAD")


def gross_profit(frame: pd.DataFrame) -> Metric:
    profit = _cents(frame, "net_revenue_cents") - _cents(frame, "cost_cents")
    return Metric("gross_profit", "Gross profit", cents_to_decimal(profit), "MAD")


def gross_margin_pct(frame: pd.DataFrame) -> Metric:
    revenue = _cents(frame, "net_revenue_cents")
    profit = revenue - _cents(frame, "cost_cents")
    return Metric("gross_margin_pct", "Gross margin", _pct(profit, revenue), "%",
                  cents_to_decimal(profit), cents_to_decimal(revenue))


def order_count(frame: pd.DataFrame) -> Metric:
    return Metric("orders", "Orders", int(frame["order_id"].nunique()), "count")


def average_order_value(frame: pd.DataFrame) -> Metric:
    """Filtered AOV: revenue of the matching lines / distinct orders having at least one."""
    revenue = _cents(frame, "net_revenue_cents")
    orders = int(frame["order_id"].nunique())
    value = None
    if orders:
        value = (Decimal(revenue) / Decimal(orders) / 100).quantize(_TWO, rounding=ROUND_HALF_UP)
    return Metric("aov", "Avg order value (filtered lines)", value, "MAD",
                  cents_to_decimal(revenue), orders)


def units_sold(frame: pd.DataFrame) -> Metric:
    return Metric("units", "Units sold", int(frame["quantity"].sum()) if len(frame) else 0, "count")


def active_customers(frame: pd.DataFrame) -> Metric:
    return Metric("active_customers", "Active customers", int(frame["customer_id"].nunique()), "count")


def repeat_purchase_rate(frame: pd.DataFrame) -> Metric:
    """Customers with >= 2 DISTINCT orders / active customers x 100."""
    orders_per_customer = frame.groupby("customer_id")["order_id"].nunique()
    repeaters = int((orders_per_customer >= 2).sum())
    active = int(len(orders_per_customer))
    return Metric("repeat_rate_pct", "Repeat purchase rate", _pct(repeaters, active), "%",
                  repeaters, active)


ALL_KPIS = (
    net_revenue,
    cogs,
    gross_profit,
    gross_margin_pct,
    order_count,
    average_order_value,
    units_sold,
    active_customers,
    repeat_purchase_rate,
)


def compute_kpis(frame: pd.DataFrame) -> dict[str, Metric]:
    """All scalar KPIs on one filtered population (monthly growth lives in ``timeseries``)."""
    return {metric.key: metric for metric in (fn(frame) for fn in ALL_KPIS)}
