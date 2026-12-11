"""Extractor interface (template method) shared by the four source adapters.

``extract()`` is fixed: read → normalize column names → check schema → wrap in ``ExtractResult``.
Subclasses implement only ``_read()``. Every value must be returned as **text** (``dtype=str``),
because typing is the transform stage's job (ADR-06).
"""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import ClassVar

import pandas as pd

from retail_bi.contracts import SourceSchema
from retail_bi.errors import SourceSchemaError
from retail_bi.logging_utils import get_logger
from retail_bi.models import RunContext

_NON_WORD = re.compile(r"[^0-9a-z]+")


def normalize_column_name(name: object) -> str:
    """``' Unit Price-MAD '`` → ``'unit_price_mad'``."""
    return _NON_WORD.sub("_", str(name).strip().lower()).strip("_")


@dataclass(frozen=True, slots=True)
class ExtractResult:
    """A source read into memory, with lineage metadata."""

    source: str
    frame: pd.DataFrame
    location: str
    extracted_at: datetime

    @property
    def row_count(self) -> int:
        return len(self.frame)

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(str(c) for c in self.frame.columns)


class Extractor(ABC):
    """Base class of every source adapter (Strategy pattern + Template Method)."""

    schema: ClassVar[SourceSchema]

    @property
    def name(self) -> str:
        return self.schema.name

    @property
    @abstractmethod
    def location(self) -> str:
        """Human-readable origin (file path or URL), stored in snapshot metadata."""

    @abstractmethod
    def _read(self, ctx: RunContext) -> pd.DataFrame:
        """Return the raw source as a DataFrame of strings. Raise ExtractionError subclasses."""

    def extract(self, ctx: RunContext) -> ExtractResult:
        frame = self._read(ctx)
        frame = frame.rename(columns=normalize_column_name)
        self.check_schema(frame)
        get_logger("extract").info(
            "source_extracted", extra={"source": self.name, "rows_out": len(frame)}
        )
        return ExtractResult(self.name, frame, self.location, datetime.now(UTC))

    def check_schema(self, frame: pd.DataFrame) -> None:
        missing = self.schema.required - {str(c) for c in frame.columns}
        if missing:
            raise SourceSchemaError(
                f"{self.name}: missing required column(s) {sorted(missing)} in {self.location}"
            )
