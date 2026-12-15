"""Print the KPI totals of a CSV exported from the dashboard (acceptance demo helper).

Responsable : **Sara** (branche ``sara``), jours 3-4. Tâche Notion : « Script de réconciliation ».

Usage :
    python scripts/reconcile_export.py export.csv

Le CSV vient de la page Exports / Qualité (``to_csv_fr`` : séparateur « ; », virgule décimale,
UTF-8 avec BOM, colonnes en français). Les colonnes techniques anglaises (``order_id``,
``net_revenue``...) sont aussi acceptées. Tous les montants sont convertis en centimes ENTIERS :
aucun ``float`` n'intervient dans les totaux.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from retail_bi.money import cents_to_decimal, parse_cents

# Nom logique -> noms de colonnes acceptés (export français d'abord, puis noms techniques).
COLUMN_ALIASES: dict[str, tuple[str, ...]] = {
    "order": ("Commande", "order_id"),
    "customer": ("customer_id", "Client", "customer_name"),
    "quantity": ("Quantité", "quantity"),
    "revenue": ("Chiffre d'affaires (MAD)", "net_revenue"),
    "cost": ("Coût (MAD)", "cost"),
    "profit": ("Marge brute (MAD)", "gross_profit"),
}


def read_export(path: Path) -> pd.DataFrame:
    """Read an exported CSV as text (never let pandas guess numeric types)."""
    first_line = path.read_text(encoding="utf-8-sig").splitlines()[0]
    sep = ";" if first_line.count(";") >= first_line.count(",") else ","
    return pd.read_csv(path, sep=sep, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def _column(frame: pd.DataFrame, logical: str) -> str:
    for name in COLUMN_ALIASES[logical]:
        if name in frame.columns:
            return name
    raise ValueError(f"colonne introuvable pour « {logical} » : une de {COLUMN_ALIASES[logical]} est attendue")


def _signed_cents(values: pd.Series, name: str) -> np.ndarray:
    """MAD strings (``"1299,99"``, ``"-0.05"``) -> signed int64 centimes. ``parse_cents`` refuses negatives,
    so the sign is split off first."""
    text = values.str.strip().str.replace(" ", "", regex=False).str.replace(" ", "", regex=False)
    text = text.str.replace(",", ".", regex=False)
    negative = text.str.startswith("-").to_numpy()
    cents, valid = parse_cents(text.str.lstrip("-"))
    if not valid.all():
        bad = values[~valid].iloc[0]
        raise ValueError(f"montant invalide dans « {name} » (ligne {int(np.argmin(valid)) + 2}) : {bad!r}")
    return np.where(negative, -cents, cents).astype(np.int64)


def reconcile(frame: pd.DataFrame) -> dict[str, int | str]:
    """Totals of an export, with the same definitions as ``retail_bi.analytics.kpis``."""
    revenue = _signed_cents(frame[_column(frame, "revenue")], "revenue")
    cost = _signed_cents(frame[_column(frame, "cost")], "cost")
    profit = _signed_cents(frame[_column(frame, "profit")], "profit")
    quantity = pd.to_numeric(frame[_column(frame, "quantity")], errors="raise").astype("int64")
    totals = {"net_revenue_cents": int(revenue.sum()), "cost_cents": int(cost.sum()),
              "gross_profit_cents": int(profit.sum())}
    return {
        "lines": len(frame),
        **totals,
        "net_revenue_mad": str(cents_to_decimal(totals["net_revenue_cents"])),
        "cost_mad": str(cents_to_decimal(totals["cost_cents"])),
        "gross_profit_mad": str(cents_to_decimal(totals["gross_profit_cents"])),
        "orders": int(frame[_column(frame, "order")].nunique()),
        "units": int(quantity.sum()),
        "active_customers": int(frame[_column(frame, "customer")].nunique()),
        # identité financière : CA - coût = marge, sur le total ET ligne par ligne
        "identity_ok": int(bool(np.array_equal(revenue - cost, profit))),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Totaux d'un CSV exporté depuis le dashboard.")
    parser.add_argument("csv", type=Path, help="fichier CSV exporté")
    args = parser.parse_args(argv)
    try:
        result = reconcile(read_export(args.csv))
    except (OSError, ValueError, IndexError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    print(f"Fichier              : {args.csv}")
    print(f"Lignes               : {result['lines']}")
    print(f"Revenu net (MAD)     : {result['net_revenue_mad']}")
    print(f"Coût (MAD)           : {result['cost_mad']}")
    print(f"Marge brute (MAD)    : {result['gross_profit_mad']}")
    print(f"Commandes distinctes : {result['orders']}")
    print(f"Unités               : {result['units']}")
    print(f"Clients actifs       : {result['active_customers']}")
    print(f"CA - coût = marge    : {'OK' if result['identity_ok'] else 'ÉCART'}")
    return 0 if result["identity_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
