"""Read user data (CSV, Excel, SQLite, JSON, HTTP API) as text tables and map them to a source schema."""

from __future__ import annotations

import io
import ipaddress
import json
import socket
import sqlite3
import tempfile
from collections.abc import Mapping
from contextlib import closing
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests

from retail_bi.contracts import SourceSchema
from retail_bi.errors import SourceSchemaError, TransientSourceError
from retail_bi.extract.base import normalize_column_name

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 500_000
EXTENSIONS = ("csv", "xlsx", "db", "sqlite", "sqlite3", "json")
_NUMERIC = ("quantity", "unit_price_mad", "discount_rate", "unit_cost_mad")

#: French and common alternative headers, used to pre-fill the column mapping.
ALIASES: dict[str, tuple[str, ...]] = {
    "line_id": ("id_ligne", "ligne"),
    "order_id": ("id_commande", "commande", "order", "num_commande"),
    "order_date": ("date", "date_commande", "date_vente"),
    "product_id": ("id_produit", "code_produit", "sku"),
    "customer_id": ("id_client", "code_client", "client_id"),
    "store_id": ("id_magasin", "code_magasin", "magasin_id"),
    "quantity": ("quantite", "quantit", "qte", "qty"),
    "unit_price_mad": ("prix_unitaire", "prix", "price", "unit_price"),
    "discount_rate": ("remise", "discount"),
    "status": ("statut", "etat"),
    "product_name": ("nom_produit", "produit", "name", "nom", "designation"),
    "category": ("categorie", "cat_gorie"),
    "unit_cost_mad": ("cout_unitaire", "cout", "cost", "unit_cost"),
    "customer_name": ("nom_client", "client", "name", "nom"),
    "segment": ("type_client",),
    "city": ("ville",),
    "store_name": ("nom_magasin", "magasin", "name", "nom"),
    "region": ("r_gion",),
}


def _kind(filename: str) -> str:
    ext = Path(filename).suffix.lower().lstrip(".")
    if ext not in EXTENSIONS:
        raise SourceSchemaError(f"Format non pris en charge : .{ext}")
    return "sqlite" if ext in ("db", "sqlite", "sqlite3") else ext


def _with_sqlite(data: bytes, query: str) -> pd.DataFrame:
    """Open an uploaded database read-only from a temporary copy."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "upload.sqlite"
        path.write_bytes(data)
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as conn:
            return pd.read_sql_query(query, conn)


def list_tables(data: bytes, filename: str) -> list[str]:
    """Sheet names (Excel) or table names (SQLite); empty for single-table formats."""
    kind = _kind(filename)
    try:
        if kind == "xlsx":
            with pd.ExcelFile(io.BytesIO(data)) as book:
                return [str(name) for name in book.sheet_names]
        if kind == "sqlite":
            found = _with_sqlite(data, "SELECT name FROM sqlite_master WHERE type IN ('table', 'view') ORDER BY name")
            return [str(name) for name in found["name"]]
    except Exception as exc:  # third-party parsers raise many types for a damaged file
        raise SourceSchemaError(f"Fichier illisible : {exc}") from exc
    return []


def _records(payload: object) -> pd.DataFrame:
    """A JSON list of objects, or an object that holds one (``{"data": [...]}``)."""
    if isinstance(payload, dict):
        preferred = payload.get("data")
        payload = preferred if isinstance(preferred, list) else next(
            (v for v in payload.values() if isinstance(v, list)), None)
    if not isinstance(payload, list) or not all(isinstance(row, dict) for row in payload):
        raise SourceSchemaError("Le JSON doit contenir une liste d'objets.")
    return pd.DataFrame(payload)


def _csv(data: bytes) -> pd.DataFrame:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    header = text.split("\n", 1)[0]
    sep = max((",", ";", "\t", "|"), key=header.count)
    frame = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, keep_default_na=False)
    frame.attrs["decimal_comma"] = sep == ";"
    return frame


def _as_text(frame: pd.DataFrame) -> pd.DataFrame:
    if len(frame) > MAX_ROWS:
        raise SourceSchemaError(f"Trop de lignes : {len(frame)} (maximum {MAX_ROWS}).")
    out = frame.astype(object).where(frame.notna(), "").astype(str)
    out.attrs = dict(frame.attrs)
    return out


def read_table(data: bytes, filename: str, table: str | None = None) -> pd.DataFrame:
    if len(data) > MAX_BYTES:
        raise SourceSchemaError("Fichier trop volumineux (maximum 50 Mo).")
    kind = _kind(filename)
    try:
        if kind == "csv":
            frame = _csv(data)
        elif kind == "xlsx":
            frame = pd.read_excel(io.BytesIO(data), sheet_name=table or 0, dtype=str, keep_default_na=False)
        elif kind == "json":
            frame = _records(json.loads(data.decode("utf-8-sig")))
        else:
            names = list_tables(data, filename)
            chosen = table or (names[0] if names else None)
            if chosen not in names:
                raise SourceSchemaError("Table introuvable dans la base SQLite.")
            quoted = str(chosen).replace('"', '""')
            frame = _with_sqlite(data, f'SELECT * FROM "{quoted}"')  # name checked against sqlite_master
    except SourceSchemaError:
        raise
    except Exception as exc:  # third-party parsers raise many types for a damaged file
        raise SourceSchemaError(f"Fichier illisible : {exc}") from exc
    return _as_text(frame)


def check_url(url: str, allow_private: bool) -> None:
    """Refuse non-HTTP schemes and cloud metadata addresses; on a shared server, private networks too."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SourceSchemaError("Adresse invalide : elle doit commencer par http:// ou https://")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parsed.hostname, None)}
    except OSError as exc:
        raise TransientSourceError(f"Serveur introuvable : {parsed.hostname}") from exc
    for text in addresses:
        ip = ipaddress.ip_address(str(text).split("%")[0])
        if ip.is_link_local or ip.is_multicast or ip.is_unspecified or (not allow_private and not ip.is_global):
            raise SourceSchemaError(f"Adresse réseau interdite : {parsed.hostname}")


def fetch_api(url: str, token: str = "", allow_private: bool = True) -> pd.DataFrame:
    """GET a JSON (or CSV) endpoint. No redirects, size-capped; the token is never stored."""
    check_url(url, allow_private)
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        with requests.get(url, headers=headers, timeout=(3.05, 30), stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                raise SourceSchemaError(f"L'API a répondu {response.status_code}.")
            body = bytearray()
            for chunk in response.iter_content(65_536):
                body.extend(chunk)
                if len(body) > MAX_BYTES:
                    raise SourceSchemaError("Réponse trop volumineuse (maximum 50 Mo).")
            is_csv = "csv" in response.headers.get("Content-Type", "")
    except requests.RequestException as exc:
        raise TransientSourceError(f"API injoignable : {type(exc).__name__}") from exc
    return read_table(bytes(body), "api.csv" if is_csv else "api.json")


def suggest_mapping(columns: list[str], schema: SourceSchema) -> dict[str, str | None]:
    """Required column -> incoming column, matched by normalized name then known aliases."""
    by_name = {normalize_column_name(c): c for c in columns}
    out: dict[str, str | None] = {}
    used: set[str] = set()
    for target in schema.columns:
        names = (target, *ALIASES.get(target, ()))
        found = next((by_name[n] for n in names if n in by_name and by_name[n] not in used), None)
        out[target] = found
        if found is not None:
            used.add(found)
    return out


def apply_mapping(frame: pd.DataFrame, schema: SourceSchema, mapping: Mapping[str, str | None]) -> pd.DataFrame:
    """Keep the contract columns only, and tidy the formats spreadsheets usually produce."""
    missing = [c for c in schema.columns if not mapping.get(c)]
    if missing:
        raise SourceSchemaError(f"Colonnes sans correspondance : {', '.join(missing)}")
    out = pd.DataFrame({c: frame[str(mapping[c])].astype(str).str.strip() for c in schema.columns})
    if frame.attrs.get("decimal_comma"):
        for column in set(_NUMERIC) & set(out.columns):
            out[column] = out[column].str.replace(r"[\s  ]", "", regex=True).str.replace(",", ".", regex=False)
    if "order_date" in out.columns:
        out["order_date"] = (out["order_date"].str.replace(r"[ T]00:00:00(\.0+)?$", "", regex=True)
                             .str.replace(r"^(\d{2})/(\d{2})/(\d{4})$", r"\3-\2-\1", regex=True))
    return out
