"""Configuración de la capa de presentación del chat (Apartado F)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ChatResponseMode = Literal["template", "llm"]


@dataclass
class ChatConfig:
    """Define cómo ``GraphRAGChat`` presenta las respuestas al usuario.

    Attributes:
        response_mode: ``template`` formatea las respuestas de forma determinista
            sin LLM; ``llm`` delega la redacción al cliente LLM (pendiente de
            activar con la API de Gemini).
        show_sparql: Si es ``True``, incluye la consulta SPARQL generada en la salida.
        show_provenance: Si es ``True``, muestra fragmentos de procedencia.
        max_facts_display: Máximo de hechos vectoriales impresos en modo ``template``.
        max_provenance_display: Máximo de fragmentos de procedencia mostrados.
    """

    response_mode: ChatResponseMode = "template"
    show_sparql: bool = False
    show_provenance: bool = True
    max_facts_display: int = 8
    max_provenance_display: int = 2

    def __post_init__(self) -> None:
        if self.response_mode not in ("template", "llm"):
            raise ValueError(
                f"response_mode no válido: {self.response_mode!r}. "
                "Opciones permitidas: ('template', 'llm')"
            )
        if self.max_facts_display < 1 or self.max_provenance_display < 0:
            raise ValueError(
                "max_facts_display debe ser >= 1 y max_provenance_display >= 0"
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChatConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            response_mode=data.get("response_mode", "template"),
            show_sparql=bool(data.get("show_sparql", False)),
            show_provenance=bool(data.get("show_provenance", True)),
            max_facts_display=int(data.get("max_facts_display", 8)),
            max_provenance_display=int(data.get("max_provenance_display", 2)),
        )
