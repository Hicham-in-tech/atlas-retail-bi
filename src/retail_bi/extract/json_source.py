"""Stores read from a JSON file (imported data needs no running API)."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from retail_bi.contracts import STORES
from retail_bi.errors import SourceMissingError, SourceSchemaError
from retail_bi.extract.base import Extractor
from retail_bi.models import RunContext


class JsonStoresExtractor(Extractor):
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
            return pd.DataFrame(json.loads(self.path.read_text(encoding="utf-8"))["data"]).astype(str)
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceSchemaError(f"unexpected stores file {self.path}: {exc}") from exc
