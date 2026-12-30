"""Generador Text2SPARQL mediante LLM con validación y bucle de autocorrección."""

from __future__ import annotations

from graphrag.domain.validation_result import ValidationResult
from graphrag.llm.llm_client import LLMClient
from graphrag.sparql.sparql_prompt_builder import SPARQLPromptBuilder
from graphrag.sparql.sparql_validator import SPARQLValidator


class SPARQLLLMGenerator:
    """Genera consultas SPARQL usando un LLM, validándolas y corrigiéndolas si fallan.

    Integra ``SPARQLPromptBuilder``, ``LLMClient`` y ``SPARQLValidator`` con un
    bucle de reintentos que reenvía los errores de validación al modelo. Mide el
    tiempo acumulado de las llamadas LLM de la última generación (``last_llm_ms``).

    Attributes:
        prompt_builder: Constructor de prompts configurable.
        validator: Validador de seguridad, sintaxis y esquema.
        llm_client: Cliente LLM desacoplado (HuggingFace local o API).
        max_retries: Número máximo de reintentos ante errores de validación.
        last_llm_ms: Tiempo acumulado en ms invertido por el LLM en la última llamada.
        last_attempts: Número de intentos realizados en la última llamada.
    """

    prompt_builder: SPARQLPromptBuilder
    validator: SPARQLValidator
    llm_client: LLMClient
    max_retries: int
    last_llm_ms: float
    last_attempts: int

    def __init__(
        self,
        prompt_builder: SPARQLPromptBuilder,
        validator: SPARQLValidator,
        llm_client: LLMClient,
        max_retries: int = 2,
    ) -> None:
        """Inicializa el generador LLM con sus dependencias.

        Args:
            prompt_builder: Constructor de prompts Text2SPARQL.
            validator: Validador SPARQL obligatorio.
            llm_client: Cliente LLM.
            max_retries: Intentos extra de corrección si la validación falla.
        """
        self.prompt_builder = prompt_builder
        self.validator = validator
        self.llm_client = llm_client
        self.max_retries = max_retries
        self.last_llm_ms = 0.0
        self.last_attempts = 0

    def generate(self, question: str) -> tuple[str | None, ValidationResult | None]:
        """Solicita una consulta SPARQL al LLM y la valida (con reintentos).

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            Tupla ``(consulta_normalizada_o_None, ultimo_ValidationResult_o_None)``.
            Si ``llm_client`` está deshabilitado devuelve ``(None, None)``.
        """
        self.last_llm_ms = 0.0
        self.last_attempts = 0

        if not self.llm_client.is_available():
            return None, None

        prompt = self.prompt_builder.build_prompt(question)
        last_validation: ValidationResult | None = None

        for attempt in range(1, self.max_retries + 2):
            self.last_attempts = attempt
            raw_response = self.llm_client.generate(
                prompt,
                call_type="sparql_generation",
            )
            self.last_llm_ms += self.llm_client.last_call_ms

            if not raw_response:
                return None, last_validation

            validation = self.validator.validate(raw_response)
            last_validation = validation
            if validation.is_valid and validation.normalized_query is not None:
                return validation.normalized_query, validation

            # Si falló y quedan reintentos, pedimos autocorrección con los errores exactos.
            if attempt <= self.max_retries:
                prompt = self.prompt_builder.build_retry_prompt(
                    question=question,
                    previous_query=raw_response,
                    validation_errors=validation.errors,
                )

        return None, last_validation
