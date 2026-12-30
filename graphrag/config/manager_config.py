"""Configuración de la política de orquestación híbrida de ``GraphRAGManager``."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

ManagerPolicy = Literal[
    "sparql_only",
    "vector_only",
    "sparql_then_vector",
    "vector_then_sparql",
    "parallel_merge",
]

VALID_MANAGER_POLICIES: tuple[str, ...] = (
    "sparql_only",
    "vector_only",
    "sparql_then_vector",
    "vector_then_sparql",
    "parallel_merge",
)


@dataclass
class ManagerConfig:
    """Define qué recuperadores invoca el manager global y en qué orden.

    Attributes:
        policy: Política de selección entre recuperación simbólica (SPARQL),
            semántica (vectorial) o híbrida.
        fallback_on_empty: Si es ``True``, en políticas con respaldo (p. ej.
            ``sparql_then_vector``) se invoca el recuperador secundario cuando
            el primero devuelve un resultado vacío o inválido.
    """

    policy: ManagerPolicy = "sparql_then_vector"
    fallback_on_empty: bool = True

    def __post_init__(self) -> None:
        if self.policy not in VALID_MANAGER_POLICIES:
            raise ValueError(
                f"Política de manager no válida: {self.policy!r}. "
                f"Opciones permitidas: {VALID_MANAGER_POLICIES}"
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ManagerConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            policy=data.get("policy", "sparql_then_vector"),
            fallback_on_empty=bool(data.get("fallback_on_empty", True)),
        )
