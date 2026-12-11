"""Validate a STAGED snapshot (read-only) before it may be published (docs/02 section 4, step 5)."""

from __future__ import annotations

import hashlib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import duckdb

from retail_bi.errors import PublicationError

_HASH_COLUMNS = ("line_id", "order_id", "date_id", "product_id", "customer_id", "store_id", "quantity",
                 "unit_price_cents", "unit_cost_cents", "net_revenue_cents", "cost_cents", "gross_profit_cents")


@dataclass(frozen=True)
class StagedSummary:
    row_counts: dict[str, int]
    totals_cents: dict[str, int]
    fact_content_sha256: str
    coverage: dict[str, str]


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> int:
    row = con.execute(sql).fetchone()
    return int(row[0]) if row and row[0] is not None else 0


def fact_content_hash(con: duckdb.DuckDBPyConnection) -> str:
    """Hash of the fact content sorted by ``line_id``; excludes ``run_id`` so identical inputs hash equal."""
    frame = con.execute(f"SELECT {', '.join(_HASH_COLUMNS)} FROM fact_sales ORDER BY line_id").fetchdf()
    return hashlib.sha256(frame.to_csv(index=False, lineterminator="\n").encode("utf-8")).hexdigest()


def check_snapshot(db_path: Path, expected_counts: dict[str, int], expected_totals: dict[str, int],
                   expected_days: int) -> StagedSummary:
    """Raise ``PublicationError`` listing every failed check, else return the staged summary."""
    failures: list[str] = []
    with closing(duckdb.connect(str(db_path), read_only=True)) as con:
        counts = {t: _scalar(con, f"SELECT count(*) FROM {t}") for t in
                  ("dim_date", "dim_product", "dim_customer", "dim_store", "fact_sales")}
        for table, want in expected_counts.items():
            if counts[table] != want:
                failures.append(f"{table}: {counts[table]} rows, expected {want}")
        if counts["dim_date"] != expected_days:
            failures.append(f"dim_date has {counts['dim_date']} days, expected {expected_days}")
        if _scalar(con, "SELECT count(DISTINCT line_id) FROM fact_sales") != counts["fact_sales"]:
            failures.append("fact_sales grain violated: duplicate line_id")
        for fk, dim, key in (("date_id", "dim_date", "date_id"), ("product_id", "dim_product", "product_id"),
                             ("customer_id", "dim_customer", "customer_id"), ("store_id", "dim_store", "store_id")):
            orphans = _scalar(con, f"SELECT count(*) FROM fact_sales f LEFT JOIN {dim} d ON f.{fk} = d.{key} "
                                   f"WHERE d.{key} IS NULL")
            if orphans:
                failures.append(f"{orphans} fact rows have an unresolved {fk}")
        totals = {
            "net_revenue": _scalar(con, "SELECT sum(net_revenue_cents) FROM fact_sales"),
            "cost": _scalar(con, "SELECT sum(cost_cents) FROM fact_sales"),
            "gross_profit": _scalar(con, "SELECT sum(gross_profit_cents) FROM fact_sales"),
        }
        if totals != expected_totals:
            failures.append(f"totals {totals} differ from the quality report {expected_totals}")
        for key, mad, cents in (("net_revenue", "net_revenue", "net_revenue_cents"), ("cost", "cost", "cost_cents"),
                                ("gross_profit", "gross_profit", "gross_profit_cents")):
            if _scalar(con, f"SELECT CAST(sum({mad}) * 100 AS BIGINT) FROM fact_sales") != totals[key]:
                failures.append(f"SUM({mad}) * 100 != SUM({cents})")
        if _scalar(con, "SELECT count(*) FROM fact_sales WHERE net_revenue_cents - cost_cents != gross_profit_cents"):
            failures.append("line identity net - cost = profit violated")
        if _scalar(con, "SELECT count(*) FROM fact_sales WHERE quantity < 1 OR unit_price_cents < 0"):
            failures.append("invalid quantity or price reached the fact table")
        digest = fact_content_hash(con)
        lo, hi = con.execute("SELECT min(date), max(date) FROM dim_date").fetchone() or (None, None)
    if failures:
        raise PublicationError("staged snapshot failed validation: " + "; ".join(failures))
    return StagedSummary(counts, totals, digest, {"start": str(lo), "end": str(hi)})
