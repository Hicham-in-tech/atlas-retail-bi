"""Immutable raw snapshots: ``data/raw/<run_id>/<source>.parquet`` + ``<source>.meta.json``.

Files are opened in exclusive-create mode (``"xb"``): a second write for the same run and
source raises ``SnapshotExistsError`` instead of overwriting (ADR-07).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from retail_bi.errors import SnapshotExistsError
from retail_bi.extract.base import ExtractResult
from retail_bi.models import RunContext


@dataclass(frozen=True, slots=True)
class SnapshotInfo:
    source: str
    path: Path
    meta_path: Path
    row_count: int
    sha256: str


def write_snapshot(result: ExtractResult, ctx: RunContext) -> SnapshotInfo:
    folder = ctx.raw_dir
    folder.mkdir(parents=True, exist_ok=True)
    data_path = folder / f"{result.source}.parquet"
    meta_path = folder / f"{result.source}.meta.json"
    table = pa.Table.from_pandas(result.frame, preserve_index=False)
    try:
        with data_path.open("xb") as handle:
            pq.write_table(table, handle)
    except FileExistsError as exc:
        raise SnapshotExistsError(f"raw snapshot already exists: {data_path}") from exc

    digest = hashlib.sha256(data_path.read_bytes()).hexdigest()
    meta = {
        "run_id": ctx.run_id,
        "dataset": ctx.active_dataset,
        "source": result.source,
        "location": result.location,
        "extracted_at": result.extracted_at.isoformat(),
        "row_count": result.row_count,
        "columns": list(result.columns),
        "parquet_sha256": digest,
    }
    try:
        with meta_path.open("x", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=2)
    except FileExistsError as exc:
        raise SnapshotExistsError(f"raw snapshot metadata already exists: {meta_path}") from exc
    return SnapshotInfo(result.source, data_path, meta_path, result.row_count, digest)
