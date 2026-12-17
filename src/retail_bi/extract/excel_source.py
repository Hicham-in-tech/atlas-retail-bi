"""Products Excel extractor. Task owner: Aicha."""

from __future__ import annotations

from pathlib import Path
from zipfile import BadZipFile

import pandas as pd

from retail_bi.contracts import PRODUCTS, PRODUCTS_SHEET
from retail_bi.errors import SourceMissingError, SourceSchemaError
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
        if not self.path.is_file():
            raise SourceMissingError(f"products file not found: {self.path}")
        try:
            return pd.read_excel(self.path, sheet_name=PRODUCTS_SHEET, dtype=str, keep_default_na=False)
        except (ValueError, BadZipFile, OSError) as exc:
            raise SourceSchemaError(f"cannot read sheet {PRODUCTS_SHEET!r} of {self.path}: {exc}") from exc
