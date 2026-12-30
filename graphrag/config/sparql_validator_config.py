"""Configuración de seguridad e integridad para ``SPARQLValidator``."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SPARQLValidatorConfig:
    """Controla qué comprobaciones aplica ``SPARQLValidator`` a cada consulta.

    Attributes:
        check_read_only: Bloquea cualquier operación de escritura/actualización
            (``INSERT``, ``DELETE``, ``DROP``, ``CLEAR``, ``LOAD``, etc.).
        block_federated_service: Bloquea la cláusula ``SERVICE`` para impedir
            peticiones federadas a endpoints externos.
        allowed_query_types: Tipos de consulta permitidos (por defecto solo
            ``SELECT`` y ``ASK``).
        check_syntax: Valida la sintaxis real con el parser de ``rdflib``.
        check_prefixes: Verifica que todo prefijo usado en el cuerpo esté declarado.
        auto_inject_prefixes: Añade automáticamente las declaraciones ``PREFIX``
            del ``GraphSchema`` cuando faltan en la consulta.
        check_schema: Comprueba que clases y propiedades pertenezcan al esquema
            del grafo.
        check_domain_compatibility: Emite avisos si una variable tipada usa una
            propiedad cuyo ``rdfs:domain`` no coincide con su jerarquía de clases.
        check_known_instances: Emite avisos cuando una instancia nombrada no
            aparece en ``GraphSchema.instance_uris``.
        check_projected_variables: Verifica que todas las variables de ``SELECT``
            estén ligadas en el bloque ``WHERE``.
        strict_warnings: Si es ``True``, los avisos se promueven a errores.
        max_query_length: Longitud máxima permitida en caracteres.
        max_limit: Límite máximo de filas; si es ``> 0`` y una consulta ``SELECT``
            no tiene ``LIMIT`` (o lo supera), se normaliza a este tope.
    """

    check_read_only: bool = True
    block_federated_service: bool = True
    allowed_query_types: list[str] = field(default_factory=lambda: ["SELECT", "ASK"])
    check_syntax: bool = True
    check_prefixes: bool = True
    auto_inject_prefixes: bool = True
    check_schema: bool = True
    check_domain_compatibility: bool = True
    check_known_instances: bool = True
    check_projected_variables: bool = True
    strict_warnings: bool = False
    max_query_length: int = 4000
    max_limit: int = 100

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SPARQLValidatorConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        return cls(
            check_read_only=bool(data.get("check_read_only", True)),
            block_federated_service=bool(data.get("block_federated_service", True)),
            allowed_query_types=[
                str(q).upper() for q in data.get("allowed_query_types", ["SELECT", "ASK"])
            ],
            check_syntax=bool(data.get("check_syntax", True)),
            check_prefixes=bool(data.get("check_prefixes", True)),
            auto_inject_prefixes=bool(data.get("auto_inject_prefixes", True)),
            check_schema=bool(data.get("check_schema", True)),
            check_domain_compatibility=bool(data.get("check_domain_compatibility", True)),
            check_known_instances=bool(data.get("check_known_instances", True)),
            check_projected_variables=bool(data.get("check_projected_variables", True)),
            strict_warnings=bool(data.get("strict_warnings", False)),
            max_query_length=int(data.get("max_query_length", 4000)),
            max_limit=int(data.get("max_limit", 100)),
        )
