"""Estructura de datos que representa una pregunta de evaluación con su respuesta esperada."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class EvaluationQuestion:
    """Modela una pregunta del benchmark YAML junto a su respuesta esperada.

    Attributes:
        id: Identificador único de la pregunta (p. ej. ``Q01``).
        tipo: Categoría de la pregunta (``factual``, ``lista``, ``recuento``,
            ``agregación``, ``multi-salto``, ``comparación``, ``booleana``,
            ``procedencia``, ``global``).
        pregunta: Redacción original en español.
        parafrasis: Reformulación alternativa con la misma respuesta esperada.
        sparql: Consulta SPARQL de referencia o ``None`` para preguntas globales.
        respuesta_esperada: Conjunto de tuplas que consideramos correcto, obtenido
            al ejecutar ``sparql`` sobre el grafo, o ``None`` si ``sparql`` es ``None``.
    """

    id: str
    tipo: str
    pregunta: str
    parafrasis: str | None = None
    sparql: str | None = None
    respuesta_esperada: set[tuple[str, ...]] | None = None
