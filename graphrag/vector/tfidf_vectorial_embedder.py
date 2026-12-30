"""Embedder vectorial basado en TF-IDF de n-gramas de caracteres."""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from scipy.sparse import spmatrix
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from graphrag.vector.base_vectorial_embedder import BaseVectorialEmbedder


class TfidfVectorialEmbedder(BaseVectorialEmbedder):
    """Calcula similitud coseno mediante TF-IDF de n-gramas de caracteres.

    No requiere descarga de modelos externos y resulta robusto frente a
    variaciones morfológicas y tildes en español (``strip_accents='unicode'``).

    Attributes:
        vectorizer: Instancia configurada de ``TfidfVectorizer``.
        matrix: Matriz dispersa TF-IDF del corpus indexado (o ``None`` antes de ``fit``).
    """

    vectorizer: TfidfVectorizer
    matrix: spmatrix | None

    def __init__(self, ngram_min: int = 3, ngram_max: int = 5) -> None:
        """Inicializa el vectorizador TF-IDF con el rango de n-gramas indicado.

        Args:
            ngram_min: Longitud mínima de n-gramas de caracteres.
            ngram_max: Longitud máxima de n-gramas de caracteres.
        """
        self.vectorizer = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(ngram_min, ngram_max),
            strip_accents="unicode",
            lowercase=True,
        )
        self.matrix = None

    def fit(self, texts: Sequence[str]) -> None:
        """Ajusta el vocabulario TF-IDF y construye la matriz de hechos.

        Args:
            texts: Lista de frases verbalizadas a indexar.
        """
        if not texts:
            self.matrix = None
            return
        self.matrix = self.vectorizer.fit_transform(texts)

    def score(self, query: str) -> np.ndarray:
        """Devuelve la similitud coseno entre ``query`` y todos los hechos indexados.

        Args:
            query: Pregunta en lenguaje natural.

        Returns:
            Vector 1D de similitudes en ``[0.0, 1.0]``.
        """
        if self.matrix is None:
            return np.array([], dtype=float)
        query_vec = self.vectorizer.transform([query])
        return cosine_similarity(query_vec, self.matrix)[0]
