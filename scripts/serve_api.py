"""Local stores REST API (Python standard library only). Task owner: Noura.

Usage: ``python scripts/serve_api.py --dataset dirty --port 8000 [--host H] [--fail-first N] [--delay S]``

``GET /health`` and ``GET /api/v1/stores``. ``--fail-first`` and ``--delay`` simulate a flaky or slow
service so the extractor's retries and timeouts can be demonstrated.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def make_server(payload: bytes, host: str, port: int, fail_first: int = 0, delay: float = 0.0) -> ThreadingHTTPServer:
    """Build the server without starting it (``port=0`` picks a free port)."""
    lock = threading.Lock()
    failures_left = [fail_first]

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802  (name imposed by http.server)
            if delay:
                time.sleep(delay)
            path = self.path.split("?", 1)[0]
            if path == "/health":
                self._send(200, b'{"status": "ok"}')
            elif path == "/api/v1/stores":
                with lock:
                    failing = failures_left[0] > 0
                    failures_left[0] -= int(failing)
                if failing:
                    self._send(503, b'{"error": "temporarily unavailable"}')
                else:
                    self._send(200, payload)
            else:
                self._send(404, b'{"error": "not found"}')

        def _send(self, status: int, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:  # keep test output quiet
            return

    return ThreadingHTTPServer((host, port), Handler)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="API locale des magasins.")
    parser.add_argument("--dataset", choices=("clean", "dirty", "corrupt"), default="dirty")
    parser.add_argument("--source", type=Path, default=ROOT / "data" / "source")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--fail-first", type=int, default=0)
    parser.add_argument("--delay", type=float, default=0.0)
    args = parser.parse_args(argv)
    path = args.source / args.dataset / "stores.json"
    try:
        payload = path.read_bytes()
        json.loads(payload)
    except (OSError, ValueError) as exc:
        print(f"Erreur : impossible de lire {path} : {exc}", file=sys.stderr)
        return 1
    with make_server(payload, args.host, args.port, args.fail_first, args.delay) as server:
        print(f"API magasins : http://{args.host}:{server.server_address[1]}/api/v1/stores (Ctrl+C pour arrêter)")
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
