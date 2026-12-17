"""Data contracts: identifiers, source schemas, enumerations and reason codes.

This module mirrors ``docs/06-data-contracts-and-quality.md``. Change both in the same commit.
Owner: Hicham. Other members must not edit this file: ask in Notion instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

# --- identifiers -------------------------------------------------------------------------------
ID_PATTERNS: Final[dict[str, re.Pattern[str]]] = {
    "line_id": re.compile(r"^L\d{8}$"),
    "order_id": re.compile(r"^O\d{7}$"),
    "product_id": re.compile(r"^P\d{3}$"),
    "customer_id": re.compile(r"^C\d{4}$"),
    "store_id": re.compile(r"^S\d{2}$"),
}


def format_id(prefix: str, number: int) -> str:
    """Build a canonical ID, e.g. ``format_id("P", 7) == "P007"``."""
    widths = {"L": 8, "O": 7, "P": 3, "C": 4, "S": 2}
    if prefix not in widths:
        raise ValueError(f"unknown id prefix {prefix!r}")
    if number < 0 or number >= 10 ** widths[prefix]:
        raise ValueError(f"id number {number} does not fit prefix {prefix!r}")
    return f"{prefix}{number:0{widths[prefix]}d}"


# --- enumerations ------------------------------------------------------------------------------
class Category(StrEnum):
    ELECTRONICS = "Electronics"
    FURNITURE = "Furniture"
    CLOTHING = "Clothing"
    ACCESSORIES = "Accessories"


class Segment(StrEnum):
    CONSUMER = "Consumer"
    SMALL_BUSINESS = "Small Business"
    CORPORATE = "Corporate"


class Status(StrEnum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Outcome(StrEnum):
    """Every raw sales line ends in exactly one outcome."""

    ACCEPTED = "accepted"
    CANCELLED = "cancelled"
    DUPLICATE_REMOVED = "duplicate_removed"
    REJECTED = "rejected"


class ReasonCode(StrEnum):
    EXACT_DUPLICATE = "EXACT_DUPLICATE"
    KEY_CONFLICT = "KEY_CONFLICT"
    MISSING_REQUIRED = "MISSING_REQUIRED"
    INVALID_ID_FORMAT = "INVALID_ID_FORMAT"
    MISSING_DATE = "MISSING_DATE"
    INVALID_DATE = "INVALID_DATE"
    DATE_OUT_OF_RANGE = "DATE_OUT_OF_RANGE"
    INVALID_QUANTITY = "INVALID_QUANTITY"
    INVALID_PRICE = "INVALID_PRICE"
    INVALID_DISCOUNT = "INVALID_DISCOUNT"
    INVALID_STATUS = "INVALID_STATUS"
    UNKNOWN_PRODUCT = "UNKNOWN_PRODUCT"
    UNKNOWN_CUSTOMER = "UNKNOWN_CUSTOMER"
    UNKNOWN_STORE = "UNKNOWN_STORE"
    ORDER_INCOHERENT = "ORDER_INCOHERENT"


class DimensionReason(StrEnum):
    """Why a dimension record (product / customer / store) was quarantined."""

    MISSING_REQUIRED = "MISSING_REQUIRED"
    INVALID_ID_FORMAT = "INVALID_ID_FORMAT"
    KEY_CONFLICT = "KEY_CONFLICT"
    INVALID_CATEGORY = "INVALID_CATEGORY"
    INVALID_SEGMENT = "INVALID_SEGMENT"
    INVALID_COST = "INVALID_COST"


#: Evaluation order (docs/06 section 5). The first failing rule becomes ``reason_code``.
REASON_PRECEDENCE: Final[tuple[ReasonCode, ...]] = tuple(ReasonCode)

#: Reason codes that lead to ``Outcome.DUPLICATE_REMOVED`` rather than ``Outcome.REJECTED``.
DUPLICATE_REASONS: Final[frozenset[ReasonCode]] = frozenset({ReasonCode.EXACT_DUPLICATE})

CANONICAL_CATEGORIES: Final[dict[str, Category]] = {c.value.lower(): c for c in Category}
CANONICAL_SEGMENTS: Final[dict[str, Segment]] = {s.value.lower(): s for s in Segment}

# --- money bounds (overflow guard for int64 arithmetic, docs/06 section 6) ----------------------
MAX_QUANTITY: Final[int] = 1_000
MAX_UNIT_PRICE_CENTS: Final[int] = 10_000_000  # 100,000.00 MAD
BASIS_POINTS: Final[int] = 10_000


# --- source schemas ----------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class SourceSchema:
    """Required columns and primary key of one source."""

    name: str
    columns: tuple[str, ...]
    primary_key: str

    @property
    def required(self) -> frozenset[str]:
        return frozenset(self.columns)


SALES: Final = SourceSchema(
    name="sales",
    columns=(
        "line_id",
        "order_id",
        "order_date",
        "product_id",
        "customer_id",
        "store_id",
        "quantity",
        "unit_price_mad",
        "discount_rate",
        "status",
    ),
    primary_key="line_id",
)
PRODUCTS: Final = SourceSchema(
    name="products",
    columns=("product_id", "product_name", "category", "unit_cost_mad"),
    primary_key="product_id",
)
CUSTOMERS: Final = SourceSchema(
    name="customers",
    columns=("customer_id", "customer_name", "segment", "city"),
    primary_key="customer_id",
)
STORES: Final = SourceSchema(
    name="stores",
    columns=("store_id", "store_name", "city", "region"),
    primary_key="store_id",
)

SOURCES: Final[dict[str, SourceSchema]] = {s.name: s for s in (SALES, PRODUCTS, CUSTOMERS, STORES)}

#: Columns of an order that must agree across all its lines (ORDER_INCOHERENT).
ORDER_LEVEL_COLUMNS: Final[tuple[str, ...]] = ("order_date", "customer_id", "store_id", "status")

#: Lineage column added by extractors to every sales row (1-based data-row number in the file).
SOURCE_ROW: Final[str] = "source_row_number"

# --- file names --------------------------------------------------------------------------------
SOURCE_FILES: Final[dict[str, str]] = {
    "sales": "sales.csv",
    "products": "products.xlsx",
    "customers": "customers.sqlite",
    "stores": "stores.json",
}
PRODUCTS_SHEET: Final[str] = "products"
CUSTOMERS_TABLE: Final[str] = "customers"
DATASETS: Final[tuple[str, ...]] = ("clean", "dirty", "corrupt")
