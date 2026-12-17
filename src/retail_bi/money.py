"""Exact money arithmetic: integer centimes, discounts in basis points, half-up line rounding.

Two implementations of the same rules live here on purpose:

* vectorized parsers / calculators (production path, NumPy int64);
* scalar ``Decimal`` reference functions (test oracle and benchmark baseline).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import numpy as np
import numpy.typing as npt
import pandas as pd

from retail_bi.contracts import BASIS_POINTS

IntArray = npt.NDArray[np.int64]
BoolArray = npt.NDArray[np.bool_]

_CENTS = Decimal("0.01")
# non-negative amount, at most 2 decimals: "12", "12.5", "12.50", ".5"
_MONEY_RE = r"^(?P<int>\d*)(?:\.(?P<frac>\d{1,2}))?$"
_MAX_INT_DIGITS = 13  # keeps values far below the int64 limit


# --- scalar reference (Decimal) ------------------------------------------------------------------
def to_cents(amount: str | Decimal | int) -> int:
    """Parse a non-negative MAD amount with at most 2 decimals into integer centimes.

    >>> to_cents("1299.99")
    129999
    """
    try:
        value = amount if isinstance(amount, Decimal) else Decimal(str(amount).strip())
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {amount!r}") from exc
    if not value.is_finite() or value < 0:
        raise ValueError(f"amount must be a finite non-negative number: {amount!r}")
    if value != value.quantize(_CENTS):
        raise ValueError(f"amount has more than 2 decimals: {amount!r}")
    return int(value * 100)


def to_basis_points(rate: str | Decimal) -> int:
    """Parse a discount rate in [0, 1) with at most 2 decimals into basis points (0..9999)."""
    try:
        value = rate if isinstance(rate, Decimal) else Decimal(str(rate).strip())
    except InvalidOperation as exc:
        raise ValueError(f"not a number: {rate!r}") from exc
    if not value.is_finite() or not Decimal(0) <= value < Decimal(1):
        raise ValueError(f"discount must be in [0, 1): {rate!r}")
    if value != value.quantize(_CENTS):
        raise ValueError(f"discount has more than 2 decimals: {rate!r}")
    return int(value * BASIS_POINTS)


def line_net_cents_reference(quantity: int, unit_price_cents: int, discount_bp: int) -> int:
    """Row-wise ``Decimal`` implementation of the line net revenue, rounded half-up to a centime."""
    gross = Decimal(quantity) * Decimal(unit_price_cents)
    net = gross * (Decimal(BASIS_POINTS - discount_bp) / Decimal(BASIS_POINTS))
    return int(net.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def cents_to_decimal(cents: int) -> Decimal:
    """Exact MAD value of an integer amount of centimes."""
    return (Decimal(int(cents)) / 100).quantize(_CENTS)


# --- vectorized production path ------------------------------------------------------------------
def _parse_fixed2(values: pd.Series) -> tuple[IntArray, BoolArray]:
    """Parse strings with ≤ 2 decimals into hundredths. Returns (values, valid_mask)."""
    text = values.astype("string").str.strip()
    parts = text.str.extract(_MONEY_RE)
    int_part = parts["int"].fillna("")
    frac_part = parts["frac"]
    matched = parts["int"].notna() | frac_part.notna()
    has_digits = (int_part.str.len() > 0) | frac_part.notna()
    short_enough = int_part.str.len() <= _MAX_INT_DIGITS
    valid = (matched & has_digits & short_enough).fillna(False).to_numpy(dtype=bool)

    ints = pd.to_numeric(int_part.where(int_part.str.len() > 0, "0"), errors="coerce")
    fracs = pd.to_numeric(frac_part.fillna("0").str.ljust(2, "0"), errors="coerce")
    result = (ints.fillna(0).to_numpy(dtype=np.int64) * 100) + fracs.fillna(0).to_numpy(
        dtype=np.int64
    )
    result = np.where(valid, result, 0).astype(np.int64)
    return result, valid


def parse_cents(values: pd.Series) -> tuple[IntArray, BoolArray]:
    """Vectorized: MAD strings → (centimes, valid). Negative, blank or > 2 decimals → invalid."""
    return _parse_fixed2(values)


def parse_discount_bp(values: pd.Series) -> tuple[IntArray, BoolArray]:
    """Vectorized: discount strings → (basis points, valid). Valid range is [0, 1)."""
    hundredths, valid = _parse_fixed2(values)
    valid = valid & (hundredths < 100)
    return (np.where(valid, hundredths * 100, 0).astype(np.int64), valid)


def net_revenue_cents(
    quantity: npt.ArrayLike, unit_price_cents: npt.ArrayLike, discount_bp: npt.ArrayLike
) -> IntArray:
    """Vectorized half-up line net revenue in centimes (all inputs must be non-negative).

    ``(q * p * (10000 - bp) + 5000) // 10000`` is exact half-up rounding because every term
    is a non-negative integer.
    """
    q = np.asarray(quantity, dtype=np.int64)
    p = np.asarray(unit_price_cents, dtype=np.int64)
    bp = np.asarray(discount_bp, dtype=np.int64)
    if (q < 0).any() or (p < 0).any() or (bp < 0).any() or (bp >= BASIS_POINTS).any():
        raise ValueError("net_revenue_cents requires q >= 0, p >= 0 and 0 <= bp < 10000")
    half = BASIS_POINTS // 2
    cents: IntArray = ((q * p * (BASIS_POINTS - bp) + half) // BASIS_POINTS).astype(np.int64)
    return cents


def line_cost_cents(quantity: npt.ArrayLike, unit_cost_cents: npt.ArrayLike) -> IntArray:
    return (np.asarray(quantity, dtype=np.int64) * np.asarray(unit_cost_cents, dtype=np.int64)).astype(
        np.int64
    )
