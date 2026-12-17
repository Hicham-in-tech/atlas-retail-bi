"""Tests de scripts/reconcile_export.py (Sara) : totaux de la mini-fixture, calculés à la main."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "reconcile_export.py"


@pytest.fixture(scope="module")
def rec() -> ModuleType:
    spec = importlib.util.spec_from_file_location("reconcile_export", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _french_export(view: pd.DataFrame, path: Path) -> Path:
    """Same shape as the dashboard export: ';' separator, decimal comma, BOM, French headers."""
    out = pd.DataFrame({
        "Commande": view["order_id"], "Client": view["customer_id"], "Quantité": view["quantity"],
        "Chiffre d'affaires (MAD)": (view["net_revenue_cents"] / 100).round(2),
        "Coût (MAD)": (view["cost_cents"] / 100).round(2),
        "Marge brute (MAD)": (view["gross_profit_cents"] / 100).round(2),
    })
    path.write_bytes(out.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"))
    return path


def test_mini_fixture_totals(
    rec: ModuleType, mini_sales_view: pd.DataFrame, mini_expected: dict, tmp_path: Path
) -> None:
    export = _french_export(mini_sales_view, tmp_path / "export.csv")
    result = rec.reconcile(rec.read_export(export))
    totals = mini_expected["totals_cents"]
    assert result["net_revenue_cents"] == totals["net_revenue"] == 878460
    assert result["net_revenue_mad"] == "8784.60"
    assert result["cost_cents"] == totals["cost"]
    assert result["gross_profit_cents"] == totals["gross_profit"]  # contient des marges négatives
    assert result["orders"] == mini_expected["kpis_all"]["orders"] == 6
    assert result["units"] == mini_expected["kpis_all"]["units"] == 14
    assert result["active_customers"] == mini_expected["kpis_all"]["active_customers"]
    assert result["lines"] == 7
    assert result["identity_ok"] == 1


def test_english_columns_and_comma_separator(rec: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "plain.csv"
    path.write_text("order_id,customer_id,quantity,net_revenue,cost,gross_profit\n"
                    "O1,C1,2,10.50,4.00,6.50\nO1,C1,1,0.05,0.10,-0.05\n", encoding="utf-8")
    result = rec.reconcile(rec.read_export(path))
    assert (result["net_revenue_cents"], result["gross_profit_cents"]) == (1055, 645)
    assert (result["orders"], result["units"], result["active_customers"]) == (1, 3, 1)


def test_identity_failure_is_reported(rec: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "bad.csv"
    header = "order_id;customer_id;quantity;net_revenue;cost;gross_profit\n"
    path.write_text(header + "O1;C1;1;10,00;4,00;5,00\n", encoding="utf-8")
    assert rec.reconcile(rec.read_export(path))["identity_ok"] == 0
    assert rec.main([str(path)]) == 2


def test_missing_column_and_bad_amount(rec: ModuleType, tmp_path: Path) -> None:
    header = "order_id;customer_id;quantity;net_revenue;cost;gross_profit\n"
    path = tmp_path / "x.csv"
    path.write_text("order_id;quantity\nO1;1\n", encoding="utf-8")
    assert rec.main([str(path)]) == 1
    path.write_text(header + "O1;C1;1;abc;1,00;1,00\n", encoding="utf-8")
    assert rec.main([str(path)]) == 1
    assert rec.main([str(tmp_path / "absent.csv")]) == 1


def test_the_dashboard_export_reconciles_with_the_kpis(tmp_path, mini_sales_view) -> None:  # type: ignore[no-untyped-def]
    """End to end: the CSV the Quality page offers gives the same totals as the KPI cards."""
    import runpy
    import sys
    from pathlib import Path

    from retail_bi.analytics.exports import to_csv_fr
    from retail_bi.analytics.kpis import compute_kpis

    root = Path(__file__).resolve().parents[2]
    sys.path.insert(0, str(root / "dashboard"))
    from components.datasets import sales_lines

    path = tmp_path / "export.csv"
    path.write_bytes(to_csv_fr(sales_lines(mini_sales_view)))
    script = runpy.run_path(str(root / "scripts" / "reconcile_export.py"))
    totals = script["reconcile"](script["read_export"](path))
    kpis = compute_kpis(mini_sales_view)
    assert totals["net_revenue_mad"] == str(kpis["net_revenue"].value)
    assert (totals["orders"], totals["units"], totals["active_customers"]) == (
        kpis["orders"].value, kpis["units"].value, kpis["active_customers"].value)
