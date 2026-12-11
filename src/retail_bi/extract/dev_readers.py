"""TEMPORARY dev readers: plain-file stand-ins for the Excel, SQLite and HTTP extractors.

They let the whole pipeline run today, before Aicha's ``ExcelExtractor`` / ``SqliteExtractor`` and
Noura's ``HttpExtractor`` are merged. They implement the same ``Extractor`` interface, so swapping is a
one-line change in ``pipeline.default_extractors``. Delete this module once the real extractors land.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd

from retail_bi.contracts import CUSTOMERS, CUSTOMERS_TABLE, PRODUCTS, PRODUCTS_SHEET, SOURCE_FILES, STORES
from retail_bi.errors import SourceMissingError, SourceSchemaError
from retail_bi.extract.base import Extractor
from retail_bi.models import RunContext


class DevExcelExtractor(Extractor):
    schema = PRODUCTS

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def location(self) -> str:
        return str(self.path)

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        if not self.path.is_file():
            raise SourceMissingError(f"products file not found: {self.path}")
        try:
            return pd.read_excel(self.path, sheet_name=PRODUCTS_SHEET, dtype=str, keep_default_na=False)
        except ValueError as exc:
            raise SourceSchemaError(f"cannot read sheet {PRODUCTS_SHEET!r} of {self.path}: {exc}") from exc


class DevSqliteExtractor(Extractor):
    schema = CUSTOMERS

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def location(self) -> str:
        return str(self.path)

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        if not self.path.is_file():
            raise SourceMissingError(f"customers database not found: {self.path}")
        try:
            with closing(sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True)) as conn:
                return pd.read_sql_query(f"SELECT * FROM {CUSTOMERS_TABLE}", conn).astype(str)
        except (sqlite3.Error, pd.errors.DatabaseError) as exc:
            raise SourceSchemaError(f"cannot read table {CUSTOMERS_TABLE!r} of {self.path}: {exc}") from exc


class DevFileStoresExtractor(Extractor):
    """Reads ``stores.json`` from disk instead of calling the local API."""

    schema = STORES

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    @property
    def location(self) -> str:
        return str(self.path)

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        if not self.path.is_file():
            raise SourceMissingError(f"stores file not found: {self.path}")
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
            return pd.DataFrame(payload["data"]).astype(str)
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise SourceSchemaError(f"{self.path} is not a stores payload: {exc}") from exc


def dev_source_files(source_dir: Path) -> dict[str, Path]:
    return {name: source_dir / file for name, file in SOURCE_FILES.items()}
