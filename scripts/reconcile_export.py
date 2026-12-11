"""Print the KPI totals of a CSV exported from the dashboard (acceptance demo helper).

Responsable : **Sara** (branche ``sara``), jours 3-4. Tâche Notion : « Script de réconciliation ».

Usage visé :
    python scripts/reconcile_export.py export.csv

À faire :
1. Lire le CSV avec ``pd.read_csv``. Colonnes attendues : order_id, customer_id, quantity,
   net_revenue (MAD, 2 décimales), cost, gross_profit.
2. Convertir les montants en centimes avec ``retail_bi.money.parse_cents`` (jamais de float !).
   Attention : gross_profit peut être négatif → gérer le signe « - » avant d'appeler parse_cents.
3. Afficher : lignes, revenu net (MAD), coût, profit, commandes distinctes, unités,
   clients actifs – même définitions que ``retail_bi.analytics.kpis``.
4. Exposer ``reconcile(frame) -> dict[str, int | str]`` pour les tests.
5. Test ``tests/unit/test_reconcile_export.py`` : construire un CSV à partir de
   ``mini_sales_view`` → revenu = 8784.60 MAD, commandes = 6, unités = 14 (voir expected.json).
"""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Sara : implémenter la réconciliation de l'export")


if __name__ == "__main__":
    raise SystemExit(main())
