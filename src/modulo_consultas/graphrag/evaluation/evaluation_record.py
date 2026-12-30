"""Estructura de datos para una fila individual de evaluación (config x pregunta x variante)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class EvaluationRecord:
    """Almacena las métricas de una ejecución concreta durante el Apartado E.

    Attributes:
        config_name: Nombre de la configuración JSON evaluada.
        question_id: Identificador de la pregunta (p. ej. ``Q01``).
        tipo: Categoría de la pregunta.
        variante: ``"pregunta"`` (original) o ``"parafrasis"``.
        strategy_used: Estrategia efectiva devuelta por ``GraphRAGManager``.
        ruta_efectiva: Ruta normalizada (``rules``, ``llm``, ``vector_only``,
            ``fallback_vector``, ``parallel_merge`` u ``other``).
        fallback_activado: ``True`` si se activó el recuperador secundario por
            fallo o resultado vacío del primario.
        has_results: Indica si el sistema devolvió filas SPARQL o hechos.
        cubre_sparql: Indica si se generó una consulta SPARQL válida.
        ejecuta_sin_error: ``True`` si la consulta pasó ``SPARQLValidator`` y
            no lanzó excepción (aunque devolviera 0 filas).
        acierto_sparql: Indica si las filas SPARQL coinciden exactamente con la
            respuesta esperada (la que consideramos correcta).
        motivo_fallo_sparql: Diagnóstico estructurado del pipeline SPARQL
            (``ok``, ``empty_result``, ``syntax_error``, ``schema_hallucination``,
            ``unbound_variable``, ``forbidden_operation``, ``no_query``,
            ``not_applicable`` o ``validation_error``).
        recall_contexto: Fracción de piezas de la respuesta esperada presentes en
            el contexto recuperado (``None`` para preguntas booleanas o globales).
        n_contexto: Tamaño aproximado del contexto (filas + hechos + procedencia).
        elapsed_ms: Latencia total de recuperación en milisegundos.
        llm_sparql_ms: Tiempo invertido específicamente en llamadas al LLM para
            generar consultas SPARQL (``0.0`` si no intervino el LLM).
        llm_invocado: ``True`` si hubo al menos una llamada al LLM para generar SPARQL.
        llm_intentos: Número de intentos de generación SPARQL con LLM (``0`` si
            no se invocó).
    """

    config_name: str
    question_id: str
    tipo: str
    variante: str
    strategy_used: str
    has_results: bool
    cubre_sparql: bool
    acierto_sparql: bool | None
    recall_contexto: float | None
    n_contexto: int
    elapsed_ms: float
    llm_sparql_ms: float = 0.0
    ruta_efectiva: str = "other"
    fallback_activado: bool = False
    llm_invocado: bool = False
    llm_intentos: int = 0
    ejecuta_sin_error: bool = False
    motivo_fallo_sparql: str = "not_applicable"

    def to_dict(self) -> dict[str, Any]:
        """Convierte el registro en diccionario plano apto para ``pandas.DataFrame``."""
        return asdict(self)
