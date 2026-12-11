from __future__ import annotations

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from retail_bi.errors import LockBusyError
from retail_bi.warehouse.publish import WriterLock, atomic_write_json, pid_alive

pytestmark = pytest.mark.reliability


def test_atomic_write_json(tmp_path: Path) -> None:
    target = tmp_path / "w" / "current.json"
    atomic_write_json(target, {"snapshot_id": "a"})
    atomic_write_json(target, {"snapshot_id": "b"})
    assert json.loads(target.read_text(encoding="utf-8")) == {"snapshot_id": "b"}
    assert [p.name for p in target.parent.iterdir()] == ["current.json"]  # no temp files left


def test_second_writer_is_refused(tmp_path: Path) -> None:
    lock_path = tmp_path / ".lock"
    with WriterLock(lock_path, "run-a"), pytest.raises(LockBusyError, match="run-a"):
        WriterLock(lock_path, "run-b").acquire()
    assert not lock_path.exists()  # released on exit
    with WriterLock(lock_path, "run-b"):
        assert lock_path.exists()


def test_lock_released_on_exception(tmp_path: Path) -> None:
    lock_path = tmp_path / ".lock"
    with pytest.raises(RuntimeError), WriterLock(lock_path, "run-a"):
        raise RuntimeError("boom")
    assert not lock_path.exists()


@pytest.mark.parametrize(
    "owner",
    [
        {"pid": 999_999_999, "run_id": "dead", "started_at": datetime.now(UTC).isoformat()},
        {"pid": os.getpid(), "run_id": "old",
         "started_at": (datetime.now(UTC) - timedelta(hours=5)).isoformat()},
        "not json",
    ],
)
def test_stale_lock_is_reclaimed(tmp_path: Path, owner: object) -> None:
    lock_path = tmp_path / ".lock"
    lock_path.write_text(owner if isinstance(owner, str) else json.dumps(owner), encoding="utf-8")
    with WriterLock(lock_path, "new", stale_after=timedelta(hours=2)):
        assert json.loads(lock_path.read_text(encoding="utf-8"))["run_id"] == "new"


def test_pid_alive() -> None:
    assert pid_alive(os.getpid())
    assert not pid_alive(999_999_999)
