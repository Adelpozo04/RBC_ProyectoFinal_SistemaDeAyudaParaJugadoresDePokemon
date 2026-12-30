"""Recuperador simbólico Text2SPARQL sobre el grafo RDF (Apartado C)."""

from __future__ import annotations

import time

from rdflib import Graph

from graphrag.config.sparql_config import SPARQLConfig
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.domain.validation_result import ValidationResult
from graphrag.llm.llm_client import LLMClient
from graphrag.sparql.sparql_llm_generator import SPARQLLLMGenerator
from graphrag.sparql.sparql_prompt_builder import SPARQLPromptBuilder
from graphrag.sparql.sparql_rules_generator import SPARQLRulesGenerator
from graphrag.sparql.sparql_validator import SPARQLValidator


class SPARQLRetriever:
    """Coordina la generación, validación y ejecución de consultas SPARQL.

    Soporta cuatro modos configurables desde JSON:
      - ``rules_only``: usa solo ``SPARQLRulesGenerator``.
      - ``llm_only``: usa solo ``SPARQLLLMGenerator``.
      - ``rules_then_llm``: intenta reglas y, si no aplica, delega en el LLM.
      - ``llm_then_rules``: intenta LLM y, si falla o no está activo, cae a reglas.

    Toda consulta generada pasa obligatoriamente por ``SPARQLValidator`` antes
    de ejecutarse sobre el grafo.

    Attributes:
        graph: Grafo RDF consultado.
        schema: Esquema extraído del grafo.
        config: Configuración del recuperador SPARQL.
        validator: Validador de seguridad, sintaxis y esquema.
        rules_generator: Generador determinista por plantillas.
        llm_generator: Generador basado en LLM (stub integrado).
    """

    graph: Graph
    schema: GraphSchema
    config: SPARQLConfig
    validator: SPARQLValidator
    rules_generator: SPARQLRulesGenerator
    llm_generator: SPARQLLLMGenerator

    def __init__(
        self,
        graph: Graph,
        schema: GraphSchema,
        config: SPARQLConfig | None = None,
        llm_client: LLMClient | None = None,
    ) -> None:
        """Inicializa el recuperador SPARQL y sus subcomponentes.

        Args:
            graph: Grafo RDF poblado.
            schema: Instancia de ``GraphSchema`` correspondiente al grafo.
            config: Configuración del recuperador SPARQL.
            llm_client: Cliente LLM compartido (opcional).
        """
        self.graph = graph
        self.schema = schema
        self.config = config if config is not None else SPARQLConfig()
        self.validator = SPARQLValidator(schema=schema, config=self.config.validator)
        self.rules_generator = SPARQLRulesGenerator(graph=graph, schema=schema)
        prompt_builder = SPARQLPromptBuilder(schema=schema, config=self.config.prompt)
        client = llm_client if llm_client is not None else LLMClient()
        self.llm_generator = SPARQLLLMGenerator(
            prompt_builder=prompt_builder,
            validator=self.validator,
            llm_client=client,
            max_retries=self.config.max_retries,
        )

    def retrieve(self, question: str) -> RetrievalResult:
        """Traduce la pregunta a SPARQL, la valida, la ejecuta y devuelve resultados.

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            ``RetrievalResult`` con las filas obtenidas, validación y métricas.
        """
        t0 = time.perf_counter()

        # Determinamos la secuencia de motores según la política configurada.
        engines = self._resolve_engine_order()
        last_query: str | None = None
        last_validation: ValidationResult | None = None
        used_engine = self.config.mode
        llm_sparql_ms = 0.0
        llm_attempts = 0

        for engine in engines:
            query, validation = self._generate_and_validate(question, engine)
            if engine == "llm":
                llm_sparql_ms += self.llm_generator.last_llm_ms
                llm_attempts += self.llm_generator.last_attempts

            if query is not None:
                last_query = query
            if validation is not None:
                last_validation = validation

            if query is None or validation is None or not validation.is_valid:
                continue

            rows = self._execute_query(query)
            if rows and rows != {("",)}:
                provenance = (
                    self._collect_provenance(rows)
                    if self.config.include_provenance
                    else []
                )
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return RetrievalResult(
                    question=question,
                    strategy_used=f"sparql:{engine}",
                    rows=rows,
                    provenance=provenance,
                    sparql_query=query,
                    validation=validation,
                    elapsed_ms=elapsed_ms,
                    metadata={
                        "engine": engine,
                        "row_count": len(rows),
                        "llm_sparql_ms": round(llm_sparql_ms, 2),
                        "llm_attempts": llm_attempts,
                    },
                )
            used_engine = engine

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return RetrievalResult(
            question=question,
            strategy_used=f"sparql:{used_engine}:empty",
            rows=None,
            sparql_query=last_query,
            validation=last_validation,
            elapsed_ms=elapsed_ms,
            metadata={
                "engine": used_engine,
                "row_count": 0,
                "llm_sparql_ms": round(llm_sparql_ms, 2),
                "llm_attempts": llm_attempts,
            },
        )

    def _resolve_engine_order(self) -> list[str]:
        """Devuelve la lista ordenada de generadores a probar según ``config.mode``."""
        mapping: dict[str, list[str]] = {
            "rules_only": ["rules"],
            "llm_only": ["llm"],
            "rules_then_llm": ["rules", "llm"],
            "llm_then_rules": ["llm", "rules"],
        }
        return mapping[self.config.mode]

    def _generate_and_validate(
        self,
        question: str,
        engine: str,
    ) -> tuple[str | None, ValidationResult | None]:
        """Invoca el generador indicado y valida su consulta con ``SPARQLValidator``."""
        if engine == "rules":
            raw_query = self.rules_generator.generate(question)
            if raw_query is None:
                return None, None
            validation = self.validator.validate(raw_query)
            return validation.normalized_query or raw_query, validation

        if engine == "llm":
            return self.llm_generator.generate(question)

        return None, None

    def _execute_query(self, validated_query: str) -> set[tuple[str, ...]] | None:
        """Ejecuta una consulta SPARQL ya validada sobre el grafo RDF local."""
        try:
            result = self.graph.query(validated_query)
        except Exception:
            return None

        if result.type == "ASK":
            return {("sí",)} if bool(result.askAnswer) else {("no",)}

        rows: set[tuple[str, ...]] = set()
        for row in result:
            formatted_row = tuple(
                self.schema.get_label(val) if val is not None else ""
                for val in row
            )
            rows.add(formatted_row)
        return rows

    def _collect_provenance(self, rows: set[tuple[str, ...]]) -> list[str]:
        """Recupera descripciones asociadas a las etiquetas presentes en el resultado."""
        desc_uri = self.schema.expand_prefixed_name("local:descripcion")
        if desc_uri is None:
            return []

        result_labels = {value for row in rows for value in row if value}
        fragments: list[str] = []
        seen: set[str] = set()

        for uri, label in self.schema.labels.items():
            if label not in result_labels:
                continue
            for desc_node in self.graph.objects(uri, desc_uri):
                text = f"{label}: {desc_node}"
                if text not in seen:
                    seen.add(text)
                    fragments.append(text)
        return fragments
