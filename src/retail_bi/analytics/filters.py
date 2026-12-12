"""Global filter contract. ``apply_filters`` is the ONLY place rows are filtered (ADR-11).

"City" always means the **store** city (``store_city``); customer residence is ``customer_city``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date

import pandas as pd

DATE_COL = "date"
STORE_CITY_COL = "store_city"
CATEGORY_COL = "category"
SEGMENT_COL = "segment"


@dataclass(frozen=True, slots=True)
class FilterSpec:
    date_from: date
    date_to: date  # inclusive
    store_cities: frozenset[str] = field(default_factory=frozenset)  # empty = all
    categories: frozenset[str] = field(default_factory=frozenset)
    segments: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")

    @property
    def n_days(self) -> int:
        return (self.date_to - self.date_from).days + 1

    def describe(self) -> str:
        """Short human label, e.g. for the dashboard header and CSV export name."""
        parts = [f"{self.date_from:%d/%m/%Y} – {self.date_to:%d/%m/%Y}"]
        for label, values in (("villes", self.store_cities), ("catégories", self.categories),
                              ("segments", self.segments)):
            if values:
                parts.append(f"{label}: {', '.join(sorted(values))}")
        return " · ".join(parts)


def spec_to_params(spec: FilterSpec) -> dict[str, str]:
    """Compact, human-readable URL parameters (a shareable link restores exactly this selection)."""
    params = {"du": spec.date_from.isoformat(), "au": spec.date_to.isoformat()}
    for key, values in (("villes", spec.store_cities), ("cats", spec.categories), ("segs", spec.segments)):
        if values:
            params[key] = ",".join(sorted(values))
    return params


def spec_from_params(params: Mapping[str, str], lo: date, hi: date) -> FilterSpec:
    """Parse URL parameters back into a spec; anything invalid falls back to the full range (never raises)."""

    def parse(key: str, default: date) -> date:
        try:
            return date.fromisoformat(params[key])
        except (KeyError, ValueError):
            return default

    start = min(max(parse("du", lo), lo), hi)
    end = min(max(parse("au", hi), lo), hi)
    if start > end:
        start, end = lo, hi

    def values(key: str) -> frozenset[str]:
        return frozenset(v for v in params.get(key, "").split(",") if v)

    return FilterSpec(start, end, values("villes"), values("cats"), values("segs"))


def apply_filters(frame: pd.DataFrame, spec: FilterSpec) -> pd.DataFrame:
    """Rows matching the spec: AND across dimensions, OR within one multiselect."""
    dates = pd.to_datetime(frame[DATE_COL])
    mask = (dates >= pd.Timestamp(spec.date_from)) & (dates <= pd.Timestamp(spec.date_to))
    for column, values in (
        (STORE_CITY_COL, spec.store_cities),
        (CATEGORY_COL, spec.categories),
        (SEGMENT_COL, spec.segments),
    ):
        if values:
            mask &= frame[column].isin(values)
    return frame.loc[mask]
