"""Generator entry point: clean / dirty / corrupt datasets from one seed, plus the test oracle."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from retail_bi.contracts import CUSTOMERS, DATASETS, PRODUCTS, SALES, SOURCE_FILES, STORES
from retail_bi.datagen import anomalies, dimensions, sales, writers

GENERATOR_VERSION = "0.3.0-day3"
DEFAULT_ORDERS = 24_000
STRICT_MIN_ORDERS = 20_000  # brief minimums are asserted at or above this size


def _check_brief_minimums(
    lines: pd.DataFrame, products: pd.DataFrame, customers: pd.DataFrame, stores: pd.DataFrame
) -> None:
    """The brief's minimums (docs/06 section 1). Raises AssertionError so a bad build never ships."""
    days = pd.to_datetime(lines["order_date"])
    problems = {
        "sales lines >= 50,000": len(lines) >= 50_000,
        "distinct orders >= 15,000": lines["order_id"].nunique() >= 15_000,
        "100 products": len(products) == 100,
        "1,000 customers": len(customers) == 1_000,
        "8 stores": len(stores) == 8,
        "first day 2025-01-01": days.min() == sales.PERIOD_START,
        "last day 2026-11-30": days.max() == sales.PERIOD_END,
        "S06 closed in Aug 2026": not (
            (lines["store_id"] == sales.CLOSED_STORE) & (lines["order_date"].str.startswith("2026-08"))
        ).any(),
    }
    failed = [name for name, ok in problems.items() if not ok]
    if failed:
        raise AssertionError(f"generator violates the brief's minimums: {failed}")


def _write_dataset(
    folder: Path,
    dataset: str,
    seed: int,
    sales_src: pd.DataFrame,
    products: pd.DataFrame,
    customers: pd.DataFrame,
    stores: pd.DataFrame,
    expected: pd.DataFrame,
    manifest_extra: dict[str, Any],
) -> dict[str, Any]:
    folder.mkdir(parents=True, exist_ok=True)
    sales_src.to_csv(folder / SOURCE_FILES["sales"], index=False, lineterminator="\n")
    writers.write_products_xlsx(products, folder / SOURCE_FILES["products"])
    writers.write_customers_sqlite(customers, folder / SOURCE_FILES["customers"])
    writers.write_stores_json(stores, folder / SOURCE_FILES["stores"],
                              {"dataset": dataset, "generated_with_seed": seed})
    expected.to_csv(folder / "expected_rows.csv", index=False, lineterminator="\n")
    summary = anomalies.summarize(expected)
    (folder / "expected_outcomes.json").write_text(
        json.dumps({"dataset": dataset, **summary, **manifest_extra.get("dimensions_expected", {})}, indent=2) + "\n",
        encoding="utf-8",
    )
    if "anomaly_manifest" in manifest_extra:
        (folder / "anomaly_manifest.json").write_text(
            json.dumps(manifest_extra["anomaly_manifest"], indent=2) + "\n", encoding="utf-8"
        )
    manifest = {
        "dataset": dataset,
        "seed": seed,
        "generator_version": GENERATOR_VERSION,
        "row_counts": {"sales": len(sales_src), "products": len(products), "customers": len(customers),
                       "stores": len(stores)},
        "sha256": {
            "sales": writers.canonical_sha256(sales_src, SALES.primary_key),
            "products": writers.canonical_sha256(products, PRODUCTS.primary_key),
            "customers": writers.canonical_sha256(customers, CUSTOMERS.primary_key),
            "stores": writers.canonical_sha256(stores, STORES.primary_key),
        },
    }
    (folder / "_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def generate(
    seed: int,
    output: Path,
    datasets: Iterable[str] = DATASETS,
    n_orders: int = DEFAULT_ORDERS,
) -> dict[str, dict[str, Any]]:
    """Generate the requested datasets under ``output/<dataset>/`` and return a manifest per dataset.

    The base RNG is consumed in a fixed order (dimensions, then orders) and every dirty variant
    uses its own derived RNG, so the output depends only on ``seed`` and ``n_orders``.
    """
    wanted = tuple(datasets)
    unknown = set(wanted) - set(DATASETS)
    if unknown:
        raise ValueError(f"unknown dataset(s): {sorted(unknown)}")

    rng = np.random.default_rng(seed)
    stores = dimensions.generate_stores()
    products = dimensions.generate_products(rng)
    customers = dimensions.generate_customers(rng)
    lines = sales.generate_orders(rng, products, customers, n_orders)
    if n_orders >= STRICT_MIN_ORDERS:
        _check_brief_minimums(lines, products, customers, stores)

    sales_clean = sales.to_source_frame(lines)
    products_out = writers.products_for_export(products)
    customers_out = writers.public_columns(customers, CUSTOMERS.columns)
    stores_out = writers.public_columns(stores, STORES.columns)

    manifests: dict[str, dict[str, Any]] = {}
    for dataset in wanted:
        folder = output / dataset
        if dataset == "clean":
            expected = anomalies.clean_expected(lines, products, sales_clean)
            manifests[dataset] = _write_dataset(
                folder, dataset, seed, sales_clean, products_out, customers_out, stores_out, expected, {}
            )
            continue
        extra = None
        stream = 1
        if dataset == "corrupt":
            extra = {"A06_INVALID_QUANTITY": int(CORRUPT_SHARE * len(sales_clean))}
            stream = 2
        plan = anomalies.scaled_plan(len(sales_clean), extra)
        inj_rng = np.random.default_rng([seed, stream])
        injection = anomalies.inject(inj_rng, sales_clean, lines, products, plan, dataset)
        p_dirty, c_dirty, s_dirty, dim_manifest = anomalies.dimension_noise(
            inj_rng, products_out, customers_out, stores_out
        )
        injection.manifest["dimensions"] = dim_manifest
        injection.manifest["seed"] = seed
        manifests[dataset] = _write_dataset(
            folder, dataset, seed, injection.frame, p_dirty, c_dirty, s_dirty, injection.expected,
            {"anomaly_manifest": injection.manifest, "dimensions_expected": {
                "dimensions": {"products": {"raw": len(p_dirty), "accepted": len(products_out), "duplicate_removed": 1},
                               "customers": {"raw": len(c_dirty), "accepted": len(customers_out),
                                             "duplicate_removed": 1},
                               "stores": {"raw": len(s_dirty), "accepted": len(stores_out)}}}},
        )
    return manifests


CORRUPT_SHARE = anomalies.CORRUPT_EXTRA_QUANTITY_SHARE
