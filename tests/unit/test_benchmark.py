from __future__ import annotations

import json
import runpy
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "benchmark.py"


def test_benchmark_writes_matching_measurements(tmp_path: Path) -> None:
    main = runpy.run_path(str(SCRIPT))["main"]
    assert main(["--sizes", "500", "--repeat", "1", "--out", str(tmp_path)]) == 0
    results = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
    assert results["finance"][0]["rows"] == 500 and results["csv"][0]["chunked"]["median_s"] > 0
    assert "Speed-up" in (tmp_path / "results.md").read_text(encoding="utf-8")
