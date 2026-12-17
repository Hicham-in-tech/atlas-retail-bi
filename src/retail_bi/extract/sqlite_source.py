"""Customers SQLite extractor. Task owner: Aicha."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from retail_bi.contracts import CUSTOMERS, CUSTOMERS_TABLE
from retail_bi.errors import SourceMissingError, SourceSchemaError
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
        if not self.path.is_file():  # sqlite3 would silently create an empty database
            raise SourceMissingError(f"customers database not found: {self.path}")
        try:
            uri = f"{self.path.resolve().as_uri()}?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as conn:
                return pd.read_sql_query(f"SELECT * FROM {CUSTOMERS_TABLE}", conn).astype(str)
        except (sqlite3.Error, pd.errors.DatabaseError) as exc:
            raise SourceSchemaError(f"cannot read table {CUSTOMERS_TABLE!r} of {self.path}: {exc}") from exc
