"""Stores REST API extractor (Requests, timeout and bounded retries). Task owner: Noura."""

from __future__ import annotations

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from retail_bi.config import HttpConfig
from retail_bi.contracts import STORES
from retail_bi.errors import SourceSchemaError, TransientSourceError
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

    def _session(self) -> requests.Session:
        retry = Retry(total=self.config.retries, backoff_factor=self.config.backoff_factor,
                      status_forcelist=(502, 503, 504), allowed_methods=("GET",))
        session = requests.Session()
        session.mount("http://", HTTPAdapter(max_retries=retry))
        session.mount("https://", HTTPAdapter(max_retries=retry))
        return session

    def _read(self, ctx: RunContext) -> pd.DataFrame:
        timeout = (self.config.connect_timeout_s, self.config.read_timeout_s)
        try:
            with self._session() as session:
                response = session.get(self.location, timeout=timeout)
        except requests.RequestException as exc:  # connection, timeout, retries exhausted
            raise TransientSourceError(f"stores API unreachable at {self.location}: {exc}") from exc
        if response.status_code >= 500:
            raise TransientSourceError(f"stores API answered {response.status_code} at {self.location}")
        if response.status_code != 200:
            raise SourceSchemaError(f"stores API answered {response.status_code} at {self.location}")
        try:
            return pd.DataFrame(response.json()["data"]).astype(str)
        except (ValueError, KeyError, TypeError) as exc:
            raise SourceSchemaError(f"unexpected stores payload from {self.location}: {exc}") from exc
