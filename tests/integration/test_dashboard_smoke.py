"""The dashboard shell and every page render without an exception (demo data until Day 9)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from retail_bi.config import AppConfig
from retail_bi.warehouse.reader import read_manifest

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _no_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests cover the pages; the login has its own tests."""
    monkeypatch.setenv("RETAIL_BI__DASHBOARD__AUTH_ENABLED", "false")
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


def _render_page(dashboard: str, module: str, empty: bool, warehouse: str = "", compare: str = "previous") -> None:
    import importlib
    import sys
    from datetime import date
    from pathlib import Path

    sys.path.insert(0, dashboard)
    from components.context import PageContext

    from retail_bi.analytics.filters import FilterSpec, apply_filters
    from retail_bi.demo import build_mini_sales_view

    view = build_mini_sales_view()
    spec = FilterSpec(date(2026, 1, 1), date(2026, 1, 31)) if empty else FilterSpec(
        date(2025, 1, 1), date(2026, 11, 30))
    page = importlib.import_module(f"views.{module}")
    page.render(PageContext(apply_filters(view, spec), view, spec, "demo", compare=compare,
                            warehouse_dir=Path(warehouse) if warehouse else None))


@pytest.mark.parametrize("module", ["overview", "products", "stores", "customers", "quality", "exports"])
@pytest.mark.parametrize("empty", [False, True])
def test_every_page_renders(module: str, empty: bool) -> None:
    at = AppTest.from_function(_render_page, args=(str(DASHBOARD), module, empty), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    if empty:
        assert any("Aucune vente" in i.value for i in at.info)


@pytest.mark.parametrize("compare", ["previous", "year", "none"])
def test_overview_renders_in_every_comparison_mode(compare: str) -> None:
    at = AppTest.from_function(_render_page, args=(str(DASHBOARD), "overview", False, "", compare), default_timeout=60).run()
    assert not at.exception, [e.value for e in at.exception]
    assert len(at.metric) == 8 and [t.label for t in at.tabs] == ["Synthèse", "Comparaison", "Projection et objectif"]
    if compare == "none":
        assert any("Aucune comparaison" in i.value for i in at.info)
        assert all(m.delta == "" or m.delta is None for m in at.metric)


def test_exports_page_lists_history_and_rejected_lines(
    small_generated: Path, make_cfg: Callable[..., AppConfig]
) -> None:
    from tests.helpers import run_pipeline

    cfg = make_cfg(small_generated, "dirty")
    assert run_pipeline(cfg).status == "success"
    at = AppTest.from_function(
        _render_page, args=(str(DASHBOARD), "exports", False, str(cfg.path("warehouse"))), default_timeout=120).run()
    assert not at.exception, [e.value for e in at.exception]
    headers = [s.value for s in at.subheader]
    assert {"Rapport et classeur", "Lignes rejetées", "Historique des publications"} <= set(headers)


@pytest.mark.parametrize(("scale", "px"), [("Normal", "16px"), ("Grand", "18px"), ("Très grand", "21px")])
def test_text_size_preference_scales_the_whole_ui(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, scale: str, px: str) -> None:
    monkeypatch.setenv("ATLAS_WAREHOUSE_DIR", str(tmp_path / "empty"))
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=60)
    at.session_state["a11y_scale"] = scale
    at.session_state["a11y_contrast"] = True
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    css = next(m.value for m in at.markdown if "<style>" in m.value)
    assert f"font-size: {px}" in css and "#000000" in css


def test_shared_link_restores_the_filters(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ATLAS_WAREHOUSE_DIR", str(tmp_path / "empty"))
    at = AppTest.from_file(str(DASHBOARD / "app.py"), default_timeout=60)
    at.query_params["du"] = "2025-02-01"
    at.query_params["au"] = "2025-02-28"
    at.query_params["cmp"] = "year"
    at.run()
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["f_dates"] == (date(2025, 2, 1), date(2025, 2, 28))
    assert at.session_state["f_compare"] == "year"
