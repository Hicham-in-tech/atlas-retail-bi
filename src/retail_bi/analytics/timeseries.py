"""Monthly time series for the executive page.

Rules (docs/06): months are continuous (a month without sales is a *verified zero* inside the
data period, never a missing point); a month only partly covered by the filter is flagged
``partial`` and is excluded from month-over-month growth; the prior period is the equally long
window just before the selected one.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

import pandas as pd

MONTHLY_COLUMNS = ["month", "net_revenue_cents", "gross_profit_cents", "orders", "partial", "mom_pct"]


def monthly_series(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """One row per calendar month overlapping ``[start, end]``, zeros filled, partial months flagged."""
    months = pd.period_range(start=start, end=end, freq="M")
    out = pd.DataFrame({"month": months})
    if frame.empty:
        out[["net_revenue_cents", "gross_profit_cents", "orders"]] = 0
    else:
        grouped = frame.assign(month=frame["date"].dt.to_period("M")).groupby("month").agg(
            net_revenue_cents=("net_revenue_cents", "sum"),
            gross_profit_cents=("gross_profit_cents", "sum"),
            orders=("order_id", "nunique"),
        )
        out = out.merge(grouped, how="left", left_on="month", right_index=True).fillna(0)
    for col in ("net_revenue_cents", "gross_profit_cents", "orders"):
        out[col] = out[col].astype("int64")
    first, last = pd.Period(start, "M"), pd.Period(end, "M")
    out["partial"] = [
        (m == first and start.day != 1) or (m == last and end != m.end_time.date()) for m in out["month"]
    ]
    out["mom_pct"] = pd.Series(_mom(out), index=out.index, dtype="object")
    return out[MONTHLY_COLUMNS]


def _mom(series: pd.DataFrame) -> list[Decimal | None]:
    """Month-over-month % growth of net revenue; ``None`` when undefined (first month, zero base, partial)."""
    values: list[Decimal | None] = [None]
    for i in range(1, len(series)):
        prev, cur = series.iloc[i - 1], series.iloc[i]
        if prev["partial"] or cur["partial"] or prev["net_revenue_cents"] == 0:
            values.append(None)
            continue
        change = Decimal(int(cur["net_revenue_cents"]) - int(prev["net_revenue_cents"]))
        values.append((change * 100 / Decimal(int(prev["net_revenue_cents"]))).quantize(Decimal("0.1"), ROUND_HALF_UP))
    return values[: len(series)]


def prior_period(start: date, end: date) -> tuple[date, date]:
    """The window of the same length that ends the day before ``start``."""
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


COMPARE_NONE, COMPARE_PREVIOUS, COMPARE_YEAR = "none", "previous", "year"


def comparison_window(mode: str, start: date, end: date) -> tuple[date, date] | None:
    """The window a selection is compared with: the previous equal window, the same dates a year earlier, or none."""
    if mode == COMPARE_PREVIOUS:
        return prior_period(start, end)
    if mode == COMPARE_YEAR:
        shift = pd.DateOffset(years=1)
        return (pd.Timestamp(start) - shift).date(), (pd.Timestamp(end) - shift).date()
    return None


def cumulative_by_day(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Cumulative net revenue (cents) for each day of the window: ``day`` (1..n) and ``cumulative_cents``.

    Days without sales carry the running total forward, so two windows of equal length can be overlaid.
    """
    days = pd.date_range(start, end, freq="D")
    daily = pd.Series(0, index=days, dtype="int64")
    if not frame.empty:
        per_day = frame.groupby(frame["date"].dt.normalize())["net_revenue_cents"].sum()
        daily = per_day.reindex(days, fill_value=0).astype("int64")
    return pd.DataFrame({"day": range(1, len(days) + 1), "cumulative_cents": daily.cumsum().to_numpy()})


def period_delta_pct(current: int, previous: int) -> Decimal | None:
    """% change between two totals; ``None`` (shown as N/A) when the previous total is zero."""
    if previous == 0:
        return None
    return (Decimal(current - previous) * 100 / Decimal(previous)).quantize(Decimal("0.1"), ROUND_HALF_UP)
