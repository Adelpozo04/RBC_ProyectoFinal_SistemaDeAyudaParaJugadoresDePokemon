"""Verbalizador de tripletas RDF a lenguaje natural (Apartado B)."""

from __future__ import annotations

import re

from rdflib import Graph, OWL, RDF, URIRef
from rdflib.term import Node

from graphrag.config.verbalizer_config import VerbalizerConfig
from graphrag.domain.fact import Fact
from graphrag.domain.graph_schema import GraphSchema


class TripleVerbalizer:
    """Convierte tripletas RDF ``(s, p, o)`` en frases legibles en español.

    Su única responsabilidad es verbalizar tripletas y filtrar el ruido
    ontológico, apoyándose en ``GraphSchema`` para conocer clases, etiquetas
    y prefijos sin acoplarse directamente a ``PokemonKGBuilder``.

    Attributes:
        schema: Esquema extraído del grafo RDF.
        config: Reglas de filtrado y plantillas por predicado.
        excluded_predicates: Conjunto de URIs de predicados a omitir.
        templates_by_uri: Mapa ``URIRef de predicado -> plantilla textual``.
        class_names_by_uri: Mapa ``URIRef de clase -> nombre legible breve``.
    """

    schema: GraphSchema
    config: VerbalizerConfig
    excluded_predicates: set[URIRef]
    templates_by_uri: dict[URIRef, str]
    class_names_by_uri: dict[URIRef, str]

    def __init__(
        self,
        schema: GraphSchema,
        config: VerbalizerConfig | None = None,
    ) -> None:
        """Inicializa el verbalizador compilando exclusiones y plantillas a URIs.

        Args:
            schema: Instancia de ``GraphSchema`` construida a partir del grafo.
            config: Configuración opcional de filtrado y plantillas.
        """
        self.schema = schema
        self.config = config if config is not None else VerbalizerConfig()
        self.excluded_predicates = self._compile_excluded_predicates()
        self.templates_by_uri = self._compile_templates()
        self.class_names_by_uri = self._compile_class_names()

    def _compile_excluded_predicates(self) -> set[URIRef]:
        """Expande los predicados excluidos configurados a sus ``URIRef`` reales."""
        excluded: set[URIRef] = set()
        for prefixed in self.config.exclude_predicates:
            uri = self.schema.expand_prefixed_name(prefixed)
            if uri is not None:
                excluded.add(uri)

        # Si las descripciones largas se reservan para procedencia, se excluyen
        # de los hechos cortos indexables.
        if not self.config.include_descriptions_as_facts:
            desc_uri = self.schema.expand_prefixed_name("local:descripcion")
            if desc_uri is not None:
                excluded.add(desc_uri)

        return excluded

    def _compile_templates(self) -> dict[URIRef, str]:
        """Expande el diccionario de plantillas ``prefijo:propiedad`` a ``URIRef``."""
        compiled: dict[URIRef, str] = {}
        for prefixed, template in self.config.predicate_templates.items():
            uri = self.schema.expand_prefixed_name(prefixed)
            if uri is not None:
                compiled[uri] = template
        return compiled

    def _compile_class_names(self) -> dict[URIRef, str]:
        """Expande el mapa ``prefijo:Clase -> nombre breve`` a ``URIRef``."""
        compiled: dict[URIRef, str] = {}
        for prefixed, display_name in self.config.class_display_names.items():
            uri = self.schema.expand_prefixed_name(prefixed)
            if uri is not None:
                compiled[uri] = display_name
        return compiled

    def _format_node(self, node: Node) -> str:
        """Devuelve un nombre legible y limpio para un nodo RDF.

        Si una ``URIRef`` carece de ``rdfs:label`` (como los movimientos y tipos
        extraídos de Wikidex: ``ADefender``, ``AcuaAro``, ``TipoPsíquico``),
        separa el CamelCase en palabras legibles y limpia puntos finales.
        """
        raw = self.schema.get_label(node).strip()
        if isinstance(node, URIRef) and node not in self.schema.labels:
            # Separar CamelCase Unicode: "ADefender" -> "A Defender", "AcuaAro" -> "Acua Aro".
            raw = raw.replace("_", " ")
            raw = re.sub(r"(?<=[a-zñáéíóúü])(?=[A-ZÑÁÉÍÓÚÜ])", " ", raw)
            raw = re.sub(r"(?<=[A-ZÑÁÉÍÓÚÜ])(?=[A-ZÑÁÉÍÓÚÜ][a-zñáéíóúü])", " ", raw)
        # Limpiar espacios dobles y puntos finales sueltos (p. ej. "Kadabra." -> "Kadabra").
        raw = re.sub(r"\s+", " ", raw).strip()
        return raw.rstrip(".")

    def should_include(self, subject: Node, predicate: Node, obj: Node) -> bool:
        """Determina si una tripleta debe incluirse en el conjunto de hechos.

        Args:
            subject: Sujeto de la tripleta.
            predicate: Predicado de la tripleta.
            obj: Objeto de la tripleta.

        Returns:
            ``True`` si la tripleta aporta conocimiento factual indexable.
        """
        if not isinstance(subject, URIRef) or not isinstance(predicate, URIRef):
            return False

        # 1. Filtrar declaraciones de esquema/ontología salvo que se pidan explícitamente.
        if not self.config.include_ontology_triples:
            if subject in self.schema.ontology_terms:
                return False
            if predicate == RDF.type and obj in (
                OWL.Class,
                OWL.ObjectProperty,
                OWL.DatatypeProperty,
                OWL.Ontology,
            ):
                return False

        # 2. Filtrar predicados excluidos (p. ej. rdfs:label, owl:sameAs).
        if predicate in self.excluded_predicates:
            return False

        # 3. En tripletas rdf:type, solo conservar pertenencia a clases de la ontología.
        if predicate == RDF.type and obj not in self.schema.classes:
            return False

        return True

    def verbalize_triple(self, subject: URIRef, predicate: URIRef, obj: Node) -> str:
        """Convierte una única tripleta RDF en una frase legible en español.

        Args:
            subject: URI del sujeto.
            predicate: URI del predicado.
            obj: Objeto de la tripleta (``URIRef`` o ``Literal``).

        Returns:
            Oración en lenguaje natural que describe la tripleta.
        """
        subject_label = self._format_node(subject)
        object_label = self._format_node(obj)

        # Caso especial: pertenencia a clase (rdf:type), usando nombres breves.
        if predicate == RDF.type:
            if isinstance(obj, URIRef) and obj in self.class_names_by_uri:
                class_label = self.class_names_by_uri[obj]
            else:
                class_label = object_label.lower()
            return f"{subject_label} es un/a {class_label}."

        # Limpieza específica para valores con prefijo redundante o sentinela de Wikidex.
        tiene_tipo_uri = self.schema.expand_prefixed_name("local:tieneTipo")
        clase_mov_uri = self.schema.expand_prefixed_name("local:claseMovimiento")
        potencia_uri = self.schema.expand_prefixed_name("local:potencia")
        coste_uri = self.schema.expand_prefixed_name("local:coste")
        venta_uri = self.schema.expand_prefixed_name("local:precioVenta")

        if predicate == tiene_tipo_uri:
            object_label = re.sub(r"^tipo\s+", "", object_label, flags=re.IGNORECASE)
        elif predicate == clase_mov_uri:
            object_label = re.sub(r"^clase\s+", "", object_label, flags=re.IGNORECASE)
        elif predicate == potencia_uri and object_label == "-1":
            return f"El movimiento {subject_label} tiene una potencia variable."
        elif predicate == coste_uri and object_label == "-1":
            return f"{subject_label} no se puede comprar."
        elif predicate == venta_uri and object_label == "-1":
            return f"{subject_label} no se puede vender."

        # Si existe una plantilla específica para este predicado, la aplicamos.
        template = self.templates_by_uri.get(predicate)
        if template is not None:
            sentence = template.format(s=subject_label, o=object_label)
            return re.sub(r"\.{2,}$", ".", sentence)

        # Fallback genérico usando rdfs:label del predicado en el esquema.
        predicate_label = self._format_node(predicate)
        return f"{subject_label} {predicate_label} {object_label}."

    def verbalize_graph(self, graph: Graph) -> list[Fact]:
        """Verbaliza todas las tripletas factuales de un grafo RDF.

        Args:
            graph: Grafo RDF del que extraer y verbalizar las tripletas.

        Returns:
            Lista determinista (ordenada) de objetos ``Fact``.
        """
        facts: list[Fact] = []
        for subject, predicate, obj in graph:
            if not self.should_include(subject, predicate, obj):
                continue
            assert isinstance(subject, URIRef)
            assert isinstance(predicate, URIRef)
            sentence = self.verbalize_triple(subject, predicate, obj)
            facts.append(
                Fact(
                    text=sentence,
                    subject=subject,
                    predicate=predicate,
                    obj=obj,
                )
            )

        # Ordenamos por texto para garantizar reproducibilidad entre ejecuciones.
        facts.sort(key=lambda fact: (fact.text, str(fact.subject), str(fact.predicate)))
        return facts
