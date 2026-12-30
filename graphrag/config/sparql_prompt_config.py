"""Configuración de generación de prompts Text2SPARQL para el LLM."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

SchemaMode = Literal["full", "compact", "minimal"]
PromptStyle = Literal["direct", "cot"]
FewShotSelection = Literal["static", "similar"]


@dataclass
class SPARQLPromptConfig:
    """Define cómo ``SPARQLPromptBuilder`` construye el prompt para el LLM.

    Attributes:
        schema_mode: Nivel de detalle del esquema incluido en el prompt
            (``full``, ``compact`` o ``minimal``).
        few_shot_k: Número de ejemplos pregunta-SPARQL a inyectar (``0`` = zero-shot).
        few_shot_selection: Criterio de selección de ejemplos (``static`` toma los
            primeros ``k``; ``similar`` elige los más parecidos léxicamente).
        style: Estilo de instrucción (``direct`` pide solo el bloque SPARQL;
            ``cot`` solicita razonamiento breve previo a la consulta).
        examples_path: Ruta al fichero JSON de ejemplos few-shot (opcional).
        include_sample_instances: Si es ``True``, incluye ejemplos reales de URIs
            de instancias de cada clase principal para orientar al LLM.
    """

    schema_mode: SchemaMode = "compact"
    few_shot_k: int = 3
    few_shot_selection: FewShotSelection = "similar"
    style: PromptStyle = "direct"
    examples_path: str | None = None
    include_sample_instances: bool = True

    def __post_init__(self) -> None:
        if self.schema_mode not in ("full", "compact", "minimal"):
            raise ValueError(f"schema_mode no válido: {self.schema_mode!r}")
        if self.few_shot_selection not in ("static", "similar"):
            raise ValueError(
                f"few_shot_selection no válido: {self.few_shot_selection!r}"
            )
        if self.style not in ("direct", "cot"):
            raise ValueError(f"style no válido: {self.style!r}")
        if self.few_shot_k < 0:
            raise ValueError("few_shot_k debe ser >= 0")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SPARQLPromptConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            schema_mode=data.get("schema_mode", "compact"),
            few_shot_k=int(data.get("few_shot_k", 3)),
            few_shot_selection=data.get("few_shot_selection", "similar"),
            style=data.get("style", "direct"),
            examples_path=data.get("examples_path"),
            include_sample_instances=bool(data.get("include_sample_instances", True)),
        )
