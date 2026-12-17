"""OLAP operations on the filtered sales view (docs/07 section 4). Task owner: Fatim-Ezzehra.

All aggregations add integer centimes first and derive ratios afterwards (a margin rate is never
averaged). A zero revenue gives ``NaN``, not a division error, and empty input gives an empty frame
with the right columns.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import pandas as pd

Level = Literal["month", "quarter", "year"]

_FREQ: dict[Level, str] = {"month": "M", "quarter": "Q", "year": "Y"}
MEASURES = ["net_revenue_cents", "cost_cents", "gross_profit_cents", "margin_pct", "orders", "units"]


def _aggregate(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    if frame.empty:
        return pd.DataFrame(columns=[*keys, *MEASURES])
    out = frame.groupby(keys, sort=True, observed=True).agg(
        net_revenue_cents=("net_revenue_cents", "sum"), cost_cents=("cost_cents", "sum"),
        gross_profit_cents=("gross_profit_cents", "sum"), orders=("order_id", "nunique"),
        units=("quantity", "sum")).reset_index()
    revenue = out["net_revenue_cents"].where(out["net_revenue_cents"] != 0)
    out["margin_pct"] = (out["gross_profit_cents"] * 100 / revenue).astype("float64")
    return out[[*keys, *MEASURES]]


def rollup(frame: pd.DataFrame, level: Level) -> pd.DataFrame:
    """Revenue, cost, profit, margin_pct, orders and units per period (``period`` column)."""
    if level not in _FREQ:
        raise ValueError(f"unknown level {level!r}, expected one of {tuple(_FREQ)}")
    with_period = frame.assign(period=frame["date"].dt.to_period(_FREQ[level]).astype(str))
    return _aggregate(with_period, ["period"])


def drill(frame: pd.DataFrame, hierarchy: Sequence[str], path: Sequence[str] = ()) -> pd.DataFrame:
    """Aggregate at the level below ``path``.

    ``drill(df, ["category", "product_name"], ())`` gives one row per category;
    ``drill(df, ["category", "product_name"], ("Furniture",))`` gives the products of Furniture.
    """
    if not hierarchy:
        raise ValueError("hierarchy must not be empty")
    if len(path) >= len(hierarchy):
        raise ValueError("path must be shorter than the hierarchy")
    for column, value in zip(hierarchy, path, strict=False):
        frame = frame[frame[column] == value]
    below = _aggregate(frame, [hierarchy[len(path)]])
    return below.sort_values("net_revenue_cents", ascending=False, ignore_index=True)


def pivot(frame: pd.DataFrame, rows: str = "store_city", columns: str = "category") -> pd.DataFrame:
    """Net revenue (MAD) matrix with a ``Total`` row and column."""
    if frame.empty:
        return pd.DataFrame()
    cents = frame.pivot_table(index=rows, columns=columns, values="net_revenue_cents", aggfunc="sum",
                              fill_value=0, margins=True, margins_name="Total", observed=True)
    return cents / 100


def rank(frame: pd.DataFrame, by: str, metric: str = "net_revenue_cents", n: int = 10) -> pd.DataFrame:
    """Top ``n`` values of column ``by`` ranked by ``metric`` (descending, ties broken by name)."""
    out = _aggregate(frame, [by]).sort_values([metric, by], ascending=[False, True], ignore_index=True).head(n)
    out.insert(0, "rank", range(1, len(out) + 1))
    return out


def low_margin_products(frame: pd.DataFrame, margin_threshold: float = 5.0) -> pd.DataFrame:
    """Products with ``margin_pct`` below the threshold and units at or above the 75th percentile."""
    products = _aggregate(frame, ["product_id", "product_name", "category"])
    if products.empty:
        return products
    busy = products["units"] >= products["units"].quantile(0.75)
    low = products["margin_pct"] < margin_threshold
    return products[busy & low].sort_values("margin_pct", ignore_index=True)
