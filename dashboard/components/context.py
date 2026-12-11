"""What every page receives. Owner: Hicham (pages must not change this file)."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from retail_bi.analytics.filters import FilterSpec


@dataclass(frozen=True)
class PageContext:
    frame: pd.DataFrame  # sales view ALREADY filtered by the global sidebar filters
    full_frame: pd.DataFrame  # unfiltered view (for prior-period comparisons only)
    spec: FilterSpec
    snapshot_id: str  # "demo" until a warehouse snapshot is published
    public_mode: bool = False

    @property
    def is_empty(self) -> bool:
        return self.frame.empty

    @property
    def is_demo(self) -> bool:
        return self.snapshot_id == "demo"


EMPTY_MESSAGE = "Aucune vente ne correspond à ces filtres – élargissez la période ou retirez un filtre."
