"""Indicative revenue projection: linear trend on recent complete months with an 80 % prediction band.

Deliberately simple and explainable: no seasonality is invented from fewer than two years of history.
The UI labels the result as an indication, never as a commitment. ``None`` means "not enough data".
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

MIN_MONTHS = 6
Z_80 = 1.2816  # two-sided 80 % normal quantile


def forecast_revenue(series: pd.DataFrame, horizon: int = 3, window: int = 12) -> pd.DataFrame | None:
    """Next ``horizon`` months of net revenue (cents) from the last ``window`` complete months."""
    full = series[~series["partial"]].tail(window)
    n = len(full)
    if n < MIN_MONTHS or horizon < 1:
        return None
    y = full["net_revenue_cents"].to_numpy(dtype=float)
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    resid = y - (intercept + slope * x)
    sigma = math.sqrt(float((resid**2).sum()) / (n - 2))
    sxx = float(((x - x.mean()) ** 2).sum())
    last_month: pd.Period = full["month"].iloc[-1]
    rows = []
    for step in range(1, horizon + 1):
        xi = n - 1 + step
        mean = intercept + slope * xi
        spread = Z_80 * sigma * math.sqrt(1 + 1 / n + (xi - x.mean()) ** 2 / sxx)
        rows.append({"month": last_month + step, "forecast_cents": max(0, round(mean)),
                     "low_cents": max(0, round(mean - spread)), "high_cents": max(0, round(mean + spread))})
    return pd.DataFrame(rows)
