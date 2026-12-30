"""Exporta las estructuras de datos de dominio del paquete GraphRAG."""

from __future__ import annotations

from graphrag.domain.chat_response import ChatResponse
from graphrag.domain.fact import Fact
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.domain.validation_result import ValidationResult

__all__ = [
    "ChatResponse",
    "Fact",
    "GraphSchema",
    "RetrievalResult",
    "ValidationResult",
]
