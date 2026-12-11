"""Local stores REST API (Python standard library only).

Responsable : **Noura** (branche ``noura``), jours 3-4. Tâche Notion : « Serveur API magasins ».

Usage visé :
    python scripts/serve_api.py --dataset dirty --port 8000 [--host 127.0.0.1] [--fail-first N] [--delay S]

À faire :
1. ``argparse`` : --dataset (clean|dirty|corrupt, défaut dirty), --source (défaut data/source),
   --host (127.0.0.1), --port (8000), --fail-first (0), --delay (0.0).
2. Lire ``<source>/<dataset>/stores.json`` au démarrage ; fichier absent → message clair et code 1.
3. ``http.server.ThreadingHTTPServer`` + un ``BaseHTTPRequestHandler`` :
   - ``GET /health``          → 200 ``{"status": "ok"}``
   - ``GET /api/v1/stores``   → 200, le contenu JSON (``Content-Type: application/json; charset=utf-8``)
   - autre chemin             → 404 ``{"error": "not found"}``
   - les N premières requêtes vers /api/v1/stores → 503 si ``--fail-first N`` (compteur protégé
     par ``threading.Lock``)
   - ``time.sleep(delay)`` avant de répondre si ``--delay``
4. Exposer une fonction ``make_server(payload, host, port, fail_first=0, delay=0.0)`` qui retourne
   le serveur SANS le démarrer : les tests l'utiliseront avec ``port=0`` dans un thread.
5. Tests : ``tests/reliability/test_serve_api.py`` (200, 404, 503 puis 200).
"""

from __future__ import annotations


def main(argv: list[str] | None = None) -> int:
    raise NotImplementedError("Noura : implémenter le serveur API des magasins")


if __name__ == "__main__":
    raise SystemExit(main())
