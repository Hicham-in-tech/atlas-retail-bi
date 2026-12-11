"""Products Excel extractor.

Responsable : **Aicha** (branche ``aicha``). Tâche Notion : « Aicha – Extracteur Excel ».

À faire :
1. ``_read`` : vérifier que ``self.path`` existe, sinon lever ``SourceMissingError``.
2. Lire la feuille ``PRODUCTS_SHEET`` avec ``pd.read_excel(..., dtype=str, sheet_name=...)``.
3. Si la feuille n'existe pas (``ValueError``) → lever ``SourceSchemaError`` (avec ``from exc``).
4. Retourner le DataFrame. Ne pas convertir les types : tout reste en texte.
5. Écrire ``tests/unit/test_excel_source.py`` : cas normal (fixture ``mini_sources``),
   fichier absent, colonne manquante (``extract()`` doit lever ``SourceSchemaError``).
Modèle à suivre : ``csv_source.py``.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from retail_bi.contracts import PRODUCTS, PRODUCTS_SHEET  # noqa: F401  (PRODUCTS_SHEET: à utiliser)
from retail_bi.extract.base import Extractor
from retail_bi.models import RunContext


class ExcelExtractor(Extractor):
    schema = PRODUCTS

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def location(self) -> str:
        return str(self.path)

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        raise NotImplementedError("Aicha : implémenter la lecture de products.xlsx")
