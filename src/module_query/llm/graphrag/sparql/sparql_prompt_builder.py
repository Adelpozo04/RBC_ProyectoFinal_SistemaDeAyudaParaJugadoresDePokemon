"""Constructor configurable de prompts Text2SPARQL para el generador LLM."""

from __future__ import annotations

import difflib
import json
from pathlib import Path
from typing import Any

from graphrag.config.sparql_prompt_config import SPARQLPromptConfig
from graphrag.domain.graph_schema import GraphSchema


class SPARQLPromptBuilder:
    """Construye prompts Text2SPARQL combinando esquema, ejemplos few-shot e instrucciones.

    Permite experimentar con diferentes estrategias de prompting desde JSON
    (``schema_mode``, ``few_shot_k``, ``few_shot_selection``, ``style``) y
    generar prompts de corrección cuando ``SPARQLValidator`` detecta errores.

    Attributes:
        schema: Esquema extraído del grafo RDF.
        config: Configuración de generación de prompts.
        examples: Lista de pares ``{"pregunta": ..., "sparql": ...}`` cargados.
    """

    schema: GraphSchema
    config: SPARQLPromptConfig
    examples: list[dict[str, str]]

    def __init__(
        self,
        schema: GraphSchema,
        config: SPARQLPromptConfig | None = None,
    ) -> None:
        """Inicializa el constructor de prompts y carga ejemplos si existen.

        Args:
            schema: Instancia de ``GraphSchema`` del grafo Pokémon.
            config: Configuración de prompt. Si se omite, usa valores por defecto.
        """
        self.schema = schema
        self.config = config if config is not None else SPARQLPromptConfig()
        self.examples = self._load_examples(self.config.examples_path)

    @staticmethod
    def _load_examples(examples_path: str | None) -> list[dict[str, str]]:
        """Carga ejemplos pregunta-SPARQL desde un fichero JSON si se especifica."""
        if not examples_path:
            return []
        path = Path(examples_path)
        if not path.exists():
            # Fallback relativo a la raíz del proyecto P7/ si el CWD es distinto.
            fallback_path = Path(__file__).resolve().parents[2] / examples_path
            if fallback_path.exists():
                path = fallback_path
            else:
                return []
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            return []
        return [
            {"pregunta": str(item["pregunta"]), "sparql": str(item["sparql"])}
            for item in raw
            if isinstance(item, dict) and "pregunta" in item and "sparql" in item
        ]

    def _format_schema_section(self) -> str:
        """Genera la sección de esquema del grafo según ``config.schema_mode``."""
        if self.config.schema_mode == "minimal":
            classes = ", ".join(
                sorted(str(c).rsplit("/", 1)[-1] for c in self.schema.classes)
            )
            props = ", ".join(
                sorted(str(p).rsplit("/", 1)[-1] for p in self.schema.all_properties)
            )
            return f"Clases (prefijo local:): {classes}\nPropiedades (prefijo local:): {props}"

        summary = self.schema.to_compact_summary()
        if self.config.schema_mode == "full" and self.config.include_sample_instances:
            sample_uris = sorted(str(u).rsplit("/", 1)[-1] for u in self.schema.instance_uris)[:15]
            summary += "\nEjemplos de instancias: " + ", ".join(sample_uris)
        return summary

    def _select_examples(self, question: str) -> list[dict[str, str]]:
        """Selecciona hasta ``few_shot_k`` ejemplos según la política configurada."""
        if self.config.few_shot_k <= 0 or not self.examples:
            return []

        if self.config.few_shot_selection == "static":
            return self.examples[: self.config.few_shot_k]

        # Selección por similitud léxica básica respecto a la pregunta actual.
        q_lower = question.lower()
        scored = sorted(
            self.examples,
            key=lambda ex: difflib.SequenceMatcher(
                None, q_lower, ex["pregunta"].lower()
            ).ratio(),
            reverse=True,
        )
        return scored[: self.config.few_shot_k]

    def build_prompt(self, question: str) -> str:
        """Construye el prompt completo para traducir una pregunta a SPARQL.

        Args:
            question: Pregunta en lenguaje natural formulada por el usuario.

        Returns:
            Prompt formateado listo para enviar al ``LLMClient``.
        """
        parts: list[str] = [
            "Eres un experto en grafos de conocimiento RDF y SPARQL sobre el dominio Pokémon.",
            "Traduce la pregunta del usuario a una consulta SPARQL de SOLO LECTURA (SELECT o ASK).",
            f"\nPREFIJOS DISPONIBLES:\n{self.schema.build_prefix_header()}",
            f"\nESQUEMA DEL GRAFO:\n{self._format_schema_section()}",
        ]

        selected_examples = self._select_examples(question)
        if selected_examples:
            formatted = "\n\n".join(
                f"Pregunta: {ex['pregunta']}\nSPARQL:\n```sparql\n{ex['sparql']}\n```"
                for ex in selected_examples
            )
            parts.append(f"\nEJEMPLOS:\n{formatted}")

        if self.config.style == "cot":
            instruction = (
                "Razona brevemente en 2 líneas qué clases y propiedades necesitas y "
                "luego devuelve la consulta dentro de un bloque ```sparql ... ```."
            )
        else:
            instruction = (
                "Devuelve únicamente la consulta SPARQL dentro de un bloque ```sparql ... ```."
            )

        parts.append(f"\nPREGUNTA: {question}\n{instruction}")
        return "\n".join(parts)

    def build_retry_prompt(
        self,
        question: str,
        previous_query: str,
        validation_errors: list[str],
    ) -> str:
        """Construye un prompt de autocorrección con los errores de ``SPARQLValidator``.

        Args:
            question: Pregunta original del usuario.
            previous_query: Consulta rechazada por el validador.
            validation_errors: Lista de errores detectados por ``SPARQLValidator``.

        Returns:
            Prompt corregido para solicitar una nueva consulta válida al LLM.
        """
        error_lines = "\n".join(f"- {err}" for err in validation_errors)
        return (
            f"{self.build_prompt(question)}\n\n"
            f"La consulta anterior falló la validación:\n```sparql\n{previous_query}\n```\n"
            f"Errores detectados:\n{error_lines}\n"
            "Corrige todos los errores y devuelve una nueva consulta SPARQL válida."
        )
