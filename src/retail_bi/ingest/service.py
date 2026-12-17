"""Check, publish and undo an import.

``check`` writes the candidate source files and runs extract → transform → validate: nothing visible
changes. ``publish`` runs the whole pipeline on the candidate and only then makes it the active data.
"""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

from retail_bi.config import AppConfig
from retail_bi.contracts import CUSTOMERS_TABLE, PRODUCTS_SHEET, SOURCE_FILES, SOURCES, format_id
from retail_bi.errors import RetailBIError
from retail_bi.ingest import sources
from retail_bi.models import RunContext, new_run_id
from retail_bi.pipeline import Pipeline, PipelineState, default_extractors
from retail_bi.warehouse.publish import WriterLock

APPEND, REPLACE = "append", "replace"
KEEP_VERSIONS = 5


class ImportRefusedError(RetailBIError):
    """The import cannot be applied; the message is shown to the user (French)."""


@dataclass(frozen=True)
class Batch:
    """New rows for one source, already mapped to the contract columns."""

    frame: pd.DataFrame
    mode: str = APPEND


@dataclass
class CheckResult:
    version: str
    base: str | None
    ok: bool
    error: str | None = None
    counts: dict[str, int] = field(default_factory=dict)
    received: dict[str, int] = field(default_factory=dict)
    rejected: pd.DataFrame = field(default_factory=pd.DataFrame)  # incoming rows only: source, id, reason_code


def base_dir(cfg: AppConfig) -> Path:
    version = sources.active_version(cfg)
    return sources.version_dir(cfg, version) if version else cfg.source_dir()


def current_period(cfg: AppConfig) -> tuple[date, date]:
    version = sources.active_version(cfg)
    period = sources.active_period(cfg, version) if version else None
    return period or (cfg.project.period_start, cfg.project.period_end)


def read_source(folder: Path, name: str) -> pd.DataFrame:
    """One canonical source file as text, contract columns only."""
    path, columns = folder / SOURCE_FILES[name], list(SOURCES[name].columns)
    if not path.is_file():
        raise ImportRefusedError(
            f"Fichier de base absent ({path.name}) : utilisez « Remplacer » pour les quatre sources.")
    if name == "sales":
        frame = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    elif name == "products":
        frame = pd.read_excel(path, sheet_name=PRODUCTS_SHEET, dtype=str, keep_default_na=False)
    elif name == "customers":
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as conn:
            frame = pd.read_sql_query(f"SELECT * FROM {CUSTOMERS_TABLE}", conn).astype(str)
    else:
        frame = pd.DataFrame(json.loads(path.read_text(encoding="utf-8"))["data"]).astype(str)
    frame.columns = [str(c).strip().lower() for c in frame.columns]
    return frame[columns]


def _write_source(folder: Path, name: str, frame: pd.DataFrame) -> None:
    path = folder / SOURCE_FILES[name]
    if name == "sales":
        frame.to_csv(path, index=False, encoding="utf-8", lineterminator="\n")
    elif name == "products":
        frame.to_excel(path, sheet_name=PRODUCTS_SHEET, index=False)
    elif name == "customers":
        with closing(sqlite3.connect(path)) as conn:
            frame.to_sql(CUSTOMERS_TABLE, conn, index=False)
            conn.commit()
    else:
        path.write_text(json.dumps({"data": frame.to_dict(orient="records")}, ensure_ascii=False), encoding="utf-8")


def _keys(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip().str.upper()


def next_id(prefix: str, existing: pd.Series) -> str:
    numbers = pd.to_numeric(_keys(existing).str.extract(rf"^{prefix}(\d+)$")[0], errors="coerce").dropna()
    return format_id(prefix, int(numbers.max()) + 1 if len(numbers) else 1)


def _context(cfg: AppConfig, version: str, period: tuple[date, date], dataset: str | None = None) -> RunContext:
    cfg = replace(cfg, project=replace(cfg.project, period_start=period[0], period_end=period[1]))
    return RunContext(cfg, run_id=new_run_id(), dataset=dataset, source_override=sources.version_dir(cfg, version))


def _incoming_rejected(ctx: RunContext, batches: dict[str, Batch]) -> pd.DataFrame:
    """Rejected rows that come from this import (matched on the source's primary key)."""
    found: list[pd.DataFrame] = []
    for name, batch in batches.items():
        key = SOURCES[name].primary_key
        file = "rejected_sales.parquet" if name == "sales" else "rejected_dimensions.parquet"
        table = pd.read_parquet(ctx.rejected_dir / file)
        if name != "sales" and len(table):
            table = table[table["dimension"] == f"dim_{name[:-1]}"]
        if key not in table.columns or not len(table):
            continue
        mine = table[_keys(table[key]).isin(set(_keys(batch.frame[key])))]
        found.append(pd.DataFrame({"source": name, "id": mine[key].astype(str),
                                   "reason_code": mine["reason_code"].astype(str)}))
    columns = ["source", "id", "reason_code"]
    return pd.concat(found, ignore_index=True) if found else pd.DataFrame(columns=columns)


def check(cfg: AppConfig, batches: dict[str, Batch], period: tuple[date, date], username: str) -> CheckResult:
    """Build the candidate data and run the quality gate on it. The dashboard is not touched."""
    batches = {name: batch for name, batch in batches.items() if len(batch.frame)}
    if not batches:
        raise ImportRefusedError("Le lot est vide.")
    if period[0] > period[1]:
        raise ImportRefusedError("La période acceptée est inversée.")
    base = sources.active_version(cfg)
    version = new_run_id()
    folder = sources.version_dir(cfg, version)
    folder.mkdir(parents=True)
    try:
        previous = base_dir(cfg)
        for name in SOURCE_FILES:
            batch = batches.get(name)
            if batch is None:
                _write_source(folder, name, read_source(previous, name))
                continue
            key = SOURCES[name].primary_key
            incoming = batch.frame[list(SOURCES[name].columns)]
            if batch.mode == APPEND:
                old = read_source(previous, name)
                old = old[~_keys(old[key]).isin(set(_keys(incoming[key])))]  # same id = update
                incoming = pd.concat([old, incoming], ignore_index=True)
            _write_source(folder, name, incoming)
        meta = {"version": version, "base": base, "period": [period[0].isoformat(), period[1].isoformat()],
                "user": username, "at": datetime.now(UTC).isoformat(), "published": False,
                "summary": {n: {"rows": len(b.frame), "mode": b.mode} for n, b in batches.items()}}
        (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        ctx = _context(cfg, version, period)
        state = PipelineState()
        result = CheckResult(version, base, ok=True, received={n: len(b.frame) for n, b in batches.items()})
        try:
            for stage in Pipeline.standard(default_extractors(ctx)).stages[:-1]:  # everything but load
                stage.run(ctx, state)
        except RetailBIError as exc:
            result.ok, result.error = False, str(exc)
        if state.classification is not None:
            result.counts = {"raw_lines": len(state.raw["sales"]), **state.classification.counts()}
            if (ctx.rejected_dir / "rejected_sales.parquet").is_file():
                result.rejected = _incoming_rejected(ctx, batches)
        if not result.ok:
            shutil.rmtree(folder, ignore_errors=True)
        return result
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise


@contextmanager
def _import_lock(cfg: AppConfig) -> Iterator[None]:
    folder = cfg.path("imports")
    folder.mkdir(parents=True, exist_ok=True)
    with WriterLock(folder / ".lock", new_run_id(), timedelta(hours=cfg.warehouse.stale_lock_hours)):
        yield


def _run(ctx: RunContext) -> str:
    result = Pipeline.standard(default_extractors(ctx)).run(ctx)
    if not result.ok or result.snapshot_id is None:
        raise ImportRefusedError(f"Publication refusée : {result.error}")
    return result.snapshot_id


def publish(cfg: AppConfig, version: str) -> str:
    """Run the pipeline on a checked candidate and make it the active data. Returns the snapshot id."""
    with _import_lock(cfg):
        meta = sources.read_meta(cfg, version)
        if meta is None:
            raise ImportRefusedError("Ce lot n'existe plus : relancez la vérification.")
        if meta["base"] != sources.active_version(cfg):
            raise ImportRefusedError("Les données ont changé depuis la vérification : relancez-la.")
        period = date.fromisoformat(meta["period"][0]), date.fromisoformat(meta["period"][1])
        snapshot = _run(_context(cfg, version, period))
        meta.update(published=True, snapshot_id=snapshot)
        (sources.version_dir(cfg, version) / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        sources.set_active(cfg, version)
        _prune(cfg)
    return snapshot


def undo_last(cfg: AppConfig) -> str:
    """Republish the data as it was before the active import."""
    with _import_lock(cfg):
        version = sources.active_version(cfg)
        meta = sources.read_meta(cfg, version) if version else None
        if meta is None:
            raise ImportRefusedError("Aucun import à annuler.")
        base = meta["base"]
        if base is None:
            ctx = RunContext(cfg, dataset=cfg.project.dataset, source_override=cfg.source_dir())
        else:
            previous = sources.active_period(cfg, base)
            if previous is None:
                raise ImportRefusedError("La version précédente n'est plus conservée.")
            ctx = _context(cfg, base, previous)
        snapshot = _run(ctx)
        sources.set_active(cfg, base)
    return snapshot


def history(cfg: AppConfig) -> list[dict[str, Any]]:
    """Published imports, newest first."""
    root = cfg.path("imports") / "versions"
    if not root.is_dir():
        return []
    metas = (sources.read_meta(cfg, folder.name) for folder in sorted(root.iterdir(), reverse=True))
    return [m for m in metas if m and m["published"]]


def _prune(cfg: AppConfig) -> None:
    """Keep the last published versions; drop older ones and abandoned checks older than a day."""
    keep = {m["version"] for m in history(cfg)[:KEEP_VERSIONS]} | {sources.active_version(cfg)}
    for folder in (cfg.path("imports") / "versions").iterdir():
        meta = sources.read_meta(cfg, folder.name)
        if folder.name in keep or meta is None:
            continue
        stale = datetime.now(UTC) - datetime.fromisoformat(meta["at"]) > timedelta(days=1)
        if meta["published"] or stale:
            shutil.rmtree(folder, ignore_errors=True)
