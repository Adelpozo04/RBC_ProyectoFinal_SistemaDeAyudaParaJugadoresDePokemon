"""Cliente HTTP para ejecutar consultas SPARQL contra Wikidata."""

import time
from collections.abc import Sequence
from typing import TypeAlias, cast

import pandas as pd
import requests


WikidataBinding: TypeAlias = dict[str, dict[str, str]]


class WikidataQuery:
    """Ejecuta consultas SPARQL y adapta sus resultados JSON.

    Las respuestas 429, los errores temporales 5xx y los timeouts se reintentan.
    Los errores HTTP no temporales, las respuestas mal formadas y el agotamiento
    de reintentos se notifican mediante excepciones, sin sustituirlos por una
    lista vacía.
    """

    endpoint: str = "https://query.wikidata.org/sparql"
    session: requests.Session

    def __init__(
        self, user_agent: str = "SBC-Course/1.0 (contacto: TU_EMAIL)"
    ) -> None:
        """Crea una sesión HTTP; permite configurar un User-Agent identificable.

        Antes de consultar Wikidata, sustituye el contacto de ejemplo por uno
        real mediante el argumento `user_agent`.
        """
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": user_agent,
                "Accept": "application/sparql-results+json",
            }
        )

    def execute_query(
        self, query: str, max_retries: int = 4, timeout: float = 70
    ) -> list[WikidataBinding]:
        """Ejecuta la consulta y devuelve sus bindings SPARQL.

        `max_retries` es el número máximo de intentos totales. Se reintentan
        timeouts, respuestas 429 y errores HTTP 500/502/503/504. Otros errores
        HTTP se propagan inmediatamente; si se agotan los intentos, se propaga
        el último error.
        """
        if max_retries < 1:
            raise ValueError("max_retries debe ser al menos 1")
        if timeout <= 0:
            raise ValueError("timeout debe ser mayor que 0")

        for attempt in range(max_retries):
            try:
                response = self.session.get(
                    self.endpoint,
                    params={"query": query},
                    timeout=timeout,
                )

                if response.status_code == 429:
                    if attempt == max_retries - 1:
                        response.raise_for_status()
                    retry_after = response.headers.get("Retry-After")
                    wait = (
                        int(retry_after)
                        if retry_after and retry_after.isdigit()
                        else 60 * (attempt + 1)
                    )
                    time.sleep(wait)
                    continue

                if response.status_code in (500, 502, 503, 504):
                    if attempt == max_retries - 1:
                        response.raise_for_status()
                    time.sleep(10 * (2**attempt))
                    continue

                response.raise_for_status()
                return self._extract_bindings(response.json())

            except requests.exceptions.Timeout:
                if attempt == max_retries - 1:
                    raise
                time.sleep(10 * (attempt + 1))

        raise RuntimeError("La consulta SPARQL terminó sin resultado ni excepción")

    @staticmethod
    def _extract_bindings(payload: object) -> list[WikidataBinding]:
        """Valida la forma básica de una respuesta SPARQL JSON."""
        if not isinstance(payload, dict):
            raise ValueError("La respuesta SPARQL debe ser un objeto JSON")
        results = payload.get("results")
        if not isinstance(results, dict):
            raise ValueError("La respuesta SPARQL no contiene 'results'")
        bindings = results.get("bindings")
        if not isinstance(bindings, list):
            raise ValueError("La respuesta SPARQL no contiene la lista 'bindings'")

        for binding in bindings:
            if not isinstance(binding, dict):
                raise ValueError("Cada binding SPARQL debe ser un objeto")
            for value in binding.values():
                if not isinstance(value, dict) or not isinstance(
                    value.get("value"), str
                ) or any(not isinstance(field, str) for field in value.values()):
                    raise ValueError("Cada valor SPARQL debe incluir un 'value' textual")

        return cast(list[WikidataBinding], bindings)

    @staticmethod
    def results_to_dataframe(
        results: Sequence[WikidataBinding],
    ) -> pd.DataFrame:
        """Convierte bindings SPARQL a un DataFrame, preservando variables faltantes."""
        if not results:
            return pd.DataFrame()

        columns = list(results[0].keys())
        data = [
            {
                column: (
                    result[column]["value"] if column in result else None
                )
                for column in columns
            }
            for result in results
        ]
        return pd.DataFrame(data, columns=columns)
