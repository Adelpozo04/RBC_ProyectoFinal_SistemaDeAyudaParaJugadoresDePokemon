"""Recuperador semántico vectorial sobre hechos verbalizados del grafo (Apartado D)."""

from __future__ import annotations

import time
from collections import defaultdict

import numpy as np
from rdflib import Graph, URIRef

from graphrag.config.vector_config import VectorConfig
from graphrag.domain.fact import Fact
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.vector.base_vectorial_embedder import BaseVectorialEmbedder
from graphrag.vector.tfidf_vectorial_embedder import TfidfVectorialEmbedder
from graphrag.vector.transformer_vectorial_embedder import TransformerVectorialEmbedder


class VectorialRetriever:
    """Recupera subgrafos relevantes mediante similitud vectorial sobre tripletas.

    Flujo general:
      1. Indexa los ``Fact`` producidos por ``TripleVerbalizer`` usando el
         ``BaseVectorialEmbedder`` configurado (TF-IDF o SentenceTransformers).
      2. Dada una pregunta, calcula la similitud con todos los hechos.
      3. Selecciona tripletas según ``config.selection_strategy``:
         - ``top_k_only``: devuelve los ``max_triples`` hechos con mayor similitud.
         - ``expand_1hop``: extrae entidades ancla de los ``top_k_seeds`` mejores
           hechos, expande a sus vecinos a 1 salto y ordena por similitud.
         - ``expand_1hop_balanced``: igual que ``expand_1hop``, repartiendo una
           cuota por entidad ancla para evitar que un nodo con decenas de
           relaciones monopolice el límite ``max_triples``.
      4. Opcionalmente adjunta fragmentos de procedencia (``local:descripcion``
         y ``local:location``) de las entidades ancla.

    Attributes:
        graph: Grafo RDF fuente (usado para extraer procedencia).
        schema: Esquema extraído del grafo (para filtrar clases como anclas).
        facts: Lista ordenada de hechos verbalizados indexados.
        config: Parámetros de backend, top-k, límite y estrategia de selección.
        embedder: Motor de similitud textual activo.
    """

    graph: Graph
    schema: GraphSchema
    facts: list[Fact]
    config: VectorConfig
    embedder: BaseVectorialEmbedder

    def __init__(
        self,
        graph: Graph,
        schema: GraphSchema,
        facts: list[Fact],
        config: VectorConfig | None = None,
        embedder: BaseVectorialEmbedder | None = None,
    ) -> None:
        """Inicializa el recuperador e indexa los hechos recibidos.

        Args:
            graph: Grafo RDF del dominio Pokémon.
            schema: Instancia de ``GraphSchema`` asociada al grafo.
            facts: Lista de ``Fact`` generada por ``TripleVerbalizer``.
            config: Configuración vectorial. Si se omite, usa TF-IDF + 1-hop.
            embedder: Embedder personalizado opcional; si es ``None``, se crea
                según ``config.backend``.
        """
        self.graph = graph
        self.schema = schema
        self.facts = list(facts)
        self.config = config if config is not None else VectorConfig()
        self.embedder = (
            embedder if embedder is not None else self._build_embedder()
        )
        self.embedder.fit([fact.text for fact in self.facts])

    def _build_embedder(self) -> BaseVectorialEmbedder:
        """Instancia el embedder adecuado en función de ``config.backend``."""
        if self.config.backend == "sentence_transformer":
            return TransformerVectorialEmbedder(model_name=self.config.model_name)
        return TfidfVectorialEmbedder(
            ngram_min=self.config.tfidf_ngram_min,
            ngram_max=self.config.tfidf_ngram_max,
        )

    def retrieve(self, question: str) -> RetrievalResult:
        """Recupera los hechos y fragmentos más relevantes para una pregunta.

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            ``RetrievalResult`` con los hechos seleccionados, procedencia y métricas.
        """
        t0 = time.perf_counter()

        if not self.facts:
            return RetrievalResult(
                question=question,
                strategy_used=f"vector:{self.config.backend}",
                elapsed_ms=(time.perf_counter() - t0) * 1000.0,
                metadata={"backend": self.config.backend, "fact_count": 0},
            )

        # Paso 1: Puntuamos todos los hechos verbalizados frente a la pregunta.
        scores = self.embedder.score(question)
        ranked_indices = np.argsort(scores)[::-1]

        # Paso 2: Localizamos las semillas top-k por encima del umbral mínimo.
        seed_indices = [
            int(idx)
            for idx in ranked_indices[: self.config.top_k_seeds]
            if float(scores[idx]) >= self.config.min_similarity
        ]
        anchor_entities = self._extract_anchor_entities(seed_indices)

        # Paso 3: Aplicamos la política de selección configurada.
        selected_indices = self._select_fact_indices(
            ranked_indices=ranked_indices,
            scores=scores,
            anchor_entities=anchor_entities,
        )
        selected_facts = [self.facts[idx] for idx in selected_indices]

        # Paso 4: Recopilamos fragmentos de procedencia de las entidades ancla.
        provenance = (
            self._collect_provenance(anchor_entities)
            if self.config.include_provenance
            else []
        )

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        top_score = float(scores[selected_indices[0]]) if selected_indices else 0.0
        return RetrievalResult(
            question=question,
            strategy_used=f"vector:{self.config.backend}:{self.config.selection_strategy}",
            facts=selected_facts,
            provenance=provenance,
            elapsed_ms=elapsed_ms,
            metadata={
                "backend": self.config.backend,
                "selection_strategy": self.config.selection_strategy,
                "anchor_count": len(anchor_entities),
                "fact_count": len(selected_facts),
                "top_similarity": round(top_score, 4),
            },
        )

    def _extract_anchor_entities(self, seed_indices: list[int]) -> set[URIRef]:
        """Extrae sujetos y objetos URI de los hechos semilla, excluyendo clases OWL."""
        anchors: set[URIRef] = set()
        for idx in seed_indices:
            fact = self.facts[idx]
            anchors.add(fact.subject)
            if isinstance(fact.obj, URIRef):
                anchors.add(fact.obj)
        # Descartamos nodos de clase (p. ej. PocketMonster) para evitar expandir todo el grafo.
        return anchors - self.schema.classes

    def _select_fact_indices(
        self,
        ranked_indices: np.ndarray,
        scores: np.ndarray,
        anchor_entities: set[URIRef],
    ) -> list[int]:
        """Aplica la estrategia de selección configurada hasta ``config.max_triples``."""
        limit = self.config.max_triples

        # Estrategia A: Solo los hechos más similares directamente (sin expansión).
        if self.config.selection_strategy == "top_k_only" or not anchor_entities:
            return [
                int(idx)
                for idx in ranked_indices
                if float(scores[idx]) >= self.config.min_similarity
            ][:limit]

        # Candidatos a 1 salto: cualquier hecho cuyo sujeto u objeto sea una entidad ancla.
        neighbor_indices = [
            idx
            for idx, fact in enumerate(self.facts)
            if fact.subject in anchor_entities or fact.obj in anchor_entities
        ]
        neighbor_indices.sort(key=lambda idx: float(scores[idx]), reverse=True)

        # Estrategia B: Expansión a 1 salto ordenada globalmente por similitud.
        if self.config.selection_strategy == "expand_1hop":
            return neighbor_indices[:limit]

        # Estrategia C: Expansión a 1 salto balanceada (round-robin por entidad ancla).
        # Evita que una entidad con muchos hechos (p. ej. un Pokémon con 40 movimientos)
        # consuma toda la cuota de max_triples.
        buckets: dict[URIRef, list[int]] = defaultdict(list)
        for idx in neighbor_indices:
            fact = self.facts[idx]
            owner = fact.subject if fact.subject in anchor_entities else fact.obj
            if isinstance(owner, URIRef):
                buckets[owner].append(idx)

        ordered_anchors = sorted(
            buckets.keys(),
            key=lambda entity: float(scores[buckets[entity][0]]),
            reverse=True,
        )

        selected: list[int] = []
        seen: set[int] = set()
        pointer = 0
        while len(selected) < limit:
            added_in_round = False
            for entity in ordered_anchors:
                entity_facts = buckets[entity]
                if pointer < len(entity_facts):
                    candidate = entity_facts[pointer]
                    if candidate not in seen:
                        seen.add(candidate)
                        selected.append(candidate)
                        added_in_round = True
                        if len(selected) >= limit:
                            break
            if not added_in_round:
                break
            pointer += 1

        return selected

    def _collect_provenance(self, anchor_entities: set[URIRef]) -> list[str]:
        """Recupera descripciones y localizaciones de las entidades ancla."""
        desc_uri = self.schema.expand_prefixed_name("local:descripcion")
        loc_uri = self.schema.expand_prefixed_name("local:location")

        fragments: list[str] = []
        seen: set[str] = set()
        for entity in sorted(anchor_entities, key=str):
            label = self.schema.get_label(entity)
            if desc_uri is not None:
                for desc in self.graph.objects(entity, desc_uri):
                    entry = f"{label} (descripción): {desc}"
                    if entry not in seen:
                        seen.add(entry)
                        fragments.append(entry)
            if loc_uri is not None:
                for loc in self.graph.objects(entity, loc_uri):
                    entry = f"{label} (localización): {loc}"
                    if entry not in seen:
                        seen.add(entry)
                        fragments.append(entry)
        return fragments
