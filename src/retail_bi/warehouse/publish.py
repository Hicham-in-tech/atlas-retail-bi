"""Single-writer lock and atomic JSON writes used to publish warehouse snapshots (ADR-08/09)."""

from __future__ import annotations

import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any

from retail_bi.errors import LockBusyError
from retail_bi.logging_utils import get_logger


def atomic_write_json(path: Path, payload: Any) -> None:
    """Write JSON to ``path`` atomically: temp file in the same folder, fsync, ``os.replace``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)  # atomic on NTFS and POSIX
    finally:
        tmp.unlink(missing_ok=True)


def pid_alive(pid: int) -> bool:
    """True if a process with ``pid`` is running. Never sends a signal on Windows."""
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes

        process_query_limited_information = 0x1000
        still_active = 259
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
        if not handle:
            return False
        try:
            code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return False
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


class WriterLock:
    """Exclusive lock file. Use as ``with WriterLock(path, run_id): ...``.

    A lock is *stale* (and reclaimed with a warning) when its owner process is dead or it is
    older than ``stale_after``. Otherwise acquisition fails fast with ``LockBusyError``.
    """

    def __init__(self, path: Path, run_id: str, stale_after: timedelta = timedelta(hours=2)) -> None:
        self.path = path
        self.run_id = run_id
        self.stale_after = stale_after
        self._held = False

    def _owner(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}  # unreadable: treat as stale
        return data if isinstance(data, dict) else {}

    def _is_stale(self, owner: dict[str, Any]) -> bool:
        try:
            started = datetime.fromisoformat(str(owner["started_at"]))
            pid = int(owner["pid"])
        except (KeyError, ValueError, TypeError):
            return True
        return (not pid_alive(pid)) or datetime.now(UTC) - started > self.stale_after

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(
            {"pid": os.getpid(), "run_id": self.run_id, "started_at": datetime.now(UTC).isoformat()}
        )
        for _attempt in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                owner = self._owner()
                if owner is not None and not self._is_stale(owner):
                    raise LockBusyError(
                        f"warehouse is locked by run {owner.get('run_id')} (pid {owner.get('pid')})"
                    ) from None
                get_logger("warehouse").warning("stale_lock_reclaimed", extra={"previous": owner})
                self.path.unlink(missing_ok=True)
                continue
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            self._held = True
            return
        raise LockBusyError(f"could not acquire {self.path}")

    def release(self) -> None:
        if self._held:
            self.path.unlink(missing_ok=True)
            self._held = False

    def __enter__(self) -> WriterLock:
        self.acquire()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.release()
