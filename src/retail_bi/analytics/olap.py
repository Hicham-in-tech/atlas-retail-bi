"""OLAP operations on the filtered sales view (docs/07 section 4).

Responsable : **Fatim-Ezzehra** (branche ``fatim-ezzehra``). Tâche Notion : « Opérations OLAP ».

Colonnes disponibles dans ``frame`` : date (datetime64), order_id, product_id, product_name,
category, customer_id, segment, customer_city, store_id, store_name, store_city, store_region,
quantity, net_revenue_cents, cost_cents, gross_profit_cents.

Règles :
- Toujours agréger les ``*_cents`` (entiers) puis calculer la marge après agrégation :
  ``margin_pct = 100 * profit / revenue`` (``NaN`` si revenue = 0, jamais de division par zéro).
- Aucune boucle ligne par ligne : ``groupby`` / ``pivot_table`` uniquement.
- Fonctionne avec un DataFrame vide (retourne un DataFrame vide avec les bonnes colonnes).
Tests : ``tests/unit/test_olap.py`` avec la fixture ``mini_sales_view`` (voir conftest.py) ;
le total du pivot doit être égal à ``expected.json → totals_cents.net_revenue``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import pandas as pd

Level = Literal["month", "quarter", "year"]


def rollup(frame: pd.DataFrame, level: Level) -> pd.DataFrame:
    """Revenue, cost, profit, margin_pct, orders and units per period (``period`` column)."""
    raise NotImplementedError("Fatim-Ezzehra")


def drill(frame: pd.DataFrame, hierarchy: Sequence[str], path: Sequence[str] = ()) -> pd.DataFrame:
    """Aggregate at the level below ``path``.

    ``drill(df, ["category", "product_name"], ())`` → one row per category;
    ``drill(df, ["category", "product_name"], ("Furniture",))`` → products of Furniture.
    """
    raise NotImplementedError("Fatim-Ezzehra")


def pivot(frame: pd.DataFrame, rows: str = "store_city", columns: str = "category") -> pd.DataFrame:
    """Net revenue (MAD) matrix with a ``Total`` row and column."""
    raise NotImplementedError("Fatim-Ezzehra")


def rank(frame: pd.DataFrame, by: str, metric: str = "net_revenue_cents", n: int = 10) -> pd.DataFrame:
    """Top ``n`` values of column ``by`` ranked by ``metric`` (descending), with a ``rank`` column."""
    raise NotImplementedError("Fatim-Ezzehra")


def low_margin_products(frame: pd.DataFrame, margin_threshold: float = 5.0) -> pd.DataFrame:
    """Products with margin_pct < threshold and units >= 75th percentile of units."""
    raise NotImplementedError("Fatim-Ezzehra")
