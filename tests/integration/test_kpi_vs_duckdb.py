"""Two independent implementations must agree: pandas KPIs on the sales view vs plain SQL on the snapshot."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import duckdb
import pytest

from retail_bi.analytics.kpis import compute_kpis
from retail_bi.config import AppConfig
from retail_bi.warehouse.reader import WarehouseReader, read_manifest
from tests.helpers import run_pipeline

pytestmark = pytest.mark.integration


def test_pandas_kpis_equal_sql(small_generated: Path, make_cfg: Callable[..., AppConfig]) -> None:
    cfg = make_cfg(small_generated, "dirty")
    assert run_pipeline(cfg).status == "success"
    wh = cfg.path("warehouse")
    manifest = read_manifest(wh)
    assert manifest is not None
    with WarehouseReader(wh) as reader:
        kpis = compute_kpis(reader.sales_view())
    with duckdb.connect(str(wh / manifest["db_file"]), read_only=True) as con:
        row = con.execute(
            "SELECT sum(net_revenue_cents), sum(gross_profit_cents), count(DISTINCT order_id), sum(quantity), "
            "count(DISTINCT customer_id) FROM fact_sales"
        ).fetchone()
    assert row is not None
    revenue, profit, orders, units, customers = (int(v) for v in row)
    assert kpis["net_revenue"].value * 100 == revenue
    assert kpis["gross_profit"].value * 100 == profit
    assert kpis["orders"].value == orders
    assert kpis["units"].value == units
    assert kpis["active_customers"].value == customers
    assert revenue == manifest["totals_cents"]["net_revenue"]
