"""Customers SQLite extractor.

Responsable : **Aicha** (branche ``aicha``). Tâche Notion : « Aicha – Extracteur SQLite ».

À faire :
1. ``_read`` : fichier absent → ``SourceMissingError`` (ne pas laisser sqlite3 créer un fichier vide !).
2. Ouvrir en lecture seule : ``sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)``
   dans ``with contextlib.closing(...) as conn:``.
3. Lire ``SELECT * FROM customers`` (constante ``CUSTOMERS_TABLE``) avec ``pd.read_sql_query``,
   puis ``.astype(str)``.
4. Table absente (``pd.errors.DatabaseError`` / ``sqlite3.Error``) → ``SourceSchemaError``.
5. Écrire ``tests/unit/test_sqlite_source.py`` (cas normal, fichier absent, table absente).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from retail_bi.contracts import CUSTOMERS, CUSTOMERS_TABLE  # noqa: F401  (CUSTOMERS_TABLE: à utiliser)
from retail_bi.extract.base import Extractor
from retail_bi.models import RunContext


class SqliteExtractor(Extractor):
    schema = CUSTOMERS

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def location(self) -> str:
        return str(self.path)

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        raise NotImplementedError("Aicha : implémenter la lecture de customers.sqlite")
