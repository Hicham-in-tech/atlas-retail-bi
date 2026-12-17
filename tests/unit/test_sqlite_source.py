from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from retail_bi.config import load_config
from retail_bi.errors import SourceMissingError, SourceSchemaError
from retail_bi.extract.sqlite_source import SqliteExtractor
from retail_bi.models import RunContext


def _ctx() -> RunContext:
    return RunContext(load_config(environ={}))


def test_reads_customers_as_text(mini_sources: Path) -> None:
    result = SqliteExtractor(mini_sources / "customers.sqlite").extract(_ctx())
    assert result.row_count > 0 and "segment" in result.columns


def test_missing_file_is_not_created_and_missing_table_fails(tmp_path: Path) -> None:
    path = tmp_path / "c.sqlite"
    with pytest.raises(SourceMissingError):
        SqliteExtractor(path).extract(_ctx())
    assert not path.exists()
    with closing(sqlite3.connect(path)) as conn:
        conn.execute("CREATE TABLE other (a TEXT)")
        conn.commit()
    with pytest.raises(SourceSchemaError):
        SqliteExtractor(path).extract(_ctx())
