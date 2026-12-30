"""Configuración del verbalizador de tripletas RDF (Apartado B)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def _default_pokemon_templates() -> dict[str, str]:
    """Plantillas por defecto adaptadas a las propiedades de la ontología Pokémon."""
    return {
        "local:peso": "{s} pesa {o} kg.",
        "local:altura": "{s} mide {o} m.",
        "local:color": "{s} es de color {o}.",
        "local:pokedexNumber": "{s} tiene el número de Pokédex nacional {o}.",
        "local:generacion": "{s} fue introducido en la generación {o}.",
        "local:tieneTipo": "{s} es de tipo {o}.",
        "local:preevolucion": "{s} evoluciona de {o}.",
        "local:evolucion": "{s} evoluciona a {o}.",
        "local:puedeAprenderMovimiento": "{s} puede aprender el movimiento {o}.",
        "local:claseMovimiento": "El movimiento {s} es de clase {o}.",
        "local:potencia": "El movimiento {s} tiene una potencia de {o}.",
        "local:precision": "El movimiento {s} tiene una precisión de {o}%.",
        "local:pp": "El movimiento {s} tiene {o} puntos de poder (PP).",
        "local:coste": "{s} tiene un coste de compra de {o} Pokécuartos.",
        "local:precioVenta": "{s} tiene un precio de venta de {o} Pokécuartos.",
        "local:location": "{s} se puede encontrar en: {o}.",
        "local:descripcion": "Descripción de {s}: {o}.",
    }


def _default_class_display_names() -> dict[str, str]:
    """Nombres breves y naturales para las clases OWL al verbalizar ``rdf:type``."""
    return {
        "local:PocketMonster": "Pokémon",
        "local:PokemonLegendario": "Pokémon legendario",
        "local:MovimientoPokemon": "movimiento Pokémon",
        "local:TipoElemental": "tipo elemental",
        "local:Objeto": "objeto",
        "local:Consumible": "objeto consumible",
        "local:NoConsumible": "objeto no consumible",
        "local:Pokeball": "Poké Ball",
        "local:PokeballBasicas": "Poké Ball básica",
        "local:PokeballEspeciales": "Poké Ball especial",
        "local:PokeballUnicas": "Poké Ball única",
        "local:Bonguris": "Poké Ball de Bonguri",
        "local:Medicina": "medicina",
        "local:PS": "objeto de recuperación de PS",
        "local:PP_Recuperacion": "objeto de recuperación de PP",
        "local:Estados": "objeto curativo de estado",
        "local:Revivir": "objeto para revivir Pokémon",
        "local:Aumentos": "objeto de aumento en combate",
    }


@dataclass
class VerbalizerConfig:
    """Controla el filtrado y las plantillas de verbalización de tripletas.

    Attributes:
        exclude_predicates: Lista de predicados (en formato ``prefijo:nombre``)
            que se omiten al generar hechos (p. ej. ``rdfs:label``, ``owl:sameAs``).
        include_descriptions_as_facts: Si es ``False``, ``local:descripcion`` se
            reserva como fragmento de procedencia y no se indexa como hecho corto.
        include_ontology_triples: Si es ``False``, se omiten las tripletas cuyos
            sujetos son clases, propiedades o la propia declaración ``owl:Ontology``.
        predicate_templates: Mapa ``prefijo:propiedad -> plantilla`` con
            marcadores ``{s}`` y ``{o}`` para redactar frases naturales.
        class_display_names: Mapa ``prefijo:Clase -> nombre legible`` usado al
            verbalizar tripletas ``rdf:type`` (evita usar descripciones largas
            como ``rdfs:label`` de una clase).
    """

    exclude_predicates: list[str] = field(
        default_factory=lambda: [
            "rdfs:label",
            "owl:sameAs",
            "rdfs:comment",
            "owl:imports",
        ]
    )
    include_descriptions_as_facts: bool = False
    include_ontology_triples: bool = False
    predicate_templates: dict[str, str] = field(
        default_factory=_default_pokemon_templates
    )
    class_display_names: dict[str, str] = field(
        default_factory=_default_class_display_names
    )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VerbalizerConfig:
        """Crea una instancia a partir de un diccionario deserializado desde JSON."""
        templates = _default_pokemon_templates()
        custom_templates = data.get("predicate_templates", {})
        if isinstance(custom_templates, dict):
            templates.update(custom_templates)

        class_names = _default_class_display_names()
        custom_class_names = data.get("class_display_names", {})
        if isinstance(custom_class_names, dict):
            class_names.update(custom_class_names)

        return cls(
            exclude_predicates=list(
                data.get(
                    "exclude_predicates",
                    ["rdfs:label", "owl:sameAs", "rdfs:comment", "owl:imports"],
                )
            ),
            include_descriptions_as_facts=bool(
                data.get("include_descriptions_as_facts", False)
            ),
            include_ontology_triples=bool(
                data.get("include_ontology_triples", False)
            ),
            predicate_templates=templates,
            class_display_names=class_names,
        )
