"""Configuración del cliente LLM (HuggingFace local y futura integración con Gemini)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

LLMProvider = Literal["disabled", "huggingface", "gemini"]
VALID_LLM_PROVIDERS: tuple[str, ...] = ("disabled", "huggingface", "gemini")


@dataclass
class LLMConfig:
    """Parámetros de conexión y generación para ``LLMClient``.

    Attributes:
        provider: Proveedor del modelo (``disabled``, ``huggingface`` o ``gemini``).
        model: Identificador del modelo objetivo (p. ej.
            ``Qwen/Qwen2.5-0.5B-Instruct`` para HuggingFace local o
            ``gemini-2.5-flash`` para API).
        api_key_env: Variable de entorno de la clave API (solo para proveedores
            en la nube como ``gemini``).
        device: Dispositivo para ejecución local en HuggingFace (``"auto"``,
            ``"cpu"`` o ``"cuda"``). Con ``"auto"`` usa CUDA si está disponible.
        temperature: Temperatura de muestreo (``0.0`` para decodificación
            determinista *greedy*).
        max_output_tokens: Límite máximo de tokens nuevos generados por petición.
    """

    provider: LLMProvider = "disabled"
    model: str = "Qwen/Qwen2.5-0.5B-Instruct"
    api_key_env: str = "GEMINI_API_KEY"
    device: str = "auto"
    temperature: float = 0.0
    max_output_tokens: int = 512

    def __post_init__(self) -> None:
        if self.provider not in VALID_LLM_PROVIDERS:
            raise ValueError(
                f"Proveedor LLM no válido: {self.provider!r}. "
                f"Opciones permitidas: {VALID_LLM_PROVIDERS}"
            )
        if self.max_output_tokens < 1:
            raise ValueError("max_output_tokens debe ser >= 1")
        if self.temperature < 0.0:
            raise ValueError("temperature debe ser >= 0.0")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> LLMConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            provider=data.get("provider", "disabled"),
            model=str(data.get("model", "Qwen/Qwen2.5-0.5B-Instruct")),
            api_key_env=str(data.get("api_key_env", "GEMINI_API_KEY")),
            device=str(data.get("device", "auto")),
            temperature=float(data.get("temperature", 0.0)),
            max_output_tokens=int(data.get("max_output_tokens", 512)),
        )
