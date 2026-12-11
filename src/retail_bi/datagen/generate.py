"""Generator entry point. Day 2 writes the three clean dimensions; sales arrive on Day 3."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import numpy as np

from retail_bi.contracts import CUSTOMERS, DATASETS, PRODUCTS, SOURCE_FILES, STORES
from retail_bi.datagen import dimensions, writers

GENERATOR_VERSION = "0.2.0-day2"


def generate(seed: int, output: Path, datasets: Iterable[str] = ("clean",)) -> dict[str, Any]:
    """Generate the requested datasets under ``output/<dataset>/`` and return the manifest.

    The RNG is created once and consumed in a fixed order, so the output depends on ``seed`` only.
    """
    wanted = tuple(datasets)
    unknown = set(wanted) - set(DATASETS)
    if unknown:
        raise ValueError(f"unknown dataset(s): {sorted(unknown)}")

    rng = np.random.default_rng(seed)
    stores = dimensions.generate_stores()
    products = dimensions.generate_products(rng)
    customers = dimensions.generate_customers(rng)

    products_out = writers.products_for_export(products)
    customers_out = writers.public_columns(customers, CUSTOMERS.columns)
    stores_out = writers.public_columns(stores, STORES.columns)

    manifest: dict[str, Any] = {
        "seed": seed,
        "generator_version": GENERATOR_VERSION,
        "row_counts": {"products": len(products_out), "customers": len(customers_out),
                       "stores": len(stores_out)},
        "sha256": {
            "products": writers.canonical_sha256(products_out, PRODUCTS.primary_key),
            "customers": writers.canonical_sha256(customers_out, CUSTOMERS.primary_key),
            "stores": writers.canonical_sha256(stores_out, STORES.primary_key),
        },
    }
    for dataset in wanted:
        folder = output / dataset
        folder.mkdir(parents=True, exist_ok=True)
        writers.write_products_xlsx(products_out, folder / SOURCE_FILES["products"])
        writers.write_customers_sqlite(customers_out, folder / SOURCE_FILES["customers"])
        writers.write_stores_json(
            stores_out, folder / SOURCE_FILES["stores"], {"dataset": dataset, "generated_with_seed": seed}
        )
        (folder / "_manifest.json").write_text(
            json.dumps({**manifest, "dataset": dataset}, indent=2) + "\n", encoding="utf-8"
        )
    return manifest
