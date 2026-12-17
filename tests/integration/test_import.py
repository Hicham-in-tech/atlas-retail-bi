"""Imports go through the real pipeline: check, publish, undo, and file formats."""

from __future__ import annotations

import io
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from retail_bi.config import AppConfig
from retail_bi.contracts import SALES
from retail_bi.errors import SourceSchemaError
from retail_bi.ingest import readers, service, sources
from retail_bi.models import RunContext
from retail_bi.warehouse.reader import read_manifest
from tests.helpers import run_pipeline

pytestmark = pytest.mark.integration
PERIOD = (date(2025, 1, 1), date(2026, 11, 30))


@pytest.fixture
def cfg(tmp_path: Path, small_generated: Path, make_cfg: Callable[..., AppConfig]) -> AppConfig:
    shutil.copytree(small_generated, tmp_path / "source")
    cfg = make_cfg(tmp_path / "source", "dirty")
    assert run_pipeline(cfg).status == "success"
    return cfg


def _sale(line: str, product: str = "P001") -> dict[str, str]:
    return {"line_id": line, "order_id": "O9000001", "order_date": "2026-11-30", "product_id": product,
            "customer_id": "C0001", "store_id": "S01", "quantity": "2", "unit_price_mad": "499.00",
            "discount_rate": "0.05", "status": "completed"}


def _accepted(cfg: AppConfig) -> int:
    manifest = read_manifest(cfg.path("warehouse"))
    assert manifest is not None
    return int(manifest["reconciliation"]["accepted"])


def test_check_changes_nothing_then_publish_and_undo(cfg: AppConfig) -> None:
    before, total = read_manifest(cfg.path("warehouse")), _accepted(cfg)
    batch = {"sales": service.Batch(pd.DataFrame([_sale("L90000001"), _sale("L90000002", "P999")]))}
    result = service.check(cfg, batch, PERIOD, "tester")
    assert result.ok, result.error
    assert result.rejected.to_dict("records") == [{"source": "sales", "id": "L90000002",
                                                   "reason_code": "UNKNOWN_PRODUCT"}]
    assert read_manifest(cfg.path("warehouse")) == before and sources.active_version(cfg) is None

    service.publish(cfg, result.version)
    assert _accepted(cfg) == total + 1
    assert sources.active_version(cfg) == result.version
    assert RunContext(cfg).active_dataset == "imported"  # a scheduled run keeps the imported data
    assert RunContext(cfg, dataset="clean").active_dataset == "clean"

    service.undo_last(cfg)
    assert _accepted(cfg) == total and sources.active_version(cfg) is None


def test_bad_replacement_is_refused_and_keeps_the_data(cfg: AppConfig) -> None:
    batch = {"sales": service.Batch(pd.DataFrame([_sale("L90000001", "P999")]), service.REPLACE)}
    result = service.check(cfg, batch, PERIOD, "tester")
    assert not result.ok and result.error
    assert sources.active_version(cfg) is None
    assert not (cfg.path("imports") / "versions" / result.version).exists()


def test_publish_is_refused_when_data_moved_since_the_check(cfg: AppConfig) -> None:
    first = service.check(cfg, {"sales": service.Batch(pd.DataFrame([_sale("L90000001")]))}, PERIOD, "a")
    second = service.check(cfg, {"sales": service.Batch(pd.DataFrame([_sale("L90000002")]))}, PERIOD, "b")
    service.publish(cfg, first.version)
    with pytest.raises(service.ImportRefusedError):
        service.publish(cfg, second.version)


def test_french_csv_excel_json_and_sqlite_are_read(tmp_path: Path) -> None:
    french = ("id_ligne;id_commande;date;id_produit;id_client;id_magasin;quantite;prix_unitaire;remise;statut\n"
              "L90000001;O9000001;30/11/2026;P001;C0001;S01;2;1 499,50;0,05;completed\n")
    frame = readers.read_table(french.encode("cp1252"), "ventes.csv")
    mapped = readers.apply_mapping(frame, SALES, readers.suggest_mapping(list(frame.columns), SALES))
    assert mapped.iloc[0].to_dict() == {**_sale("L90000001"), "unit_price_mad": "1499.50"}

    book = io.BytesIO()
    pd.DataFrame({"a": [1]}).to_excel(book, sheet_name="ventes", index=False)
    assert readers.list_tables(book.getvalue(), "f.xlsx") == ["ventes"]
    assert readers.read_table(b'{"data": [{"a": 1}]}', "f.json").to_dict("records") == [{"a": "1"}]

    path = tmp_path / "f.sqlite"
    with closing(sqlite3.connect(path)) as conn:
        pd.DataFrame({"a": ["x"]}).to_sql("t", conn, index=False)
        conn.commit()
    assert readers.read_table(path.read_bytes(), "f.db").to_dict("records") == [{"a": "x"}]


def test_unreadable_files_and_dangerous_addresses_are_refused() -> None:
    with pytest.raises(SourceSchemaError):
        readers.read_table(b"not a workbook", "f.xlsx")
    with pytest.raises(SourceSchemaError):
        readers.check_url("file:///etc/passwd", allow_private=True)
    with pytest.raises(SourceSchemaError):
        readers.check_url("http://169.254.169.254/latest", allow_private=True)
    with pytest.raises(SourceSchemaError):
        readers.check_url("http://127.0.0.1:8000", allow_private=False)
