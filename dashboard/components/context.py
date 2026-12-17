"""What every page receives. Owner: Hicham (pages must not change this file)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

from retail_bi.analytics.filters import FilterSpec, apply_filters
from retail_bi.analytics.timeseries import COMPARE_PREVIOUS, comparison_window

COMPARE_LABELS = {COMPARE_PREVIOUS: "Période précédente", "year": "Même période l'an dernier", "none": "Aucune comparaison"}
COMPARE_SHORT = {COMPARE_PREVIOUS: "vs période précédente", "year": "vs même période N-1", "none": ""}


@dataclass(frozen=True)
class PageContext:
    frame: pd.DataFrame  # sales view ALREADY filtered by the global sidebar filters
    full_frame: pd.DataFrame  # unfiltered view (for comparison windows only)
    spec: FilterSpec
    snapshot_id: str  # "demo" until a warehouse snapshot is published
    public_mode: bool = False
    compare: str = COMPARE_PREVIOUS  # "previous" | "year" | "none"
    warehouse_dir: Path | None = None

    @property
    def is_empty(self) -> bool:
        return self.frame.empty

    @property
    def is_demo(self) -> bool:
        return self.snapshot_id == "demo"

    @property
    def comparison_range(self) -> tuple[date, date] | None:
        return comparison_window(self.compare, self.spec.date_from, self.spec.date_to)

    def comparison_frame(self) -> pd.DataFrame | None:
        """Same filters on the comparison window (only the dates change); ``None`` when no comparison is selected."""
        window = self.comparison_range
        if window is None:
            return None
        spec = FilterSpec(window[0], window[1], self.spec.store_cities, self.spec.categories, self.spec.segments)
        return apply_filters(self.full_frame, spec)


EMPTY_MESSAGE = "Aucune vente ne correspond à ces filtres – élargissez la période ou retirez un filtre."
