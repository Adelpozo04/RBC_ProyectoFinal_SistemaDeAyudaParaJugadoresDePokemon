"""Introspección y representación estructurada del esquema OWL/RDFS de un grafo RDF."""

from __future__ import annotations

from dataclasses import dataclass, field

from rdflib import Graph, Literal, Namespace, OWL, RDF, RDFS, URIRef
from rdflib.term import Node


@dataclass
class GraphSchema:
    """Captura la ontología viva de un ``rdflib.Graph`` como fuente única de verdad.

    Esta clase observa el grafo RDF ya construido (o cargado desde disco) y
    extrae prefijos, clases, jerarquía ``rdfs:subClassOf``, propiedades,
    dominios, rangos, etiquetas e instancias. Así, ``SPARQLValidator``,
    ``SPARQLPromptBuilder`` y ``TripleVerbalizer`` comparten exactamente el
    mismo conocimiento del esquema sin acoplarse a ``PokemonKGBuilder``.

    Política de grafo estático y riesgo de desactualización (*stale snapshot*):
        Esta implementación **asume explícitamente que el grafo RDF es estático
        (solo lectura) una vez construido o cargado**. ``GraphSchema.from_graph``
        toma una fotografía en memoria en el instante de inicialización para
        evitar recorrer el grafo en cada consulta o validación. Si el grafo
        subyacente se muta posteriormente (añadiendo o eliminando clases,
        propiedades, etiquetas o instancias en tiempo de ejecución), esta
        instancia quedará desactualizada y podría producir falsos positivos o
        negativos en ``SPARQLValidator`` y ``TripleVerbalizer``.

        Si en el futuro la política del proyecto cambia y se requiere un grafo
        dinámico/mutable en vivo, se deberá ajustar esta clase (por ejemplo,
        reconstruyendo el esquema tras cada mutación, añadiendo un método
        ``refresh(graph)`` o conectando un observador sobre ``RDFGraphHandler``).

    Attributes:
        prefixes: Mapa ``prefijo -> Namespace`` con los espacios de nombres del grafo.
        classes: Conjunto de URIs declaradas como ``owl:Class``.
        subclass_of: Mapa ``subclase -> conjunto de superclases directas``.
        object_properties: Conjunto de URIs declaradas como ``owl:ObjectProperty``.
        datatype_properties: Conjunto de URIs declaradas como ``owl:DatatypeProperty``.
        domains: Mapa ``propiedad -> conjunto de clases dominio``.
        ranges: Mapa ``propiedad -> conjunto de URIs rango``.
        labels: Mapa ``URI -> etiqueta legible (rdfs:label)``.
        ontologies: Conjunto de URIs declaradas como ``owl:Ontology``.
        instance_uris: Conjunto de URIs de instancias (sujetos no ontológicos).
    """

    prefixes: dict[str, Namespace] = field(default_factory=dict)
    classes: set[URIRef] = field(default_factory=set)
    subclass_of: dict[URIRef, set[URIRef]] = field(default_factory=dict)
    object_properties: set[URIRef] = field(default_factory=set)
    datatype_properties: set[URIRef] = field(default_factory=set)
    domains: dict[URIRef, set[URIRef]] = field(default_factory=dict)
    ranges: dict[URIRef, set[URIRef]] = field(default_factory=dict)
    labels: dict[URIRef, str] = field(default_factory=dict)
    ontologies: set[URIRef] = field(default_factory=set)
    instance_uris: set[URIRef] = field(default_factory=set)

    @property
    def all_properties(self) -> set[URIRef]:
        """Devuelve la unión de propiedades de objeto y propiedades de datos."""
        return self.object_properties | self.datatype_properties

    @property
    def ontology_terms(self) -> set[URIRef]:
        """Devuelve todas las URIs que pertenecen al esquema (clases, propiedades y ontologías)."""
        return self.classes | self.all_properties | self.ontologies

    @classmethod
    def from_graph(cls, graph: Graph) -> GraphSchema:
        """Construye un ``GraphSchema`` inspeccionando un ``rdflib.Graph``.

        Args:
            graph: Grafo RDF que contiene la ontología y, opcionalmente, instancias.

        Returns:
            Instancia de ``GraphSchema`` poblada con toda la metadata ontológica.
        """
        # 1. Recogemos solo los prefijos realmente utilizados en el grafo (más el núcleo
        # RDF/RDFS/OWL/XSD), evitando arrastrar los ~30 vocabularios internos de rdflib
        # (brick, csvw, sosa, etc.) que ensucian prompts y salidas SPARQL.
        core_prefixes = {"rdf", "rdfs", "owl", "xsd"}
        used_uri_strings = {
            str(node)
            for triple in graph
            for node in triple
            if isinstance(node, URIRef)
        }
        prefixes: dict[str, Namespace] = {}
        for prefix, namespace in graph.namespaces():
            if not prefix:
                continue
            ns_str = str(namespace)
            if prefix in core_prefixes or any(
                uri_str.startswith(ns_str) for uri_str in used_uri_strings
            ):
                prefixes[prefix] = Namespace(ns_str)

        # 2. Extraemos clases y propiedades declaradas mediante OWL.
        classes: set[URIRef] = {
            subject
            for subject in graph.subjects(RDF.type, OWL.Class)
            if isinstance(subject, URIRef)
        }
        object_properties: set[URIRef] = {
            subject
            for subject in graph.subjects(RDF.type, OWL.ObjectProperty)
            if isinstance(subject, URIRef)
        }
        datatype_properties: set[URIRef] = {
            subject
            for subject in graph.subjects(RDF.type, OWL.DatatypeProperty)
            if isinstance(subject, URIRef)
        }
        ontologies: set[URIRef] = {
            subject
            for subject in graph.subjects(RDF.type, OWL.Ontology)
            if isinstance(subject, URIRef)
        }

        # 3. Extraemos la jerarquía de subclases (rdfs:subClassOf).
        subclass_of: dict[URIRef, set[URIRef]] = {}
        for sub, _, parent in graph.triples((None, RDFS.subClassOf, None)):
            if isinstance(sub, URIRef) and isinstance(parent, URIRef):
                subclass_of.setdefault(sub, set()).add(parent)

        # 4. Extraemos dominios y rangos para cada propiedad declarada.
        domains: dict[URIRef, set[URIRef]] = {}
        ranges: dict[URIRef, set[URIRef]] = {}
        all_props = object_properties | datatype_properties
        for prop in all_props:
            prop_domains = {
                obj for obj in graph.objects(prop, RDFS.domain) if isinstance(obj, URIRef)
            }
            if prop_domains:
                domains[prop] = prop_domains

            prop_ranges = {
                obj for obj in graph.objects(prop, RDFS.range) if isinstance(obj, URIRef)
            }
            if prop_ranges:
                ranges[prop] = prop_ranges

        # 5. Cacheamos las etiquetas rdfs:label priorizando español si hay varias.
        labels: dict[URIRef, str] = {}
        for subject, _, label_node in graph.triples((None, RDFS.label, None)):
            if not isinstance(subject, URIRef) or not isinstance(label_node, Literal):
                continue
            if subject not in labels or label_node.language == "es":
                labels[subject] = str(label_node)

        # 6. Identificamos las URIs de instancias (sujetos no ontológicos).
        schema_nodes = classes | all_props | ontologies
        instance_uris: set[URIRef] = {
            subject
            for subject in graph.subjects()
            if isinstance(subject, URIRef) and subject not in schema_nodes
        }

        return cls(
            prefixes=prefixes,
            classes=classes,
            subclass_of=subclass_of,
            object_properties=object_properties,
            datatype_properties=datatype_properties,
            domains=domains,
            ranges=ranges,
            labels=labels,
            ontologies=ontologies,
            instance_uris=instance_uris,
        )

    def get_label(self, node: Node) -> str:
        """Devuelve una etiqueta legible para un nodo RDF (URI o Literal).

        Args:
            node: Nodo RDF a formatear.

        Returns:
            Texto del literal, ``rdfs:label`` cacheado o nombre local de la URI.
        """
        if isinstance(node, Literal):
            return str(node)
        if isinstance(node, URIRef):
            if node in self.labels:
                return self.labels[node]
            uri_str = str(node)
            return uri_str.rsplit("#", maxsplit=1)[-1].rsplit("/", maxsplit=1)[-1]
        return str(node)

    def expand_prefixed_name(self, prefixed_name: str) -> URIRef | None:
        """Expande un nombre con prefijo (p. ej. ``local:peso``) a su ``URIRef``.

        Args:
            prefixed_name: Cadena con formato ``prefijo:nombreLocal``.

        Returns:
            ``URIRef`` expandida o ``None`` si el prefijo no está registrado.
        """
        if ":" not in prefixed_name:
            return None
        prefix, local_name = prefixed_name.split(":", maxsplit=1)
        namespace = self.prefixes.get(prefix)
        if namespace is None:
            return None
        return URIRef(str(namespace) + local_name)

    def get_ancestors(self, class_uri: URIRef) -> set[URIRef]:
        """Calcula todos los ancestros ``rdfs:subClassOf`` de una clase dada.

        Args:
            class_uri: URI de la clase de partida.

        Returns:
            Conjunto de clases ancestro (incluyendo la propia ``class_uri``).
        """
        visited: set[URIRef] = {class_uri}
        stack: list[URIRef] = [class_uri]
        while stack:
            current = stack.pop()
            for parent in self.subclass_of.get(current, set()):
                if parent not in visited:
                    visited.add(parent)
                    stack.append(parent)
        return visited

    def build_prefix_header(self) -> str:
        """Genera el bloque estándar de declaraciones ``PREFIX`` para SPARQL."""
        lines = [
            f"PREFIX {prefix}: <{namespace}>"
            for prefix, namespace in sorted(self.prefixes.items())
        ]
        return "\n".join(lines)

    def to_compact_summary(self) -> str:
        """Produce un resumen textual compacto del esquema (útil para prompts LLM)."""
        class_names = sorted(self.get_label(c) + f" ({str(c).rsplit('/', 1)[-1]})" for c in self.classes)
        lines: list[str] = ["Clases: " + ", ".join(class_names)]
        lines.append("Propiedades:")
        for prop in sorted(self.all_properties, key=str):
            short_name = str(prop).rsplit("#", 1)[-1].rsplit("/", 1)[-1]
            dom = ", ".join(str(d).rsplit("/", 1)[-1] for d in self.domains.get(prop, set()))
            rng = ", ".join(str(r).rsplit("#", 1)[-1].rsplit("/", 1)[-1] for r in self.ranges.get(prop, set()))
            signature = f" ({dom} -> {rng})" if dom or rng else ""
            lines.append(f"  - local:{short_name}{signature}: {self.get_label(prop)}")
        return "\n".join(lines)
