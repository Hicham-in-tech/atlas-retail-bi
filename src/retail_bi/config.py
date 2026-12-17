"""Typed configuration loaded from TOML, with environment-variable overrides.

Precedence (low → high): dataclass defaults < TOML file < ``RETAIL_BI__SECTION__KEY`` env vars
< explicit ``overrides`` passed by the CLI.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields, is_dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

from retail_bi.contracts import DATASETS
from retail_bi.errors import ConfigError

ENV_PREFIX = "RETAIL_BI__"


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    root: Path = Path(".")
    dataset: str = "dirty"
    seed: int = 2026
    period_start: date = date(2025, 1, 1)
    period_end: date = date(2026, 11, 30)


@dataclass(frozen=True, slots=True)
class PathsConfig:
    source: Path = Path("data/source")
    raw: Path = Path("data/raw")
    processed: Path = Path("data/processed")
    rejected: Path = Path("data/rejected")
    warehouse: Path = Path("warehouse")
    logs: Path = Path("logs")
    imports: Path = Path("data/imports")
    auth: Path = Path("data/auth")


@dataclass(frozen=True, slots=True)
class HttpConfig:
    base_url: str = "http://127.0.0.1:8000"
    connect_timeout_s: float = 3.05
    read_timeout_s: float = 10.0
    retries: int = 3
    backoff_factor: float = 0.5


@dataclass(frozen=True, slots=True)
class QualityConfig:
    warn_reject_rate: float = 0.02
    max_reject_rate: float = 0.10
    cancel_rate_min: float = 0.01
    cancel_rate_max: float = 0.10


@dataclass(frozen=True, slots=True)
class ExtractConfig:
    csv_chunksize: int = 20_000


@dataclass(frozen=True, slots=True)
class WarehouseConfig:
    keep_snapshots: int = 3
    stale_lock_hours: float = 2.0


@dataclass(frozen=True, slots=True)
class DashboardConfig:
    public_mode: bool = False
    auth_enabled: bool = True


@dataclass(frozen=True, slots=True)
class ScheduleConfig:
    cron: str = "0 6 * * *"
    timezone: str = "Africa/Casablanca"


@dataclass(frozen=True, slots=True)
class LoggingConfig:
    level: str = "INFO"


@dataclass(frozen=True, slots=True)
class AppConfig:
    project: ProjectConfig = field(default_factory=ProjectConfig)
    paths: PathsConfig = field(default_factory=PathsConfig)
    api: HttpConfig = field(default_factory=HttpConfig)
    quality: QualityConfig = field(default_factory=QualityConfig)
    extract: ExtractConfig = field(default_factory=ExtractConfig)
    warehouse: WarehouseConfig = field(default_factory=WarehouseConfig)
    dashboard: DashboardConfig = field(default_factory=DashboardConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)

    # -- resolved paths -----------------------------------------------------------------------
    def path(self, name: str) -> Path:
        """Absolute path for a ``[paths]`` entry, resolved against ``project.root``."""
        rel: Path = getattr(self.paths, name)
        return rel if rel.is_absolute() else (self.project.root / rel).resolve()

    def source_dir(self, dataset: str | None = None) -> Path:
        return self.path("source") / (dataset or self.project.dataset)

    def validate(self) -> AppConfig:
        p, q = self.project, self.quality
        if p.dataset not in DATASETS:
            raise ConfigError(f"project.dataset must be one of {DATASETS}, got {p.dataset!r}")
        if p.period_start > p.period_end:
            raise ConfigError("project.period_start is after project.period_end")
        if not 0 <= q.warn_reject_rate <= q.max_reject_rate <= 1:
            raise ConfigError("expected 0 <= warn_reject_rate <= max_reject_rate <= 1")
        if self.extract.csv_chunksize <= 0:
            raise ConfigError("extract.csv_chunksize must be positive")
        return self


def _coerce(value: Any, target: Any, key: str) -> Any:
    """Convert a TOML/env value to the type of the dataclass default ``target``."""
    try:
        if isinstance(target, bool):
            if isinstance(value, str):
                return value.strip().lower() in {"1", "true", "yes", "on"}
            return bool(value)
        if isinstance(target, Path):
            return Path(value)
        if isinstance(target, date):
            return value if isinstance(value, date) else date.fromisoformat(str(value))
        if isinstance(target, int):
            return int(value)
        if isinstance(target, float):
            return float(value)
        return str(value)
    except (TypeError, ValueError) as exc:
        raise ConfigError(f"invalid value for {key}: {value!r} ({exc})") from exc


def _apply(section_obj: Any, values: dict[str, Any], section: str) -> Any:
    known = {f.name for f in fields(section_obj)}
    unknown = set(values) - known
    if unknown:
        raise ConfigError(f"unknown key(s) in [{section}]: {sorted(unknown)}")
    changes = {
        k: _coerce(v, getattr(section_obj, k), f"{section}.{k}") for k, v in values.items()
    }
    return replace(section_obj, **changes)


def _env_overrides(environ: dict[str, str]) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for key, value in environ.items():
        if key.startswith(ENV_PREFIX):
            parts = key[len(ENV_PREFIX) :].lower().split("__")
            if len(parts) == 2:
                out.setdefault(parts[0], {})[parts[1]] = value
    return out


def find_config_file(start: Path | None = None) -> Path | None:
    """``$RETAIL_BI_CONFIG``, else ``config/config.toml``, else the example, searched upward."""
    env = os.environ.get("RETAIL_BI_CONFIG")
    if env:
        return Path(env)
    here = (start or Path.cwd()).resolve()
    for folder in (here, *here.parents):
        for name in ("config.toml", "config.example.toml"):
            candidate = folder / "config" / name
            if candidate.is_file():
                return candidate
    return None


def load_config(
    path: Path | str | None = None,
    overrides: dict[str, dict[str, Any]] | None = None,
    environ: dict[str, str] | None = None,
) -> AppConfig:
    """Load and validate the configuration. Paths in the result are absolute."""
    cfg = AppConfig()
    cfg_path = Path(path) if path is not None else find_config_file()
    base_dir = Path.cwd()
    layers: list[dict[str, Any]] = []
    if cfg_path is not None:
        if not cfg_path.is_file():
            raise ConfigError(f"config file not found: {cfg_path}")
        try:
            layers.append(tomllib.loads(cfg_path.read_text(encoding="utf-8")))
        except tomllib.TOMLDecodeError as exc:
            raise ConfigError(f"cannot parse {cfg_path}: {exc}") from exc
        base_dir = cfg_path.resolve().parent
    layers.append(_env_overrides(dict(os.environ if environ is None else environ)))
    if overrides:
        layers.append(overrides)

    for layer in layers:
        for section, values in layer.items():
            if not hasattr(cfg, section) or not is_dataclass(getattr(cfg, section)):
                raise ConfigError(f"unknown config section [{section}]")
            if not isinstance(values, dict):
                raise ConfigError(f"[{section}] must be a table")
            cfg = replace(cfg, **{section: _apply(getattr(cfg, section), values, section)})

    root = cfg.project.root
    root = root if root.is_absolute() else (base_dir / root).resolve()
    cfg = replace(cfg, project=replace(cfg.project, root=root))
    return cfg.validate()
