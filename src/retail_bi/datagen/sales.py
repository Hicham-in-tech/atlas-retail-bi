"""Clean multi-line sales orders with seasonality and the planted patterns P1-P7 (docs/06 section 1)."""

from __future__ import annotations

import numpy as np
import pandas as pd

from retail_bi.contracts import Category, format_id
from retail_bi.datagen import scenario as sc

PERIOD_START = pd.Timestamp("2025-01-01")
PERIOD_END = pd.Timestamp("2026-11-30")
CANCEL_RATE = 0.04
MAX_LINES_PER_ORDER = 8
BASE_LINES_LAMBDA = 1.5
CLOSED_STORE = "S06"  # P6: renovation, no orders in August 2026
RAMADAN_WINDOWS = ((pd.Timestamp("2025-03-01"), pd.Timestamp("2025-03-30")),
                   (pd.Timestamp("2026-02-18"), pd.Timestamp("2026-03-19")))


def _day_weights(days: pd.DatetimeIndex) -> np.ndarray:
    """Relative demand per day: November peak (P1), weekend lift, mild summer/Dec seasonality."""
    month = days.month.to_numpy()
    month_mult = np.select([month == 11, month == 12, month == 7, month == 8], [1.6, 1.25, 1.1, 1.05], 1.0)
    weekend = np.where(days.day_of_week.to_numpy() >= 5, 1.25, 1.0)
    year_growth = np.where(days.year.to_numpy() == 2026, 1.08, 1.0)
    demand: np.ndarray = month_mult * weekend * year_growth
    return demand


def _store_day_matrix(days: pd.DatetimeIndex) -> np.ndarray:
    """Probability of each store per day (shape days x stores): weights, growth, closure."""
    base = np.array([s.weight for s in sc.STORES])
    growth = np.array([s.growth_2026 for s in sc.STORES])
    is_2026 = (days.year.to_numpy() == 2026)[:, None]
    weights = np.where(is_2026, base * growth, base)
    closed_idx = [s.store_id for s in sc.STORES].index(CLOSED_STORE)
    closed = (days.year.to_numpy() == 2026) & (days.month.to_numpy() == 8)
    weights[closed, closed_idx] = 0.0
    result: np.ndarray = weights / weights.sum(axis=1, keepdims=True)
    return result


def generate_orders(
    rng: np.random.Generator, products: pd.DataFrame, customers: pd.DataFrame, n_orders: int
) -> pd.DataFrame:
    """Return clean sales lines (all strings except numeric helpers), sorted chronologically."""
    days = pd.date_range(PERIOD_START, PERIOD_END, freq="D")
    weights = _day_weights(days)
    day_idx = rng.choice(len(days), size=n_orders, p=weights / weights.sum())
    day_idx.sort()  # sequential ids follow chronology
    order_dates = days[day_idx]

    # stores: sample per order from that day's distribution
    store_probs = _store_day_matrix(days)[day_idx]
    store_idx = (rng.random(n_orders)[:, None] > store_probs.cumsum(axis=1)).sum(axis=1)
    store_idx = np.minimum(store_idx, len(sc.STORES) - 1)
    store_ids = np.array([s.store_id for s in sc.STORES])[store_idx]
    store_city = np.array([s.city for s in sc.STORES])[store_idx]

    # customers: loyalty-weighted, ~70 % buy in their home city (P7)
    loyalty = customers["loyalty_internal"].to_numpy()
    cust_ids = customers["customer_id"].to_numpy()
    cust_city = customers["city"].to_numpy()
    cust_segment = customers["segment"].to_numpy()
    chosen = rng.choice(len(customers), size=n_orders, p=loyalty / loyalty.sum())
    home_pref = rng.random(n_orders) < 0.70
    for city in sc.CUSTOMER_CITIES:  # re-draw a local customer for "home" orders, one city at a time
        local = np.flatnonzero(cust_city == city)
        rows = np.flatnonzero(home_pref & (store_city == city))
        if len(local) and len(rows):
            w = loyalty[local]
            chosen[rows] = local[rng.choice(len(local), size=len(rows), p=w / w.sum())]

    # order lines
    n_lines = np.minimum(1 + rng.poisson(BASE_LINES_LAMBDA, size=n_orders), MAX_LINES_PER_ORDER)
    # P5: Corporate buys bigger bulk quantities
    is_corp = cust_segment[chosen] == "Corporate"
    total_lines = int(n_lines.sum())
    order_of_line = np.repeat(np.arange(n_orders), n_lines)

    prod_ids = products["product_id"].to_numpy()
    prod_cat = products["category"].to_numpy()
    prod_price = products["list_price_cents_internal"].to_numpy()
    pop = products["popularity_internal"].to_numpy()
    line_dates = order_dates[order_of_line]

    # product choice with Ramadan (P2) clothing uplift
    ramadan = np.zeros(len(days), dtype=bool)
    for lo, hi in RAMADAN_WINDOWS:
        ramadan |= (days >= lo) & (days <= hi)
    in_ramadan = ramadan[day_idx][order_of_line]
    base_p = pop / pop.sum()
    clothing = prod_cat == Category.CLOTHING.value
    boosted = pop * np.where(clothing, 2.2, 1.0)
    boosted_p = boosted / boosted.sum()
    u = rng.random(total_lines)
    prod_idx = np.where(
        in_ramadan,
        np.searchsorted(boosted_p.cumsum(), u),
        np.searchsorted(base_p.cumsum(), u),
    )
    prod_idx = np.minimum(prod_idx, len(products) - 1)

    qty = 1 + rng.poisson(0.6, size=total_lines)
    is_furniture = prod_cat[prod_idx] == Category.FURNITURE.value
    corp_line = is_corp[order_of_line]
    qty = np.where(corp_line & is_furniture, qty + rng.integers(2, 6, size=total_lines), qty)
    qty = np.where(corp_line & ~is_furniture, qty + rng.integers(0, 3, size=total_lines), qty)
    qty = np.clip(qty, 1, 20)

    # discount: P1 deeper in November (Black-Friday style)
    month = line_dates.month.to_numpy()
    p_disc = np.where(month == 11, 0.55, 0.18)
    disc_pct = np.where(
        rng.random(total_lines) < p_disc,
        np.where(month == 11, rng.choice([10, 15, 20, 25, 30], size=total_lines),
                 rng.choice([5, 10, 15], size=total_lines)),
        0,
    )
    # price jitter: realised price is the list price (constant per product) rounded to a centime
    unit_price = prod_price[prod_idx]

    cancelled = rng.random(n_orders) < CANCEL_RATE
    status = np.where(cancelled, "cancelled", "completed")[order_of_line]

    lines = pd.DataFrame(
        {
            "order_id": [format_id("O", int(i) + 1) for i in order_of_line],
            "order_date": line_dates.strftime("%Y-%m-%d"),
            "product_id": prod_ids[prod_idx],
            "customer_id": cust_ids[chosen][order_of_line],
            "store_id": store_ids[order_of_line],
            "quantity": qty.astype(np.int64),
            "unit_price_cents": unit_price.astype(np.int64),
            "discount_pct": disc_pct.astype(np.int64),
            "status": status,
        }
    )
    lines.insert(0, "line_id", [format_id("L", i + 1) for i in range(len(lines))])
    return lines


def to_source_frame(lines: pd.DataFrame) -> pd.DataFrame:
    """Render clean lines as the text columns of ``sales.csv`` (docs/06 section 3.1)."""
    out = pd.DataFrame(
        {
            "line_id": lines["line_id"],
            "order_id": lines["order_id"],
            "order_date": lines["order_date"],
            "product_id": lines["product_id"],
            "customer_id": lines["customer_id"],
            "store_id": lines["store_id"],
            "quantity": lines["quantity"].astype(str),
            "unit_price_mad": [f"{c // 100}.{c % 100:02d}" for c in lines["unit_price_cents"]],
            "discount_rate": [f"{d // 100}.{d % 100:02d}" for d in lines["discount_pct"]],
            "status": lines["status"],
        }
    )
    return out
