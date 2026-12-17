"""Which data the pipeline reads: the generated demo sources, or the last published import.

Layout: ``<imports>/versions/<id>/`` (the four source files + ``meta.json``) and ``<imports>/active.json``.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from retail_bi.config import AppConfig


def version_dir(cfg: AppConfig, version: str) -> Path:
    return cfg.path("imports") / "versions" / version


def read_meta(cfg: AppConfig, version: str) -> dict[str, Any] | None:
    try:
        meta: dict[str, Any] = json.loads((version_dir(cfg, version) / "meta.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return meta


def active_version(cfg: AppConfig) -> str | None:
    try:
        version = json.loads((cfg.path("imports") / "active.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return version if version and version_dir(cfg, version).is_dir() else None


def set_active(cfg: AppConfig, version: str | None) -> None:
    """Atomic pointer swap; ``None`` goes back to the demo sources."""
    folder = cfg.path("imports")
    folder.mkdir(parents=True, exist_ok=True)
    tmp = folder / "active.json.tmp"
    tmp.write_text(json.dumps({"version": version}), encoding="utf-8")
    os.replace(tmp, folder / "active.json")


def active_period(cfg: AppConfig, version: str) -> tuple[date, date] | None:
    meta = read_meta(cfg, version)
    if not meta:
        return None
    start, end = meta["period"]
    return date.fromisoformat(start), date.fromisoformat(end)
