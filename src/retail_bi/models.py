"""Run-level typed objects shared by every pipeline stage."""

from __future__ import annotations

import secrets
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from retail_bi.config import AppConfig
from retail_bi.ingest import sources


def new_run_id(now: datetime | None = None) -> str:
    """``YYYYMMDDTHHMMSSZ-<6 hex>``: sortable by time and unique across concurrent starts."""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    return f"{moment:%Y%m%dT%H%M%SZ}-{secrets.token_hex(3)}"


@dataclass(frozen=True, slots=True)
class StageResult:
    name: str
    status: str  # "ok" | "failed"
    duration_s: float
    rows_in: int | None = None
    rows_out: int | None = None
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class RunResult:
    run_id: str
    dataset: str
    status: str  # "success" | "failed"
    started_at: datetime
    finished_at: datetime | None = None
    stages: list[StageResult] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    snapshot_id: str | None = None
    error_type: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.status == "success"

    def to_dict(self) -> dict[str, Any]:
        body = asdict(self)
        body["started_at"] = self.started_at.isoformat()
        body["finished_at"] = self.finished_at.isoformat() if self.finished_at else None
        return body


@dataclass(frozen=True, slots=True)
class RunContext:
    """Everything a stage needs to know about the current run."""

    config: AppConfig
    run_id: str = field(default_factory=new_run_id)
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    dataset: str | None = None  # explicit demo dataset: ignores any imported data
    source_override: Path | None = None  # read this folder (an import candidate or version)
    imported: str | None = field(default=None, init=False)  # active import version used by this run

    def __post_init__(self) -> None:
        if self.dataset is not None or self.source_override is not None:
            return
        version = sources.active_version(self.config)
        if version is None:
            return
        object.__setattr__(self, "imported", version)
        period = sources.active_period(self.config, version)
        if period:
            project = replace(self.config.project, period_start=period[0], period_end=period[1])
            object.__setattr__(self, "config", replace(self.config, project=project))

    @property
    def local_stores(self) -> bool:
        """Imported data keeps its stores in a file, so no API is needed."""
        return self.imported is not None or self.source_override is not None

    @property
    def active_dataset(self) -> str:
        if self.dataset:
            return self.dataset
        return "imported" if self.local_stores else self.config.project.dataset

    @property
    def source_dir(self) -> Path:
        if self.source_override is not None:
            return self.source_override
        if self.imported is not None:
            return sources.version_dir(self.config, self.imported)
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
