"""Interfaz de chat sencillo con trazabilidad y procedencia (Apartado F)."""

from __future__ import annotations

from graphrag.config.chat_config import ChatConfig
from graphrag.domain.chat_response import ChatResponse
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.llm.llm_client import LLMClient
from graphrag.orchestration.graphrag_manager import GraphRAGManager


class GraphRAGChat:
    """Capa de presentación y generación de respuestas sobre ``GraphRAGManager``.

    Soporta dos modos configurables:
      - ``template``: genera respuestas limpias y deterministas sin LLM a partir
        de las filas SPARQL o los hechos vectoriales recuperados.
      - ``llm``: redacta la respuesta con el ``LLMClient`` usando exclusivamente
        el contexto recuperado (contrato preparado, pendiente de activar Gemini).

    Attributes:
        manager: Orquestador híbrido que realiza la recuperación sobre el grafo.
        config: Parámetros de formato y visualización del chat.
        llm_client: Cliente LLM compartido con el manager.
    """

    manager: GraphRAGManager
    config: ChatConfig
    llm_client: LLMClient

    def __init__(
        self,
        manager: GraphRAGManager,
        config: ChatConfig | None = None,
    ) -> None:
        """Inicializa el chat conectándolo al ``GraphRAGManager``.

        Args:
            manager: Instancia configurada de ``GraphRAGManager``.
            config: Configuración del chat. Si se omite, toma ``manager.config.chat``.
        """
        self.manager = manager
        self.config = config if config is not None else manager.config.chat
        self.llm_client = manager.llm_client

    def ask(self, question: str) -> ChatResponse:
        """Procesa una pregunta del usuario y devuelve una ``ChatResponse`` estructurada.

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            ``ChatResponse`` con respuesta legible, procedencia y trazabilidad.
        """
        retrieval = self.manager.retrieve(question)

        if self.config.response_mode == "llm" and self.llm_client.is_available():
            answer = self._format_with_llm(question, retrieval)
        else:
            answer = self._format_with_template(retrieval)

        provenance = (
            retrieval.provenance[: self.config.max_provenance_display]
            if self.config.show_provenance
            else []
        )
        sparql_to_show = retrieval.sparql_query if self.config.show_sparql else None

        return ChatResponse(
            question=question,
            answer=answer,
            retrieval=retrieval,
            provenance=provenance,
            sparql_query=sparql_to_show,
        )

    def display(self, question: str) -> ChatResponse:
        """Ejecuta ``ask`` e imprime la conversación formateada en consola/notebook.

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            El mismo objeto ``ChatResponse`` devuelto por ``ask``.
        """
        response = self.ask(question)
        meta = response.retrieval.metadata
        timing_parts = [f"rec: {response.retrieval.elapsed_ms:.1f} ms"]
        if meta.get("llm_sparql_ms", 0.0) > 0:
            timing_parts.append(f"LLM-SPARQL: {meta['llm_sparql_ms']:.1f} ms")
        if meta.get("llm_response_ms", 0.0) > 0:
            timing_parts.append(f"LLM-Resp: {meta['llm_response_ms']:.1f} ms")

        print(f"Usuario: {response.question}")
        print(
            f"Asistente [{response.retrieval.strategy_used} · "
            f"{' | '.join(timing_parts)}]:"
        )
        print(response.answer)

        if response.sparql_query:
            compact_sparql = " ".join(response.sparql_query.split())
            print(f"  [SPARQL] {compact_sparql}")

        for fragment in response.provenance:
            preview = fragment if len(fragment) <= 180 else fragment[:177] + "..."
            print(f"  [Fuente] {preview}")
        print()
        return response

    def _format_with_template(self, retrieval: RetrievalResult) -> str:
        """Formatea deterministamente el ``RetrievalResult`` sin usar un LLM."""
        lines: list[str] = []

        if retrieval.rows and retrieval.rows != {("",)}:
            formatted_rows = sorted(
                " · ".join(cell for cell in row if cell) for row in retrieval.rows
            )
            lines.append("Resultados exactos del grafo (SPARQL):")
            for row_text in formatted_rows[: self.config.max_facts_display]:
                lines.append(f"  - {row_text}")
            if len(formatted_rows) > self.config.max_facts_display:
                remaining = len(formatted_rows) - self.config.max_facts_display
                lines.append(f"  ... ({remaining} resultados adicionales)")

        if retrieval.facts:
            lines.append("Hechos más relevantes del grafo (Vectorial):")
            for fact in retrieval.facts[: self.config.max_facts_display]:
                lines.append(f"  · {fact.text}")

        if not lines:
            return "  No se encontró información relevante en el grafo para esa pregunta."

        return "\n".join(lines)

    def _format_with_llm(
        self,
        question: str,
        retrieval: RetrievalResult,
    ) -> str:
        """Redacta una respuesta en lenguaje natural usando ``LLMClient``.

        Registra la latencia de redacción en ``retrieval.metadata["llm_response_ms"]``
        bajo la categoría ``call_type="response_generation"``.

        Args:
            question: Pregunta original.
            retrieval: Contexto recuperado del grafo.

        Returns:
            Respuesta redactada por el LLM o fallback al formato de plantilla.
        """
        context_lines: list[str] = []
        if retrieval.rows and retrieval.rows != {("",)}:
            context_lines.append("Resultados exactos SPARQL:")
            context_lines.extend(
                " - " + " | ".join(cell for cell in row if cell)
                for row in sorted(retrieval.rows)[: self.config.max_facts_display]
            )
        if retrieval.facts:
            context_lines.append("Hechos relevantes del grafo:")
            context_lines.extend(
                f" - {fact.text}"
                for fact in retrieval.facts[: self.config.max_facts_display]
            )
        if retrieval.provenance:
            context_lines.append("Fuentes / Descripciones:")
            context_lines.extend(
                f" - {frag}"
                for frag in retrieval.provenance[: self.config.max_provenance_display]
            )

        if not context_lines:
            return self._format_with_template(retrieval)

        system_prompt = (
            "Eres un asistente conciso sobre Pokémon. Responde en español usando "
            "EXCLUSIVAMENTE el contexto proporcionado. No inventes datos."
        )
        prompt = (
            f"CONTEXTO:\n{chr(10).join(context_lines)}\n\n"
            f"PREGUNTA: {question}\n"
            "RESPUESTA:"
        )
        generated = self.llm_client.generate(
            prompt,
            system_prompt=system_prompt,
            call_type="response_generation",
        )
        retrieval.metadata["llm_response_ms"] = round(self.llm_client.last_call_ms, 2)
        if generated:
            return generated.strip()
        return self._format_with_template(retrieval)
