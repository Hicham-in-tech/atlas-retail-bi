"""Tidy, French-labelled tables built from the filtered sales view. Owner: Hicham.

One definition per table, reused by the on-screen "Voir les données", the CSV/Excel exports and the printable
report, so the numbers a user downloads are exactly the numbers they saw. Amounts are MAD (cents / 100).
"""

from __future__ import annotations

import pandas as pd

from components import ui

REVENUE, PROFIT = "Chiffre d'affaires (MAD)", "Marge brute (MAD)"


def _mad(cents: pd.Series) -> pd.Series:
    return (cents / 100).round(2)


def _rate(num: pd.Series, den: pd.Series) -> pd.Series:
    return (num * 100 / den.where(den > 0)).round(1)


def _summary(frame: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    grouped = frame.groupby(keys).agg(revenue=("net_revenue_cents", "sum"), profit=("gross_profit_cents", "sum"),
                                      orders=("order_id", "nunique"), units=("quantity", "sum")).reset_index()
    total = grouped["revenue"].sum() or 1
    grouped["share"] = (grouped["revenue"] * 100 / total).round(1)
    grouped["margin"] = _rate(grouped["profit"], grouped["revenue"])
    grouped["aov"] = _mad(grouped["revenue"] / grouped["orders"].where(grouped["orders"] > 0))
    grouped[REVENUE], grouped[PROFIT] = _mad(grouped["revenue"]), _mad(grouped["profit"])
    return grouped.sort_values(REVENUE, ascending=False)


_NAMES = {"share": "Part du CA (%)", "margin": "Taux de marge (%)", "orders": "Commandes", "units": "Unités",
          "aov": "Panier moyen (MAD)"}


def _finish(frame: pd.DataFrame, lead: dict[str, str], columns: list[str]) -> pd.DataFrame:
    return frame.rename(columns={**lead, **_NAMES})[[*lead.values(), *columns]].reset_index(drop=True)


def store_table(frame: pd.DataFrame) -> pd.DataFrame:
    return _finish(_summary(frame, ["store_name", "store_city"]), {"store_name": "Magasin", "store_city": "Ville"},
                   [REVENUE, "Part du CA (%)", "Taux de marge (%)", "Commandes", "Unités", "Panier moyen (MAD)"])


def city_table(frame: pd.DataFrame) -> pd.DataFrame:
    return _finish(_summary(frame, ["store_city"]), {"store_city": "Ville"},
                   [REVENUE, "Part du CA (%)", PROFIT, "Taux de marge (%)", "Commandes"])


def category_table(frame: pd.DataFrame) -> pd.DataFrame:
    out = _summary(frame, ["category"])
    out["category"] = out["category"].map(ui.fr_category)
    return _finish(out, {"category": "Catégorie"}, [REVENUE, "Part du CA (%)", PROFIT, "Taux de marge (%)", "Unités"])


def segment_table(frame: pd.DataFrame) -> pd.DataFrame:
    out = _summary(frame, ["segment"])
    out["segment"] = out["segment"].map(ui.fr_segment)
    return _finish(out, {"segment": "Segment"},
                   [REVENUE, "Part du CA (%)", "Taux de marge (%)", "Commandes", "Panier moyen (MAD)"])


def product_table(frame: pd.DataFrame) -> pd.DataFrame:
    out = _summary(frame, ["product_id", "product_name", "category"])
    out["category"] = out["category"].map(ui.fr_category)
    return _finish(out, {"product_id": "Réf.", "product_name": "Produit", "category": "Catégorie"},
                   [REVENUE, PROFIT, "Taux de marge (%)", "Unités"])


def customer_table(frame: pd.DataFrame, top: int = 100) -> pd.DataFrame:
    out = _summary(frame, ["customer_id", "customer_name", "segment"]).head(top)
    out["segment"] = out["segment"].map(ui.fr_segment)
    return _finish(out, {"customer_id": "Réf.", "customer_name": "Client", "segment": "Segment"},
                   [REVENUE, "Commandes", "Panier moyen (MAD)"])


def monthly_table(series: pd.DataFrame) -> pd.DataFrame:
    """From ``monthly_series``: French month, MAD amounts, growth (N/A shown as an empty cell)."""
    out = pd.DataFrame({
        "Mois": [ui.fr_month(m) for m in series["month"].astype(str)],
        REVENUE: _mad(series["net_revenue_cents"]),
        PROFIT: _mad(series["gross_profit_cents"]),
        "Commandes": series["orders"],
        "Croissance m/m (%)": [None if v is None else float(v) for v in series["mom_pct"]],
        "Mois partiel": ["Oui" if p else "Non" for p in series["partial"]],
    })
    out["Taux de marge (%)"] = _rate(series["gross_profit_cents"], series["net_revenue_cents"])
    return out[["Mois", REVENUE, PROFIT, "Taux de marge (%)", "Commandes", "Croissance m/m (%)", "Mois partiel"]]


def sales_lines(frame: pd.DataFrame, public: bool = False) -> pd.DataFrame:
    """Line-level export: every accepted sales line of the selection with readable names."""
    out = pd.DataFrame({
        "Ligne": frame["line_id"], "Commande": frame["order_id"], "Date": frame["date"].dt.strftime("%d/%m/%Y"),
        "Magasin": frame["store_name"], "Ville": frame["store_city"], "Produit": frame["product_name"],
        "Catégorie": frame["category"].map(ui.fr_category), "customer_id": frame["customer_id"],
        "Client": frame["customer_name"], "Segment": frame["segment"].map(ui.fr_segment), "Quantité": frame["quantity"],
    })
    if "unit_price_cents" in frame:  # absent from the demo view
        out["Prix unitaire (MAD)"] = _mad(frame["unit_price_cents"])
        out["Remise (%)"] = frame["discount_pct"]
    out[REVENUE] = _mad(frame["net_revenue_cents"])
    out["Coût (MAD)"] = _mad(frame["cost_cents"])
    out[PROFIT] = _mad(frame["gross_profit_cents"])
    return out.drop(columns="Client") if public else out
