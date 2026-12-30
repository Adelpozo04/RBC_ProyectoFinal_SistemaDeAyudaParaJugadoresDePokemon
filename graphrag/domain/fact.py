"""Estructura de datos que representa una tripleta RDF verbalizada."""

from __future__ import annotations

from dataclasses import dataclass

from rdflib.term import Node, URIRef


@dataclass(frozen=True)
class Fact:
    """Representa un hecho verbalizado a partir de una tripleta RDF ``(s, p, o)``.

    Attributes:
        text: Frase en lenguaje natural generada para la tripleta.
        subject: URI del recurso sujeto de la tripleta.
        predicate: URI del predicado (propiedad) de la tripleta.
        obj: Nodo objeto de la tripleta (puede ser una ``URIRef`` o un ``Literal``).
    """

    text: str
    subject: URIRef
    predicate: URIRef
    obj: Node
