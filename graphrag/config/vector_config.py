"""Configuración del recuperador vectorial sobre el grafo (Apartado D)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

VectorBackend = Literal["tfidf", "sentence_transformer"]
SelectionStrategy = Literal["top_k_only", "expand_1hop", "expand_1hop_balanced"]

VALID_BACKENDS: tuple[str, ...] = ("tfidf", "sentence_transformer")
VALID_STRATEGIES: tuple[str, ...] = (
    "top_k_only",
    "expand_1hop",
    "expand_1hop_balanced",
)


@dataclass
class VectorConfig:
    """Controla el motor de similitud y la selección de tripletas en ``VectorialRetriever``.

    Attributes:
        backend: Motor de vectorización textual (``tfidf`` o ``sentence_transformer``).
        model_name: Identificador del modelo neuronal (solo si ``backend`` es
            ``sentence_transformer``).
        tfidf_ngram_min: Longitud mínima de n-gramas de caracteres para TF-IDF.
        tfidf_ngram_max: Longitud máxima de n-gramas de caracteres para TF-IDF.
        top_k_seeds: Número de hechos semilla más similares usados para localizar
            entidades ancla.
        max_triples: Número máximo de tripletas/hechos verbalizados a devolver.
        min_similarity: Umbral mínimo de similitud coseno para aceptar un hecho.
        selection_strategy: Política de expansión y selección del subgrafo:
            - ``top_k_only``: devuelve directamente los ``max_triples`` más similares.
            - ``expand_1hop``: expande 1 salto desde las entidades ancla y ordena
              por similitud hasta ``max_triples``.
            - ``expand_1hop_balanced``: igual que ``expand_1hop``, repartiendo una
              cuota equitativa por entidad ancla para evitar que un nodo muy
              conectado acapare todo el contexto.
        include_provenance: Si es ``True``, recupera ``local:descripcion`` y
            ``local:location`` de las entidades ancla.
    """

    backend: VectorBackend = "tfidf"
    model_name: str = "paraphrase-multilingual-MiniLM-L12-v2"
    tfidf_ngram_min: int = 3
    tfidf_ngram_max: int = 5
    top_k_seeds: int = 8
    max_triples: int = 30
    min_similarity: float = 0.05
    selection_strategy: SelectionStrategy = "expand_1hop"
    include_provenance: bool = True

    def __post_init__(self) -> None:
        if self.backend not in VALID_BACKENDS:
            raise ValueError(f"Backend vectorial no válido: {self.backend!r}")
        if self.selection_strategy not in VALID_STRATEGIES:
            raise ValueError(
                f"Estrategia de selección vectorial no válida: {self.selection_strategy!r}"
            )
        if self.top_k_seeds < 1 or self.max_triples < 1:
            raise ValueError("top_k_seeds y max_triples deben ser >= 1")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VectorConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            backend=data.get("backend", "tfidf"),
            model_name=str(
                data.get("model_name", "paraphrase-multilingual-MiniLM-L12-v2")
            ),
            tfidf_ngram_min=int(data.get("tfidf_ngram_min", 3)),
            tfidf_ngram_max=int(data.get("tfidf_ngram_max", 5)),
            top_k_seeds=int(data.get("top_k_seeds", 8)),
            max_triples=int(data.get("max_triples", 30)),
            min_similarity=float(data.get("min_similarity", 0.05)),
            selection_strategy=data.get("selection_strategy", "expand_1hop"),
            include_provenance=bool(data.get("include_provenance", True)),
        )
