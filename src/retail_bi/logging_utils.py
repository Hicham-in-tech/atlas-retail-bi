"""Structured JSON-lines logging, a run-id context variable and the ``@timed`` decorator.

Never log customer identifiers or names.
"""

from __future__ import annotations

import functools
import json
import logging
import sys
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

LOGGER_NAME = "retail_bi"
run_id_var: ContextVar[str | None] = ContextVar("run_id", default=None)
stage_var: ContextVar[str | None] = ContextVar("stage", default=None)

P = ParamSpec("P")
R = TypeVar("R")

_STANDARD_ATTRS = frozenset(vars(logging.makeLogRecord({})).keys()) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """One JSON object per line with ``ts, level, run_id, stage, event`` plus any extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "run_id": run_id_var.get(),
            "stage": stage_var.get(),
            "event": record.getMessage(),
        }
        for key, value in vars(record).items():
            if key not in _STANDARD_ATTRS and not key.startswith("_"):
                payload[key] = value
        if record.exc_info and record.exc_info[0] is not None:
            payload["error_type"] = record.exc_info[0].__name__
            payload["error"] = str(record.exc_info[1])
        return json.dumps(payload, default=str, ensure_ascii=False)


def get_logger(name: str | None = None) -> logging.Logger:
    return logging.getLogger(LOGGER_NAME if name is None else f"{LOGGER_NAME}.{name}")


def configure_logging(level: str = "INFO", log_file: Path | None = None) -> logging.Logger:
    """Configure the package logger (idempotent): JSON to stderr and optionally to a file."""
    logger = get_logger()
    logger.setLevel(level.upper())
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = JsonFormatter()
    console = logging.StreamHandler(sys.stderr)
    console.setFormatter(formatter)
    logger.addHandler(console)
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    logger.propagate = False
    return logger


@contextmanager
def log_context(run_id: str | None = None, stage: str | None = None) -> Iterator[None]:
    """Temporarily set the run id and/or stage attached to every log record."""
    tokens = []
    if run_id is not None:
        tokens.append((run_id_var, run_id_var.set(run_id)))
    if stage is not None:
        tokens.append((stage_var, stage_var.set(stage)))
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


def _row_count(result: object) -> int | None:
    count = getattr(result, "row_count", None)
    if isinstance(count, int):
        return count
    if hasattr(result, "__len__") and hasattr(result, "columns"):  # DataFrame-like
        return len(result)  # type: ignore[arg-type]
    return None


def timed(event: str | None = None) -> Callable[[Callable[P, R]], Callable[P, R]]:
    """Log duration (ms), outcome and output row count of the decorated function.

    Exceptions are logged and re-raised unchanged; nothing is swallowed.
    """

    def decorator(func: Callable[P, R]) -> Callable[P, R]:
        name = event or func.__qualname__

        @functools.wraps(func)
        def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            logger = get_logger("timing")
            start = time.perf_counter()
            try:
                result = func(*args, **kwargs)
            except Exception as exc:
                logger.error(
                    name,
                    extra={
                        "status": "failed",
                        "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                        "error_type": type(exc).__name__,
                    },
                )
                raise
            logger.info(
                name,
                extra={
                    "status": "ok",
                    "duration_ms": round((time.perf_counter() - start) * 1000, 2),
                    "rows_out": _row_count(result),
                },
            )
            return result

        return wrapper

    return decorator
