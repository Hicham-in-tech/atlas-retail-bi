from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from retail_bi.config import load_config
from retail_bi.errors import SnapshotExistsError, SourceMissingError, SourceSchemaError
from retail_bi.extract import CsvExtractor, normalize_column_name, write_snapshot
from retail_bi.models import RunContext, new_run_id


@pytest.fixture
def ctx(tmp_path: Path) -> RunContext:
    cfg = load_config(overrides={"project": {"root": str(tmp_path)}}, environ={})
    return RunContext(config=cfg, dataset="clean")


def test_normalize_column_name() -> None:
    assert normalize_column_name(" Unit Price-MAD ") == "unit_price_mad"


def test_run_id_format() -> None:
    assert len(new_run_id()) == len("20261211T060000Z-a1b2c3")


def test_chunks_are_strings_with_lineage(mini_dir: Path) -> None:
    extractor = CsvExtractor(mini_dir / "sales.csv", chunksize=10)
    chunks = list(extractor.iter_chunks())
    assert [len(c) for c in chunks] == [10, 10, 8]
    full = pd.concat(chunks, ignore_index=True)
    assert full["source_row_number"].tolist() == list(range(1, 29))
    assert full.loc[17, "quantity"] == "2.5"  # kept as text for the quality rules
    assert full.loc[13, "order_date"] == ""  # missing date preserved, not NaN
    assert full.loc[27, "line_id"] == " l00000026 "  # raw noise preserved


def test_extract_and_snapshot_are_immutable(mini_dir: Path, ctx: RunContext) -> None:
    result = CsvExtractor(mini_dir / "sales.csv").extract(ctx)
    assert result.row_count == 28
    info = write_snapshot(result, ctx)
    assert info.path.is_file() and info.meta_path.is_file()
    assert pd.read_parquet(info.path).shape == (28, 11)
    with pytest.raises(SnapshotExistsError):
        write_snapshot(result, ctx)


def test_missing_file_and_bad_schema(tmp_path: Path, ctx: RunContext) -> None:
    with pytest.raises(SourceMissingError):
        CsvExtractor(tmp_path / "nope.csv").extract(ctx)
    bad = tmp_path / "bad.csv"
    bad.write_text("line_id,quantity\nL00000001,1\n", encoding="utf-8")
    with pytest.raises(SourceSchemaError, match="missing required column"):
        CsvExtractor(bad).extract(ctx)
    empty = tmp_path / "empty.csv"
    empty.write_text("", encoding="utf-8")
    with pytest.raises(SourceSchemaError):
        CsvExtractor(empty).extract(ctx)
