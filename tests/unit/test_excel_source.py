from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from retail_bi.errors import SourceMissingError, SourceSchemaError
from retail_bi.extract.excel_source import ExcelExtractor
from retail_bi.models import RunContext


def _ctx() -> RunContext:
    from retail_bi.config import load_config

    return RunContext(load_config(environ={}))


def test_reads_products_as_text(mini_sources: Path) -> None:
    result = ExcelExtractor(mini_sources / "products.xlsx").extract(_ctx())
    assert result.row_count > 0 and {"product_id", "unit_cost_mad"} <= set(result.columns)
    assert all(isinstance(v, str) for v in result.frame["unit_cost_mad"])


def test_missing_file_bad_column_and_bad_sheet(tmp_path: Path) -> None:
    with pytest.raises(SourceMissingError):
        ExcelExtractor(tmp_path / "none.xlsx").extract(_ctx())
    path = tmp_path / "p.xlsx"
    pd.DataFrame({"product_id": ["P001"]}).to_excel(path, sheet_name="products", index=False)
    with pytest.raises(SourceSchemaError, match="missing required"):
        ExcelExtractor(path).extract(_ctx())
    pd.DataFrame({"a": [1]}).to_excel(path, sheet_name="other", index=False)
    with pytest.raises(SourceSchemaError):
        ExcelExtractor(path).extract(_ctx())
