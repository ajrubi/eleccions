# SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
# SPDX-License-Identifier: EUPL-1.2
"""Client for the "Cens electoral" data source (aggregated, per mesa).

Today this is a public, anonymized CSV published on GitHub
(public_eleccions_cens.csv): one row per censused elector, with NO
personal identifier (no DNI, no name) — only demographic attributes (age,
sex, studies, birth continent) plus the mesa/districte/secció where each
elector is registered to vote. Because nothing in it is personally
identifying, this data can be aggregated freely, unlike the future
per-elector "cerca per DNI" lookup (see blueprints/cens/routes.py — that
placeholder is untouched and will need its own, far more sensitive, API
with OAuth2/JWT, RBAC and audit logging).

This client stays deliberately thin: it fetches/caches the raw CSV and
hands back the convocatòries available plus the raw per-elector location
rows for one of them. The actual group-and-count aggregation into
per-mesa totals is view-specific business logic and lives in
blueprints/cens/services.py, not here.

Data quirks confirmed against the real dataset before writing this file:
  * There is no CODI_CONVOCATORIA column here (unlike the Resultats CSV):
    NOM_CONVOCATORIA is the only stable identifier for a convocatòria.
  * There is no precomputed per-mesa total: it must be derived by counting
    rows grouped by (DISTRICTE, SECCIO, MESA, COL_LEGI).
  * DISTRICTE/SECCIO are numeric-looking strings, MESA is a letter.
  * Today only one convocatòria exists in the data (Eleccions Municipals
    2023: 56.616 electors across 90 mesa groups), but the convocatòria
    list is always read from the data itself, so it keeps working
    unchanged when more convocatòries get published upstream.
"""
from __future__ import annotations

import io
import logging
import threading
import time
from typing import Any, Optional

import pandas as pd

from ..dataset_info import describe_dataframe
from .base_client import BaseApiClient

logger = logging.getLogger(__name__)

_LOCATION_COLUMNS = ["DISTRICTE", "SECCIO", "MESA", "COL_LEGI", "COL_LEGI_LLOC", "COL_LEGI_URL"]


class CensApiClient:
    """Cached access to convocatòries and per-elector mesa-location rows."""

    _LOG_NAME = "Cens"

    def __init__(
        self,
        base_url: str,
        csv_path: str,
        ttl_seconds: int = 300,
        timeout: float = 10,
        max_retries: int = 3,
    ):
        self._http = BaseApiClient(base_url=base_url, timeout=timeout, max_retries=max_retries)
        self._csv_path = csv_path
        self._ttl_seconds = ttl_seconds
        self._lock = threading.Lock()
        self._cached_df: Optional[pd.DataFrame] = None
        self._cached_at: float = 0.0
        self._etag: Optional[str] = None
        self._last_modified: Optional[str] = None

    def _parse_csv(self, raw_csv: str) -> pd.DataFrame:
        df = pd.read_csv(io.StringIO(raw_csv), dtype=str)
        df["ANY_CONVOCATORIA"] = pd.to_numeric(df["ANY_CONVOCATORIA"], errors="coerce").fillna(0).astype(int)
        return df

    def _get_dataframe(self, force_refresh: bool = False) -> pd.DataFrame:
        """DataFrame en memòria, sempre al dia amb el CSV publicat.

        Cada TTL segons es pregunta al servidor si el fitxer ha canviat (GET
        condicional amb ETag): si no ha canviat (HTTP 304) es continua fent
        servir la còpia en memòria sense descarregar res; si ha canviat, es
        descarrega i es torna a carregar. force_refresh força la descàrrega.
        """
        with self._lock:
            is_stale = (time.monotonic() - self._cached_at) > self._ttl_seconds
            if self._cached_df is None or is_stale or force_refresh:
                use_cache = self._cached_df is not None and not force_refresh
                changed, raw_csv, etag, last_modified = self._http.get_if_changed(
                    self._csv_path,
                    etag=self._etag if use_cache else None,
                    last_modified=self._last_modified if use_cache else None,
                )
                if changed:
                    self._cached_df = self._parse_csv(raw_csv)
                    self._etag, self._last_modified = etag, last_modified
                    logger.info("%s CSV (re)carregat: %d files", self._LOG_NAME, len(self._cached_df))
                self._cached_at = time.monotonic()
            return self._cached_df

    def get_dataset_info(self, force_refresh: bool = False) -> dict[str, Any]:
        """Esquema (columnes/tipus/comptatges) del CSV cru, per a l'apartat "Dades"."""
        return describe_dataframe(self._get_dataframe(force_refresh=force_refresh))

    def get_convocatories(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        df = self._get_dataframe(force_refresh=force_refresh)
        convs = df[["NOM_CONVOCATORIA", "ANY_CONVOCATORIA"]].drop_duplicates()
        convs = convs.sort_values("ANY_CONVOCATORIA", ascending=False)
        return [
            {"nom": row["NOM_CONVOCATORIA"], "any": int(row["ANY_CONVOCATORIA"])}
            for _, row in convs.iterrows()
        ]

    def get_elector_location_rows(self, nom_convocatoria: str, force_refresh: bool = False) -> list[dict[str, str]]:
        """Una fila per elector censat (anonimitzat), només amb la seva
        ubicació de mesa (districte, secció, mesa, col·legi, adreça i enllaç
        al mapa). No es retorna ni s'usa cap altra dada personal.
        """
        df = self._get_dataframe(force_refresh=force_refresh)
        conv_df = df[df["NOM_CONVOCATORIA"] == nom_convocatoria]
        if conv_df.empty:
            raise ValueError(f"No existeix cap convocatòria amb nom {nom_convocatoria!r}")
        # COL_LEGI_LLOC (adreça) i COL_LEGI_URL (Google Maps) són opcionals: si
        # una càrrega antiga del CSV no les porta, surten buides.
        return conv_df.reindex(columns=_LOCATION_COLUMNS).fillna("").to_dict("records")
