"""Generate ``reports/data_dictionary.md`` from ``retail_bi.contracts``.

Responsable : **Aicha** (branche ``aicha``), jours 5-6. Tâche Notion : « Script dictionnaire de données ».

À faire :
1. Pour chaque ``SourceSchema`` de ``contracts.SOURCES`` : un tableau Markdown
   (colonne, type, contrainte, clé). Les types et contraintes viennent de docs/06 §3 :
   créer un dictionnaire ``DESCRIPTIONS`` dans CE fichier (ne pas modifier contracts.py).
2. Ajouter le tableau des ``ReasonCode`` dans l'ordre de ``REASON_PRECEDENCE``.
3. Ajouter les tables de l'entrepôt (docs/diagrams/03-star-schema.puml).
4. Écrire le fichier avec ``encoding="utf-8"`` ; test : le fichier contient chaque colonne.
"""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Aicha : générer le dictionnaire de données")


if __name__ == "__main__":
    raise SystemExit(main())
