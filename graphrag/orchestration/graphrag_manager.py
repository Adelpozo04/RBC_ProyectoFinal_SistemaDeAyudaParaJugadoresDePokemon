"""Gestor/orquestador híbrido global para recuperación GraphRAG."""

from __future__ import annotations

import time
from pathlib import Path

from rdflib import Graph

from graphrag.config.graphrag_config import GraphRAGConfig
from graphrag.domain.fact import Fact
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.llm.llm_client import LLMClient
from graphrag.sparql.sparql_retriever import SPARQLRetriever
from graphrag.vector.vectorial_retriever import VectorialRetriever
from graphrag.verbalization.triple_verbalizer import TripleVerbalizer


class GraphRAGManager:
    """Orquesta la recuperación simbólica (SPARQL), vectorial o híbrida según política JSON.

    Centraliza la construcción del ``GraphSchema``, la verbalización del grafo
    y la instanciación de ``SPARQLRetriever`` y ``VectorialRetriever`` para que
    cambiar de política experimental sea tan sencillo como cargar otro JSON.

    Políticas soportadas en ``config.manager.policy``:
      - ``sparql_only``: ejecuta únicamente ``SPARQLRetriever``.
      - ``vector_only``: ejecuta únicamente ``VectorialRetriever``.
      - ``sparql_then_vector``: intenta SPARQL y, si no produce resultados válidos,
        recurre a recuperación vectorial.
      - ``vector_then_sparql``: prioriza vectorial y recurre a SPARQL si no halla nada.
      - ``parallel_merge``: ejecuta ambos recuperadores y fusiona filas + hechos +
        procedencia en un único ``RetrievalResult``.

    Attributes:
        graph: Grafo RDF activo.
        config: Configuración raíz ``GraphRAGConfig``.
        schema: Esquema ontológico extraído del grafo.
        llm_client: Cliente LLM compartido.
        verbalizer: Instancia de ``TripleVerbalizer``.
        facts: Lista de hechos verbalizados del grafo.
        sparql_retriever: Recuperador simbólico Text2SPARQL.
        vectorial_retriever: Recuperador semántico vectorial.
    """

    graph: Graph
    config: GraphRAGConfig
    schema: GraphSchema
    llm_client: LLMClient
    verbalizer: TripleVerbalizer
    facts: list[Fact]
    sparql_retriever: SPARQLRetriever
    vectorial_retriever: VectorialRetriever

    def __init__(
        self,
        graph: Graph,
        config: GraphRAGConfig | None = None,
        schema: GraphSchema | None = None,
        facts: list[Fact] | None = None,
    ) -> None:
        """Inicializa el manager y todos los recuperadores según ``config``.

        Args:
            graph: Grafo RDF poblado con entidades Pokémon.
            config: Configuración raíz. Si se omite, usa ``GraphRAGConfig()``.
            schema: ``GraphSchema`` precalculado opcional (útil al comparar
                varias configuraciones sobre el mismo grafo sin re-inspeccionarlo).
            facts: Lista de ``Fact`` precalculada opcional.
        """
        self.graph = graph
        self.config = config if config is not None else GraphRAGConfig()
        self.schema = schema if schema is not None else GraphSchema.from_graph(graph)
        self.llm_client = LLMClient(config=self.config.llm)
        self.verbalizer = TripleVerbalizer(
            schema=self.schema,
            config=self.config.verbalizer,
        )
        self.facts = (
            facts if facts is not None else self.verbalizer.verbalize_graph(graph)
        )
        self.sparql_retriever = SPARQLRetriever(
            graph=graph,
            schema=self.schema,
            config=self.config.sparql,
            llm_client=self.llm_client,
        )
        self.vectorial_retriever = VectorialRetriever(
            graph=graph,
            schema=self.schema,
            facts=self.facts,
            config=self.config.vector,
        )

    @classmethod
    def from_json(
        cls,
        graph: Graph,
        config_path: str | Path,
        schema: GraphSchema | None = None,
        facts: list[Fact] | None = None,
    ) -> GraphRAGManager:
        """Factory que instancia ``GraphRAGManager`` directamente desde un JSON.

        Args:
            graph: Grafo RDF poblado.
            config_path: Ruta al fichero JSON de configuración.
            schema: ``GraphSchema`` precalculado opcional.
            facts: Lista de ``Fact`` precalculada opcional.

        Returns:
            Instancia configurada de ``GraphRAGManager``.
        """
        config = GraphRAGConfig.from_json(config_path)
        return cls(graph=graph, config=config, schema=schema, facts=facts)

    def retrieve(self, question: str) -> RetrievalResult:
        """Ejecuta la política de recuperación configurada para una pregunta.

        Args:
            question: Pregunta en lenguaje natural formulada por el usuario.

        Returns:
            ``RetrievalResult`` unificado con trazabilidad y tiempos de ejecución.
        """
        policy = self.config.manager.policy

        if policy == "sparql_only":
            return self.sparql_retriever.retrieve(question)

        if policy == "vector_only":
            return self.vectorial_retriever.retrieve(question)

        if policy == "sparql_then_vector":
            return self._retrieve_with_fallback(
                question=question,
                primary="sparql",
                secondary="vector",
            )

        if policy == "vector_then_sparql":
            return self._retrieve_with_fallback(
                question=question,
                primary="vector",
                secondary="sparql",
            )

        if policy == "parallel_merge":
            return self._retrieve_parallel_merge(question)

        raise ValueError(f"Política de manager no soportada: {policy!r}")

    def _run_single(self, question: str, engine: str) -> RetrievalResult:
        """Despacha la pregunta al recuperador ``sparql`` o ``vector``."""
        if engine == "sparql":
            return self.sparql_retriever.retrieve(question)
        return self.vectorial_retriever.retrieve(question)

    def _retrieve_with_fallback(
        self,
        question: str,
        primary: str,
        secondary: str,
    ) -> RetrievalResult:
        """Ejecuta el recuperador principal y cae al secundario si no hay resultados."""
        t0 = time.perf_counter()
        primary_result = self._run_single(question, primary)

        if primary_result.has_results() or not self.config.manager.fallback_on_empty:
            primary_result.metadata["policy"] = self.config.manager.policy
            primary_result.metadata["fallback_triggered"] = False
            return primary_result

        secondary_result = self._run_single(question, secondary)
        secondary_result.elapsed_ms = (time.perf_counter() - t0) * 1000.0
        # Conservamos la consulta/validación SPARQL fallida y su tiempo LLM para trazabilidad.
        if primary == "sparql":
            secondary_result.sparql_query = primary_result.sparql_query
            secondary_result.validation = primary_result.validation
            secondary_result.metadata["llm_sparql_ms"] = primary_result.metadata.get(
                "llm_sparql_ms", 0.0
            )
            secondary_result.metadata["llm_attempts"] = primary_result.metadata.get(
                "llm_attempts", 0
            )
        secondary_result.strategy_used = (
            f"hybrid:fallback({primary}->{secondary_result.strategy_used})"
        )
        secondary_result.metadata["policy"] = self.config.manager.policy
        secondary_result.metadata["fallback_triggered"] = True
        return secondary_result

    def _retrieve_parallel_merge(self, question: str) -> RetrievalResult:
        """Ejecuta SPARQL y recuperación vectorial y fusiona ambos contextos."""
        t0 = time.perf_counter()
        sparql_res = self.sparql_retriever.retrieve(question)
        vector_res = self.vectorial_retriever.retrieve(question)

        # Fusionamos procedencia preservando el orden y evitando duplicados.
        merged_provenance: list[str] = []
        seen: set[str] = set()
        for fragment in sparql_res.provenance + vector_res.provenance:
            if fragment not in seen:
                seen.add(fragment)
                merged_provenance.append(fragment)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return RetrievalResult(
            question=question,
            strategy_used=f"hybrid:merge({sparql_res.strategy_used}+{vector_res.strategy_used})",
            rows=sparql_res.rows,
            facts=vector_res.facts,
            provenance=merged_provenance,
            sparql_query=sparql_res.sparql_query,
            validation=sparql_res.validation,
            elapsed_ms=elapsed_ms,
            metadata={
                "policy": "parallel_merge",
                "llm_sparql_ms": sparql_res.metadata.get("llm_sparql_ms", 0.0),
                "llm_attempts": sparql_res.metadata.get("llm_attempts", 0),
                "sparql_metadata": sparql_res.metadata,
                "vector_metadata": vector_res.metadata,
            },
        )
