"""Sales CSV extractor with a chunked generator (keeps memory bounded on large files)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pandas as pd

from retail_bi.contracts import SALES, SOURCE_ROW
from retail_bi.errors import SourceMissingError, SourceSchemaError
from retail_bi.extract.base import Extractor, normalize_column_name
from retail_bi.models import RunContext


class CsvExtractor(Extractor):
    schema = SALES

    def __init__(self, path: Path, chunksize: int = 20_000) -> None:
        if chunksize <= 0:
            raise ValueError("chunksize must be positive")
        self.path = Path(path)
        self.chunksize = chunksize

    @property
    def location(self) -> str:
        return str(self.path)

    def iter_chunks(self) -> Iterator[pd.DataFrame]:
        """Yield string-typed chunks with a 1-based ``source_row_number`` lineage column.

        The header is checked on the first chunk, so a wrong file fails before it is fully read.
        """
        if not self.path.is_file():
            raise SourceMissingError(f"sales file not found: {self.path}")
        offset = 0
        try:
            reader = pd.read_csv(
                self.path,
                dtype=str,
                keep_default_na=False,
                chunksize=self.chunksize,
                encoding="utf-8",
            )
            with reader:
                for chunk in reader:
                    chunk = chunk.rename(columns=normalize_column_name)
                    if offset == 0:
                        self.check_schema(chunk)
                    chunk[SOURCE_ROW] = range(offset + 1, offset + len(chunk) + 1)
                    offset += len(chunk)
                    yield chunk
        except pd.errors.EmptyDataError as exc:
            raise SourceSchemaError(f"sales file is empty: {self.path}") from exc
        except (pd.errors.ParserError, UnicodeDecodeError) as exc:
            raise SourceSchemaError(f"cannot parse {self.path}: {exc}") from exc

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        chunks = list(self.iter_chunks())
        if not chunks:  # header only
            return pd.DataFrame(columns=[*SALES.columns, SOURCE_ROW])
        return pd.concat(chunks, ignore_index=True)
