"""Configuración del recuperador SPARQL (Apartado C)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from graphrag.config.sparql_prompt_config import SPARQLPromptConfig
from graphrag.config.sparql_validator_config import SPARQLValidatorConfig

SPARQLMode = Literal["rules_only", "llm_only", "rules_then_llm", "llm_then_rules"]

VALID_SPARQL_MODES: tuple[str, ...] = (
    "rules_only",
    "llm_only",
    "rules_then_llm",
    "llm_then_rules",
)


@dataclass
class SPARQLConfig:
    """Agrupa la política de generación, validación y prompts de ``SPARQLRetriever``.

    Attributes:
        mode: Estrategia de generación de consultas SPARQL.
        max_retries: Número máximo de reintentos del generador LLM cuando
            ``SPARQLValidator`` detecta errores.
        include_provenance: Si es ``True``, extrae descripciones/localizaciones
            asociadas a las entidades presentes en el resultado SPARQL.
        validator: Configuración detallada de ``SPARQLValidator``.
        prompt: Configuración de construcción de prompts para el LLM.
    """

    mode: SPARQLMode = "rules_only"
    max_retries: int = 2
    include_provenance: bool = True
    validator: SPARQLValidatorConfig = field(default_factory=SPARQLValidatorConfig)
    prompt: SPARQLPromptConfig = field(default_factory=SPARQLPromptConfig)

    def __post_init__(self) -> None:
        if self.mode not in VALID_SPARQL_MODES:
            raise ValueError(
                f"Modo SPARQL no válido: {self.mode!r}. "
                f"Opciones permitidas: {VALID_SPARQL_MODES}"
            )
        if self.max_retries < 0:
            raise ValueError("max_retries debe ser >= 0")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SPARQLConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            mode=data.get("mode", "rules_only"),
            max_retries=int(data.get("max_retries", 2)),
            include_provenance=bool(data.get("include_provenance", True)),
            validator=SPARQLValidatorConfig.from_dict(data.get("validator", {})),
            prompt=SPARQLPromptConfig.from_dict(data.get("prompt", {})),
        )
