"""Estructura de datos para el resultado de la validación de una consulta SPARQL."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ValidationResult:
    """Almacena el diagnóstico completo producido por ``SPARQLValidator``.

    Attributes:
        is_valid: Indica si la consulta superó todas las comprobaciones obligatorias.
        errors: Lista de errores críticos que impiden ejecutar la consulta.
        warnings: Lista de avisos no bloqueantes (p. ej. entidades no encontradas).
        normalized_query: Consulta saneada y con prefijos/LIMIT normalizados, lista
            para ser ejecutada en ``rdflib`` si ``is_valid`` es ``True``.
        query_type: Tipo de consulta detectado (``SELECT``, ``ASK``, etc.) o ``None``.
    """

    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    normalized_query: str | None = None
    query_type: str | None = None
