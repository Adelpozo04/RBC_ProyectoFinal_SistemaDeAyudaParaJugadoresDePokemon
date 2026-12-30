"""Interfaz abstracta para motores de similitud vectorial sobre hechos verbalizados."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence

import numpy as np


class BaseVectorialEmbedder(ABC):
    """Contrato común que deben implementar todos los embedders textuales.

    Permite intercambiar TF-IDF, ``SentenceTransformer`` o cualquier otro
    modelo desde configuración JSON sin modificar ``VectorialRetriever``.
    """

    @abstractmethod
    def fit(self, texts: Sequence[str]) -> None:
        """Indexa el corpus de hechos verbalizados.

        Args:
            texts: Secuencia ordenada de frases que describen las tripletas.
        """

    @abstractmethod
    def score(self, query: str) -> np.ndarray:
        """Calcula el vector de similitudes entre ``query`` y cada texto indexado.

        Args:
            query: Pregunta del usuario en lenguaje natural.

        Returns:
            Array 1D ``numpy.ndarray`` con una puntuación por texto indexado.
        """
