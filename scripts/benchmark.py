"""Benchmark: row-by-row Decimal baseline vs vectorized int64 finance; full vs chunked CSV read.

Responsable : **Sara** (branche ``sara``), jours 9-10. Tâche Notion : « Script de benchmark ».

Usage visé :
    python scripts/benchmark.py --sizes 50000 250000 --repeat 5 --out reports/benchmark

Méthode (docs/03 §6) :
- Données : générer des lignes valides avec ``numpy.random.default_rng(2026)`` (quantité 1..10,
  prix en centimes, remise en points de base) – pas besoin du générateur complet.
- Baseline : boucle ``for`` + ``retail_bi.money.line_net_cents_reference`` (Decimal).
- Vectorisé : ``retail_bi.money.net_revenue_cents`` sur les tableaux NumPy.
- Vérifier que les deux totaux sont IDENTIQUES (sinon lever une erreur).
- 1 essai d'échauffement + ``--repeat`` essais : médiane et minimum avec ``time.perf_counter``.
- Mémoire : ``tracemalloc`` (pic) ; secondaire : ``psutil.Process().memory_info().rss``.
- Lecture CSV : ``pd.read_csv`` complet vs ``CsvExtractor.iter_chunks`` (pic mémoire).
- Écrire ``results.json`` (+ machine, OS, versions Python/pandas/numpy) et ``results.md``.
Ne jamais inventer de chiffres : le rapport cite exactement ces fichiers.
"""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Sara : implémenter le benchmark")


if __name__ == "__main__":
    raise SystemExit(main())
