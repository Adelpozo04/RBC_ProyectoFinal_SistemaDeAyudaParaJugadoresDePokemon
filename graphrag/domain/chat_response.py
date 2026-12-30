"""Estructura de datos para la respuesta final presentada por el chat."""

from __future__ import annotations

from dataclasses import dataclass, field

from graphrag.domain.retrieval_result import RetrievalResult


@dataclass
class ChatResponse:
    """Encapsula la respuesta legible del chat junto con su trazabilidad completa.

    Attributes:
        question: Pregunta original realizada por el usuario.
        answer: Respuesta formateada (por plantilla o redactada por un LLM).
        retrieval: Resultado estructurado devuelto por ``GraphRAGManager``.
        provenance: Fragmentos de respaldo seleccionados para mostrar al usuario.
        sparql_query: Consulta SPARQL asociada, si existe y se solicita mostrarla.
    """

    question: str
    answer: str
    retrieval: RetrievalResult
    provenance: list[str] = field(default_factory=list)
    sparql_query: str | None = None
