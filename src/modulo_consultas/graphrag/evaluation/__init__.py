"""Exporta los componentes del subsistema de evaluación (Apartado E)."""

from __future__ import annotations

from graphrag.evaluation.evaluation_question import EvaluationQuestion
from graphrag.evaluation.evaluation_record import EvaluationRecord
from graphrag.evaluation.graphrag_evaluator import GraphRAGEvaluator

__all__ = [
    "EvaluationQuestion",
    "EvaluationRecord",
    "GraphRAGEvaluator",
]
