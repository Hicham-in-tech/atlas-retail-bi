"""Read access to the PUBLISHED snapshot: read-only connection pinned to one immutable version file."""

from __future__ import annotations

import json
from pathlib import Path
from types import TracebackType
from typing import Any

import duckdb
import pandas as pd

from retail_bi.errors import PublicationError
from retail_bi.warehouse.publish import MANIFEST_NAME

SALES_VIEW_SQL = """
SELECT f.line_id, f.order_id, d.date, f.product_id, p.product_name, p.category,
       f.customer_id, c.customer_name, c.segment, c.city AS customer_city,
       f.store_id, s.store_name, s.city AS store_city, s.region AS store_region,
       f.quantity, f.unit_price_cents, CAST(f.discount_rate * 100 AS INTEGER) AS discount_pct,
       f.net_revenue_cents, f.cost_cents, f.gross_profit_cents
FROM fact_sales f
JOIN dim_date d USING (date_id)
JOIN dim_product p USING (product_id)
JOIN dim_customer c USING (customer_id)
JOIN dim_store s USING (store_id)
ORDER BY f.line_id
"""


def read_manifest(warehouse_dir: Path) -> dict[str, Any] | None:
    """The current manifest, or ``None`` when nothing has been published yet."""
    path = warehouse_dir / MANIFEST_NAME
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        raise PublicationError(f"{path} is not valid JSON: {exc}") from exc
    return data if isinstance(data, dict) else None


def read_publications(warehouse_dir: Path) -> list[dict[str, Any]]:
    """Publication history (``publications.jsonl``), newest first. Unreadable lines are skipped, never fatal."""
    path = Path(warehouse_dir) / "publications.jsonl"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    records: list[dict[str, Any]] = []
    for line in lines:
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            records.append(item)
    return records[::-1]


def read_quality_artifacts(
    warehouse_dir: Path, manifest: dict[str, Any]
) -> tuple[dict[str, Any] | None, pd.DataFrame | None]:
    """The quality report and the rejected sales lines of a snapshot (``None`` when not on disk)."""
    folder = (Path(warehouse_dir) / str(manifest.get("quality_report", ""))).resolve().parent
    report_path, rejected_path = folder / "quality_report.json", folder / "rejected_sales.parquet"
    report: dict[str, Any] | None = None
    if report_path.is_file():
        loaded = json.loads(report_path.read_text(encoding="utf-8"))
        report = loaded if isinstance(loaded, dict) else None
    rejected = pd.read_parquet(rejected_path) if rejected_path.is_file() else None
    return report, rejected

class WarehouseReader:
    """``with WarehouseReader(dir) as r: r.sales_view()``: always the snapshot named by ``current.json``."""

    def __init__(self, warehouse_dir: Path) -> None:
        self.warehouse_dir = Path(warehouse_dir)
        self.manifest: dict[str, Any] = {}
        self._con: duckdb.DuckDBPyConnection | None = None

    @property
    def snapshot_id(self) -> str:
        return str(self.manifest["snapshot_id"])

    def __enter__(self) -> WarehouseReader:
        manifest = read_manifest(self.warehouse_dir)
        if manifest is None:
            raise PublicationError(f"no published snapshot in {self.warehouse_dir}")
        db = self.warehouse_dir / str(manifest["db_file"])
        if not db.is_file():
            raise PublicationError(f"snapshot file listed in the manifest is missing: {db}")
        self.manifest = manifest
        self._con = duckdb.connect(str(db), read_only=True)
        return self

    def __exit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                 tb: TracebackType | None) -> None:
        if self._con is not None:
            self._con.close()
            self._con = None

    @property
    def con(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            raise PublicationError("reader is not open")
        return self._con

    def sales_view(self) -> pd.DataFrame:
        """Denormalized accepted fact rows (the shape every KPI and page expects)."""
        frame = self.con.execute(SALES_VIEW_SQL).fetchdf()
        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    def quality_report(self) -> dict[str, Any]:
        path = self.warehouse_dir / str(self.manifest.get("quality_report", ""))  # relative to warehouse dir
        try:
            return dict(json.loads(path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return {}

    def table_counts(self) -> dict[str, int]:
        return dict(self.manifest.get("row_counts", {}))
