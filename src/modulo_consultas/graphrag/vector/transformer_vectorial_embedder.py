"""Embedder vectorial basado en embeddings neuronales (SentenceTransformers)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from graphrag.vector.base_vectorial_embedder import BaseVectorialEmbedder


class TransformerVectorialEmbedder(BaseVectorialEmbedder):
    """Calcula similitud coseno usando modelos densos de ``sentence-transformers``.

    La librería ``sentence_transformers`` se importa de forma diferida para no
    exigir su instalación cuando el usuario trabaja con el backend TF-IDF.

    Attributes:
        model_name: Identificador del modelo de HuggingFace / SentenceTransformers.
        model: Instancia cargada de ``SentenceTransformer`` (carga perezosa).
        embeddings: Matriz 2D normalizada con los embeddings del corpus.
    """

    model_name: str
    model: Any
    embeddings: np.ndarray | None

    def __init__(
        self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    ) -> None:
        """Inicializa el embedder con el nombre del modelo multilingüe deseado.

        Args:
            model_name: Nombre del modelo en ``sentence-transformers``.
        """
        self.model_name = model_name
        self.model = None
        self.embeddings = None

    def _ensure_model(self) -> Any:
        """Carga el modelo neuronal la primera vez que se necesita."""
        if self.model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise ImportError(
                    "Para usar el backend 'sentence_transformer' instala el paquete "
                    "con: pip install sentence-transformers"
                ) from exc
            self.model = SentenceTransformer(self.model_name)
        return self.model

    def fit(self, texts: Sequence[str]) -> None:
        """Codifica todas las frases del corpus con embeddings normalizados L2.

        Args:
            texts: Lista de hechos verbalizados a indexar.
        """
        if not texts:
            self.embeddings = None
            return
        model = self._ensure_model()
        self.embeddings = np.asarray(
            model.encode(list(texts), normalize_embeddings=True),
            dtype=float,
        )

    def score(self, query: str) -> np.ndarray:
        """Calcula el producto escalar (coseno normalizado) entre ``query`` y el corpus.

        Args:
            query: Pregunta en lenguaje natural.

        Returns:
            Vector 1D de similitudes coseno.
        """
        if self.embeddings is None:
            return np.array([], dtype=float)
        model = self._ensure_model()
        query_emb = np.asarray(
            model.encode([query], normalize_embeddings=True)[0],
            dtype=float,
        )
        return self.embeddings @ query_emb
