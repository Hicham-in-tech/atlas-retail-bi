"""The vectorised pipeline must reproduce, exactly, what the generator recorded at injection time."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import duckdb
import pandas as pd
import pytest

from retail_bi.config import AppConfig
from retail_bi.warehouse.reader import WarehouseReader, read_manifest
from tests.helpers import run_pipeline

pytestmark = pytest.mark.integration


def test_dirty_run_matches_oracle(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    result = run_pipeline(cfg)
    assert result.status == "success", result.to_dict()
    oracle = json.loads((small_generated / "dirty" / "expected_outcomes.json").read_text(encoding="utf-8"))

    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None
    recon = manifest["reconciliation"]
    for key in ("accepted", "cancelled", "duplicate_removed", "rejected"):
        assert recon[key] == oracle["reconciliation"][key], key
    assert manifest["totals_cents"] == oracle["financials_cents"]

    # row by row: every accepted fact line equals the Decimal-computed expected money
    expected = pd.read_csv(small_generated / "dirty" / "expected_rows.csv", dtype=str, keep_default_na=False)
    accepted = expected[expected["outcome"] == "accepted"].copy()
    accepted["line_id"] = accepted["line_id"].str.strip().str.upper()  # the oracle keeps the dirty spelling
    accepted = accepted.set_index("line_id").rename(
        columns={"net": "net_revenue_cents", "cost": "cost_cents", "profit": "gross_profit_cents"})
    with WarehouseReader(cfg.path("warehouse")) as reader:
        fact = reader.sales_view()
    assert len(fact) == len(accepted)
    got = fact.set_index("line_id")
    for col in ("net_revenue_cents", "cost_cents", "gross_profit_cents"):
        assert (got[col].astype("int64") == accepted.loc[got.index, col].astype("int64")).all(), col


def test_every_raw_line_is_in_exactly_one_outcome(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    run_pipeline(cfg)
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None
    r = manifest["reconciliation"]
    assert r["raw_lines"] == r["accepted"] + r["cancelled"] + r["duplicate_removed"] + r["rejected"]


def test_clean_run_has_no_rejections(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "clean")
    assert run_pipeline(cfg).status == "success"
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None and manifest["reconciliation"]["rejected"] == 0


def test_published_snapshot_is_internally_consistent(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    run_pipeline(cfg)
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None
    db = cfg.path("warehouse") / manifest["db_file"]
    with duckdb.connect(str(db), read_only=True) as con:
        orphans = con.execute(
            "SELECT count(*) FROM fact_sales f LEFT JOIN dim_product p USING(product_id) WHERE p.product_id IS NULL"
        ).fetchone()
        assert orphans == (0,)
        row = con.execute("SELECT sum(net_revenue_cents), sum(net_revenue) FROM fact_sales").fetchone()
        assert row is not None
        assert int(round(float(row[1]) * 100)) == int(row[0])
