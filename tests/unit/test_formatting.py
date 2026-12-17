from __future__ import annotations

from datetime import date
from decimal import Decimal

from retail_bi.analytics.formatting import format_compact_mad, format_count, format_date, format_mad, format_pct

S = " "


def test_amounts() -> None:
    assert format_mad(Decimal("1234567.89")) == f"1{S}234{S}567,89 MAD"
    assert format_mad(Decimal("-5")) == "-5,00 MAD"
    assert format_compact_mad(Decimal("1234567.89")) == "1,23 M MAD"
    assert format_compact_mad(Decimal("12500")) == "12,5 k MAD"
    assert format_compact_mad(Decimal("999.5")) == "999,50 MAD"


def test_percent_count_date() -> None:
    assert format_pct(Decimal("27.634")) == "27,6 %"
    assert format_pct(-0.01) == "0,0 %"
    assert format_count(12345) == f"12{S}345"
    assert format_date(date(2026, 3, 1)) == "01/03/2026"


def test_none_is_not_zero() -> None:
    assert {format_mad(None), format_compact_mad(None), format_pct(None), format_count(None), format_date(None)} == {"N/A"}
