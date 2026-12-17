"""Display formatting for MAD amounts, percentages and dates (French conventions).

Task owner: Fatim-Ezzehra. Thousands use a narrow no-break space (U+202F), decimals a comma.
Every function turns ``None`` into ``"N/A"``, never into zero.
"""

from __future__ import annotations

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

NA = "N/A"
NNBSP = " "


def _number(value: Decimal, decimals: int) -> str:
    quantum = Decimal(1).scaleb(-decimals)
    rounded = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if rounded == 0:
        rounded = abs(rounded)  # never display "-0,0"
    return f"{rounded:,.{decimals}f}".replace(",", NNBSP).replace(".", ",")


def format_mad(value: Decimal | None) -> str:
    """Exact amount: ``1 234 567,89 MAD``."""
    return NA if value is None else f"{_number(Decimal(value), 2)} MAD"


def format_compact_mad(value: Decimal | None) -> str:
    """Card format: ``1,23 M MAD``, ``12,5 k MAD``, exact below one thousand."""
    if value is None:
        return NA
    amount = Decimal(value)
    if abs(amount) >= 1_000_000:
        return f"{_number(amount / 1_000_000, 2)} M MAD"
    if abs(amount) >= 1_000:
        return f"{_number(amount / 1_000, 1)} k MAD"
    return format_mad(amount)


def format_pct(value: Decimal | float | None) -> str:
    """One decimal: ``27,6 %``."""
    return NA if value is None else f"{_number(Decimal(str(value)), 1)} %"


def format_count(value: int | None) -> str:
    return NA if value is None else _number(Decimal(int(value)), 0)


def format_date(value: date | None) -> str:
    """``01/03/2026``."""
    return NA if value is None else f"{value:%d/%m/%Y}"
