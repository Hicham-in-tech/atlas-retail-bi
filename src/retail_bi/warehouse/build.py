"""Build one versioned DuckDB star schema from the processed Parquet tables (full refresh, ADR-08).

Money is stored twice: ``*_cents BIGINT`` (exact source of truth) and the brief's ``DECIMAL(18,2)`` MAD
columns, derived by exact decimal multiplication (never a float division).
"""

from __future__ import annotations

from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb

from retail_bi.errors import PublicationError

PROCESSED_TABLES = ("dim_date", "dim_product", "dim_customer", "dim_store", "fact_sales")

DDL = """
CREATE TABLE dim_date (
    date_id INTEGER PRIMARY KEY, date DATE NOT NULL, year SMALLINT NOT NULL, quarter TINYINT NOT NULL,
    month TINYINT NOT NULL, day TINYINT NOT NULL, weekday TINYINT NOT NULL, year_month VARCHAR NOT NULL,
    month_name VARCHAR NOT NULL, weekday_name VARCHAR NOT NULL, is_weekend BOOLEAN NOT NULL);
CREATE TABLE dim_product (
    product_id VARCHAR PRIMARY KEY, product_name VARCHAR NOT NULL, category VARCHAR NOT NULL,
    unit_cost_mad DECIMAL(12,2) NOT NULL, unit_cost_cents BIGINT NOT NULL);
CREATE TABLE dim_customer (
    customer_id VARCHAR PRIMARY KEY, customer_name VARCHAR NOT NULL, segment VARCHAR NOT NULL,
    city VARCHAR NOT NULL);
CREATE TABLE dim_store (
    store_id VARCHAR PRIMARY KEY, store_name VARCHAR NOT NULL, city VARCHAR NOT NULL, region VARCHAR NOT NULL);
CREATE TABLE fact_sales (
    line_id VARCHAR PRIMARY KEY, order_id VARCHAR NOT NULL,
    date_id INTEGER NOT NULL REFERENCES dim_date(date_id),
    product_id VARCHAR NOT NULL REFERENCES dim_product(product_id),
    customer_id VARCHAR NOT NULL REFERENCES dim_customer(customer_id),
    store_id VARCHAR NOT NULL REFERENCES dim_store(store_id),
    quantity INTEGER NOT NULL, unit_price_mad DECIMAL(12,2) NOT NULL, discount_rate DECIMAL(4,2) NOT NULL,
    unit_cost_mad DECIMAL(12,2) NOT NULL, net_revenue DECIMAL(18,2) NOT NULL, cost DECIMAL(18,2) NOT NULL,
    gross_profit DECIMAL(18,2) NOT NULL, unit_price_cents BIGINT NOT NULL, unit_cost_cents BIGINT NOT NULL,
    net_revenue_cents BIGINT NOT NULL, cost_cents BIGINT NOT NULL, gross_profit_cents BIGINT NOT NULL,
    run_id VARCHAR NOT NULL);
CREATE TABLE meta_run (
    run_id VARCHAR PRIMARY KEY, dataset VARCHAR, created_at TIMESTAMP, raw_lines INTEGER, accepted INTEGER,
    cancelled INTEGER, duplicate_removed INTEGER, rejected INTEGER, net_revenue_cents BIGINT, cost_cents BIGINT,
    gross_profit_cents BIGINT);
"""

#: exact cents -> MAD: DECIMAL(18,0) * 0.01 is exact decimal arithmetic
_MAD = "CAST(CAST({col} AS DECIMAL(18,0)) * 0.01 AS DECIMAL({p},2))"


def _lit(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def build_snapshot(processed_dir: Path, db_path: Path, run_id: str, dataset: str, recon: dict[str, Any],
                   financials: dict[str, int]) -> None:
    """Create ``db_path`` (must not exist) from ``processed_dir``. Closes the connection before returning."""
    if db_path.exists():
        raise PublicationError(f"snapshot file already exists: {db_path}")
    missing = [t for t in PROCESSED_TABLES if not (processed_dir / f"{t}.parquet").is_file()]
    if missing:
        raise PublicationError(f"processed tables missing: {missing}")
    db_path.parent.mkdir(parents=True, exist_ok=True)
    src = {t: _lit(processed_dir / f"{t}.parquet") for t in PROCESSED_TABLES}
    try:
        with closing(duckdb.connect(str(db_path))) as con:
            con.execute(DDL)
            con.execute(f"INSERT INTO dim_date SELECT date_id, CAST(date AS DATE), year, quarter, month, day, "
                        f"weekday, year_month, month_name, weekday_name, is_weekend "
                        f"FROM read_parquet({src['dim_date']})")
            con.execute("INSERT INTO dim_product SELECT product_id, product_name, category, "
                        f"{_MAD.format(col='unit_cost_cents', p=12)}, unit_cost_cents "
                        f"FROM read_parquet({src['dim_product']})")
            con.execute("INSERT INTO dim_customer SELECT customer_id, customer_name, segment, city "
                        f"FROM read_parquet({src['dim_customer']})")
            con.execute(f"INSERT INTO dim_store SELECT store_id, store_name, city, region "
                        f"FROM read_parquet({src['dim_store']})")
            con.execute(
                "INSERT INTO fact_sales SELECT line_id, order_id, date_id, product_id, customer_id, store_id, "
                "CAST(quantity AS INTEGER), "
                f"{_MAD.format(col='unit_price_cents', p=12)}, "
                "CAST(CAST(discount_bp AS DECIMAL(9,0)) * 0.0001 AS DECIMAL(4,2)), "
                f"{_MAD.format(col='unit_cost_cents', p=12)}, "
                f"{_MAD.format(col='net_revenue_cents', p=18)}, {_MAD.format(col='cost_cents', p=18)}, "
                f"{_MAD.format(col='gross_profit_cents', p=18)}, unit_price_cents, unit_cost_cents, "
                f"net_revenue_cents, cost_cents, gross_profit_cents, '{run_id}' "
                f"FROM read_parquet({src['fact_sales']}) ORDER BY line_id")
            con.execute("INSERT INTO meta_run VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        [run_id, dataset, datetime.now(UTC).replace(tzinfo=None), recon["raw_lines"],
                         recon["accepted"], recon["cancelled"], recon["duplicate_removed"], recon["rejected"],
                         financials["net_revenue"], financials["cost"], financials["gross_profit"]])
            con.execute("CHECKPOINT")
    except duckdb.Error as exc:
        db_path.unlink(missing_ok=True)
        raise PublicationError(f"DuckDB build failed: {exc}") from exc
