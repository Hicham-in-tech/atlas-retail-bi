"""Stores REST API extractor (Requests, timeout and bounded retries).

Responsable : **Noura** (branche ``noura``). Tâche Notion : « Noura – Extracteur HTTP ».

À faire :
1. Construire une ``requests.Session`` avec ``HTTPAdapter(max_retries=Retry(...))`` :
   ``total=config.retries``, ``backoff_factor=config.backoff_factor``,
   ``status_forcelist=(502, 503, 504)``, ``allowed_methods=("GET",)``.
2. ``GET {base_url}/api/v1/stores`` avec ``timeout=(connect_timeout_s, read_timeout_s)``.
3. Erreurs → exceptions du projet (toujours ``raise ... from exc``) :
   - ``requests.ConnectionError`` / ``requests.Timeout`` / ``RetryError`` / 5xx → ``TransientSourceError``
   - 404 ou JSON sans clé ``"data"`` → ``SourceSchemaError``
4. Retourner ``pd.DataFrame(payload["data"]).astype(str)``.
5. Tests ``tests/unit/test_http_source.py`` : lancer ``scripts/serve_api.py`` sur un port libre
   dans un thread ; vérifier le succès, ``--fail-first 2`` (succès après retries) et ``--delay``
   (→ ``TransientSourceError``).
"""

from __future__ import annotations

import pandas as pd

from retail_bi.config import HttpConfig
from retail_bi.contracts import STORES
from retail_bi.extract.base import Extractor
from retail_bi.models import RunContext

STORES_ENDPOINT = "/api/v1/stores"


class HttpExtractor(Extractor):
    schema = STORES

    def __init__(self, config: HttpConfig) -> None:
        self.config = config

    @property
    def location(self) -> str:
        return self.config.base_url.rstrip("/") + STORES_ENDPOINT

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        raise NotImplementedError("Noura : implémenter l'appel HTTP avec timeout et retry")
