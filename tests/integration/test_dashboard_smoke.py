"""The dashboard shell and every page render without an exception (demo data until Day 9)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from retail_bi.config import AppConfig
from retail_bi.warehouse.reader import read_manifest

pytestmark = pytest.mark.integration
DASHBOARD = Path(__file__).resolve().parents[2] / "dashboard"


def test_default_page_renders_kpis(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATLAS_WAREHOUSE_DIR", str(tmp_path / "empty"))  # nothing published -> demo data
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    labels = [m.label for m in at.metric]
    assert "Chiffre d'affaires net" in labels and len(labels) == 8
    assert next(m.value for m in at.metric if m.label == "Chiffre d'affaires net") == "8,8 k MAD"  # 8 784,60 MAD


def test_dashboard_reads_the_published_warehouse(
    small_generated: Path, make_cfg: Callable[..., AppConfig], monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.helpers import run_pipeline

    cfg = make_cfg(small_generated, "dirty")
    assert run_pipeline(cfg).status == "success"
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None
    monkeypatch.setenv("ATLAS_WAREHOUSE_DIR", str(cfg.path("warehouse")))
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    assert not at.warning  # no "demo data" banner
    assert manifest["snapshot_id"] in at.caption[0].value
    assert len(at.metric) == 8


def _render_page(dashboard: str, module: str, empty: bool) -> None:
    import importlib
    import sys
    from datetime import date

    sys.path.insert(0, dashboard)
    from components.context import PageContext

    from retail_bi.analytics.filters import FilterSpec, apply_filters
    from retail_bi.demo import build_mini_sales_view

    view = build_mini_sales_view()
    spec = FilterSpec(date(2026, 1, 1), date(2026, 1, 31)) if empty else FilterSpec(
        date(2025, 1, 1), date(2026, 11, 30))
    page = importlib.import_module(f"views.{module}")
    page.render(PageContext(apply_filters(view, spec), view, spec, "demo"))


@pytest.mark.parametrize("module", ["overview", "products", "stores", "customers", "quality"])
@pytest.mark.parametrize("empty", [False, True])
def test_every_page_renders(module: str, empty: bool) -> None:
    at = AppTest.from_function(_render_page, args=(str(DASHBOARD), module, empty), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    if empty:
        assert any("Aucune vente" in i.value for i in at.info)
