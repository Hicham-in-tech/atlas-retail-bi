"""The stores API and the HTTP extractor, tested together against a real server on a free port."""

from __future__ import annotations

import runpy
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import requests

from retail_bi.config import HttpConfig, load_config
from retail_bi.errors import SourceSchemaError, TransientSourceError
from retail_bi.extract.http_source import HttpExtractor
from retail_bi.models import RunContext

ROOT = Path(__file__).resolve().parents[2]
make_server = runpy.run_path(str(ROOT / "scripts" / "serve_api.py"))["make_server"]
PAYLOAD = (ROOT / "tests" / "fixtures" / "mini" / "stores.json").read_bytes()


@contextmanager
def serving(payload: bytes = PAYLOAD, **options: float) -> Iterator[str]:
    server = make_server(payload, "127.0.0.1", 0, **options)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _extract(url: str, **overrides: float):  # type: ignore[no-untyped-def]
    config = HttpConfig(base_url=url, backoff_factor=0.0, **overrides)
    return HttpExtractor(config).extract(RunContext(load_config(environ={})))


def test_health_stores_and_unknown_path() -> None:
    with serving() as url:
        assert requests.get(f"{url}/health", timeout=5).json() == {"status": "ok"}
        assert requests.get(f"{url}/nope", timeout=5).status_code == 404
        assert _extract(url).row_count > 0


def test_retries_recover_from_two_failures() -> None:
    with serving(fail_first=2) as url:
        assert _extract(url).row_count > 0


def test_permanent_503_and_slow_answer_are_transient_errors() -> None:
    with serving(fail_first=99) as url, pytest.raises(TransientSourceError):
        _extract(url, retries=1)
    with serving(delay=0.6) as url, pytest.raises(TransientSourceError):
        _extract(url, retries=0, read_timeout_s=0.1)


def test_payload_without_data_is_a_schema_error() -> None:
    with serving(b'{"rows": []}') as url, pytest.raises(SourceSchemaError):
        _extract(url)
