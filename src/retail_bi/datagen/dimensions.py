"""Clean dimension generators: stores, products and customers.

All randomness comes from the ``rng`` argument. The functions are called in a fixed order by
``generate()``, so the same seed always gives the same records.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from retail_bi.contracts import format_id
from retail_bi.datagen import scenario as sc


def generate_stores() -> pd.DataFrame:
    """The 8 fixed stores (no randomness)."""
    return pd.DataFrame(
        [
            {
                "store_id": s.store_id,
                "store_name": s.store_name,
                "city": s.city,
                "region": s.region,
                "weight": s.weight,
                "growth_2026": s.growth_2026,
            }
            for s in sc.STORES
        ]
    )


def _list_price_cents(rng: np.random.Generator, low: int, high: int) -> int:
    """Log-uniform price rounded to a ``.99`` retail price, in centimes."""
    mad = float(np.exp(rng.uniform(np.log(low), np.log(high))))
    return max(int(round(mad)), 2) * 100 - 1


def generate_products(rng: np.random.Generator) -> pd.DataFrame:
    """100 products. Columns ending in ``_internal`` never leave the generator."""
    rows: list[dict[str, object]] = []
    number = 1
    for spec in sc.CATEGORIES:
        for ptype in spec.product_types:
            for m in range(spec.models_per_type):
                name = f"{ptype} {sc.MODEL_NAMES[m]}"
                price = _list_price_cents(rng, *spec.price_range_mad)
                if name in sc.LOSS_MAKING_PRODUCTS:
                    cost = int(round(price * sc.LOSS_COST_FACTOR))
                    flag = "loss"
                elif name in sc.LOW_MARGIN_PRODUCTS:
                    cost = int(round(price * (1 - rng.uniform(*sc.LOW_MARGIN_RANGE))))
                    flag = "low_margin"
                else:
                    cost = int(round(price * (1 - rng.uniform(*sc.NORMAL_MARGIN_RANGE))))
                    flag = "normal"
                popularity = float(rng.lognormal(0.0, 0.6))
                if flag == "low_margin":
                    popularity *= 4.0  # planted: high volume, thin margin
                rows.append(
                    {
                        "product_id": format_id("P", number),
                        "product_name": name,
                        "category": spec.category.value,
                        "unit_cost_cents": cost,
                        "list_price_cents_internal": price,
                        "popularity_internal": popularity,
                        "margin_flag_internal": flag,
                    }
                )
                number += 1
    frame = pd.DataFrame(rows)
    if len(frame) != sc.N_PRODUCTS:
        raise AssertionError(f"scenario defines {len(frame)} products, expected {sc.N_PRODUCTS}")
    return frame


def generate_customers(rng: np.random.Generator) -> pd.DataFrame:
    """1,000 synthetic customers with a segment, a residence city and a loyalty weight."""
    n = sc.N_CUSTOMERS
    segments = list(sc.SEGMENT_SHARES)
    seg_p = np.array([sc.SEGMENT_SHARES[s] for s in segments])
    cities = list(sc.CUSTOMER_CITIES)
    city_p = np.array(list(sc.CUSTOMER_CITIES.values()))
    first = rng.choice(sc.FIRST_NAMES, size=n)
    last = rng.choice(sc.LAST_NAMES, size=n)
    return pd.DataFrame(
        {
            "customer_id": [format_id("C", i) for i in range(1, n + 1)],
            "customer_name": [f"{a} {b}" for a, b in zip(first, last, strict=True)],
            "segment": [segments[i].value for i in rng.choice(len(segments), size=n, p=seg_p / seg_p.sum())],
            "city": [cities[i] for i in rng.choice(len(cities), size=n, p=city_p / city_p.sum())],
            # Pareto loyalty -> a minority of customers place many orders (repeat purchases)
            "loyalty_internal": rng.pareto(1.6, size=n) + 0.2,
        }
    )
