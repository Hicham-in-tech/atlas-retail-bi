from __future__ import annotations

import runpy
from pathlib import Path

from retail_bi.contracts import SOURCES

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_data_dictionary.py"


def test_dictionary_lists_every_column(tmp_path: Path) -> None:
    out = tmp_path / "d.md"
    assert runpy.run_path(str(SCRIPT))["main"](["--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert all(f"`{column}`" in text for schema in SOURCES.values() for column in schema.columns)
