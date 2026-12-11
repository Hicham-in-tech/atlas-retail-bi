"""Run-level typed objects shared by every pipeline stage."""

from __future__ import annotations

import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from retail_bi.config import AppConfig


def new_run_id(now: datetime | None = None) -> str:
    """``YYYYMMDDTHHMMSSZ-<6 hex>``: sortable by time and unique across concurrent starts."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    return f"{moment:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"


@dataclass(frozen=True, slots=True)
class RunContext:
    """Everything a stage needs to know about the current run."""

    config: AppConfig
    run_id: str = field(default_factory=new_run_id)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    dataset: str | None = None  # overrides config.project.dataset when set

    @property
    def active_dataset(self) -> str:
        return self.dataset or self.config.project.dataset

    @property
    def source_dir(self) -> Path:
        return self.config.source_dir(self.active_dataset)

    @property
    def raw_dir(self) -> Path:
        return self.config.path("raw") / self.run_id

    @property
    def processed_dir(self) -> Path:
        return self.config.path("processed") / self.run_id

    @property
    def rejected_dir(self) -> Path:
        return self.config.path("rejected") / self.run_id
