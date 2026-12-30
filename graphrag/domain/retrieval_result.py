"""Estructura de datos unificada para cualquier resultado de recuperación GraphRAG."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from graphrag.domain.fact import Fact
from graphrag.domain.validation_result import ValidationResult


@dataclass
class RetrievalResult:
    """Contrato de salida común para SPARQL, recuperación vectorial y el manager híbrido.

    Permite que tanto la capa de chat como el futuro módulo de evaluación
    inspeccionen los resultados de forma uniforme con independencia de la
    estrategia empleada.

    Attributes:
        question: Pregunta original formulada por el usuario.
        strategy_used: Identificador del camino ejecutado (p. ej. ``sparql:rules``,
            ``vector:tfidf`` o ``hybrid:sparql+vector``).
        rows: Conjunto de tuplas con las filas devueltas por SPARQL (o ``None`` si
            no se ejecutó SPARQL con éxito).
        facts: Lista de hechos verbalizados recuperados del grafo.
        provenance: Fragmentos textuales de respaldo (p. ej. descripciones de Pokédex,
            localizaciones o enlaces externos) asociados a las entidades recuperadas.
        sparql_query: Consulta SPARQL generada (si intervino el recuperador SPARQL).
        validation: Resultado de la validación de la consulta SPARQL (si aplica).
        elapsed_ms: Tiempo total invertido en la recuperación, en milisegundos.
        metadata: Información adicional útil para depuración y métricas (p. ej.
            número de reintentos, puntuaciones de similitud o tamaño del contexto).
    """

    question: str
    strategy_used: str
    rows: set[tuple[str, ...]] | None = None
    facts: list[Fact] = field(default_factory=list)
    provenance: list[str] = field(default_factory=list)
    sparql_query: str | None = None
    validation: ValidationResult | None = None
    elapsed_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    def has_results(self) -> bool:
        """Indica si el resultado contiene filas SPARQL útiles o hechos verbalizados."""
        has_rows = bool(self.rows) and self.rows != {("",)}
        return has_rows or bool(self.facts)

    def context_size(self) -> int:
        """Devuelve una medida aproximada del tamaño del contexto recuperado."""
        row_count = len(self.rows) if self.rows else 0
        return row_count + len(self.facts) + len(self.provenance)
