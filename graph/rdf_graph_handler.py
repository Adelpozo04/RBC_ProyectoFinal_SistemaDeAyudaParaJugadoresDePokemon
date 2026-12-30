import base64
from collections.abc import Sequence
from pathlib import Path

from rdflib import Dataset, Graph, Literal, OWL, RDF, RDFS, URIRef


class RDFGraphHandler:
    """
    Gestiona un grafo RDF y capturas independientes de su estado.
    Para el guardado de datos utilizamos el formato TriG 
    ya que permite guardar un conjunto de grafos (grafo + snapshots),
    en un único fichero, cada uno con su propio contexto
    """

# region Atributos de clase y constructor


    # Prefijo reservado para identificar snapshots como grafos nombrados en TriG.
    _SNAPSHOT_GRAPH_PREFIX: str = "urn:rdf-graph-handler:snapshot:"

    graph: Graph  # Grafo RDF activo que se modifica durante el trabajo.
    snapshots: dict[str, Graph]  # Capturas guardadas, indexadas por su nombre.
    ontology_uri: URIRef | None  # Ontología activa usada por ImportOntologies.


    def __init__(self) -> None:
        """Crea un grafo vacío y un mapa de capturas inicialmente vacío."""
        self.graph = Graph()
        self.snapshots = {}
        self.ontology_uri = None

# endregion

# region Helpers para agregar tripletas


    def BindPrefixs(self, prefixes: Sequence[tuple[str, URIRef]]) -> None:
        """Vincula al grafo todos los prefijos y namespaces recibidos.

        Cada elemento debe ser una pareja `(prefijo, namespace)`. Si un
        prefijo ya estaba vinculado, la nueva asociación reemplaza la anterior.
        """
        for prefix, namespace in prefixes:
            self.graph.bind(prefix, namespace, replace=True)

    def DeclareOntology(
        self, ontology_uri: URIRef, label: str, comment: str | None = None
    ) -> None:
        """Declara la URI como ontología activa y añade etiqueta/comentario opcional."""
        self.graph.add((ontology_uri, RDF.type, OWL.Ontology))
        self.graph.add((ontology_uri, RDFS.label, Literal(label)))
        if comment is not None:
            self.graph.add((ontology_uri, RDFS.comment, Literal(comment)))
        self.ontology_uri = ontology_uri

    def ImportOntologies(
        self,
        ontologies: Sequence[URIRef],
        ontology_uri: URIRef | None = None,
    ) -> None:
        """Declara que la ontología indicada importa cada URI recibida.

        Si `ontology_uri` no se proporciona, requiere que se haya llamado antes
        a `DeclareOntology`; de lo contrario lanza `ValueError`.
        Política: añade una tripleta `owl:imports` por URI; RDFLib evita
        duplicados idénticos en el grafo.
        """
        target_ontology = (
            ontology_uri if ontology_uri is not None else self.ontology_uri
        )
        if target_ontology is None:
            raise ValueError("Declara primero la ontología con DeclareOntology")
        self.ontology_uri = target_ontology
        for ontology_uri in ontologies:
            self.graph.add((target_ontology, OWL.imports, ontology_uri))

    def EquivalentClass(self, local_uri: URIRef, external_uri: URIRef) -> None:
        """Declara que la clase local es equivalente a la clase externa."""
        self.graph.add((local_uri, OWL.equivalentClass, external_uri))

    def EquivalentProperty(
        self, local_uri: URIRef, external_uri: URIRef
    ) -> None:
        """Declara que la propiedad local es equivalente a la propiedad externa."""
        self.graph.add((local_uri, OWL.equivalentProperty, external_uri))

    def AddClass(self, class_uri: URIRef, label: str) -> None:
        """Declara una clase OWL y añade su etiqueta legible."""
        self.graph.add((class_uri, RDF.type, OWL.Class))
        self.graph.add((class_uri, RDFS.label, Literal(label)))

    def AddSubClass(
        self, subclass_uri: URIRef, parent_uri: URIRef, label: str
    ) -> None:
        """Declara una clase, la relaciona con su clase padre y la etiqueta."""
        self.graph.add((subclass_uri, RDF.type, OWL.Class))
        self.graph.add((subclass_uri, RDFS.subClassOf, parent_uri))
        self.graph.add((subclass_uri, RDFS.label, Literal(label)))

    def AddProperty(
        self,
        property_uri: URIRef,
        label: str,
        property_type: URIRef,
        domain: URIRef | Sequence[URIRef] | None = None,
        range: URIRef | Sequence[URIRef] | None = None,
    ) -> None:
        """Declara una propiedad OWL y, cuando se proporcionan, su dominio y rango.

        `property_type` debe ser `owl:ObjectProperty` o
        `owl:DatatypeProperty`. Dominio y rango aceptan una URI o una secuencia
        de URIs; si se omiten, no se añaden restricciones por defecto porque
        no pueden deducirse de forma segura solo a partir de la propiedad.
        """
        if property_type not in (OWL.ObjectProperty, OWL.DatatypeProperty):
            raise ValueError(
                "property_type debe ser OWL.ObjectProperty o OWL.DatatypeProperty"
            )

        self.graph.add((property_uri, RDF.type, property_type))
        self.graph.add((property_uri, RDFS.label, Literal(label)))

        domains = (domain,) if isinstance(domain, URIRef) else (domain or ())
        ranges = (range,) if isinstance(range, URIRef) else (range or ())
        for domain_uri in domains:
            self.graph.add((property_uri, RDFS.domain, domain_uri))
        for range_uri in ranges:
            self.graph.add((property_uri, RDFS.range, range_uri))

# endregion

# region Snapshots

    def makeSnapshot(self, name: str) -> None:
        """Guarda una copia profunda del grafo activo bajo `name`.

        Política: si el nombre ya existe, reemplaza la captura anterior.
        Los triples y los espacios de nombres se copian al nuevo grafo, por lo
        que los cambios posteriores en el grafo activo no alteran la captura.
        """
        snapshot = Graph()
        for triple in self.graph:
            snapshot.add(triple)
        for prefix, namespace in self.graph.namespaces():
            snapshot.bind(prefix, namespace, replace=True)
        self.snapshots[name] = snapshot

    def getSnapshot(self, name: str) -> Graph:
        """Devuelve la captura asociada a `name`.

        Política: si el nombre no existe, propaga `KeyError`.
        """
        return self.snapshots[name]

# endregion  

# region Guardado y cargado en fichero

    def saveGraph(
        self, file_path: str | Path, include_snapshots: bool = False
    ) -> None:
        """Guarda el grafo activo y, opcionalmente, sus snapshots en un archivo.

        Política: el archivo siempre se escribe en formato TriG. Cuando
        `include_snapshots` es verdadero, cada snapshot se guarda como un grafo
        nombrado junto al grafo activo, manteniendo su nombre original.
        """

        # dataset es un conjunto de grafos
        dataset = Dataset()

        # agregar al daraset la informacion del grafo principal
        for triple in self.graph:
            dataset.default_graph.add(triple)
        for prefix, namespace in self.graph.namespaces():
            dataset.bind(prefix, namespace, replace=True)

        if include_snapshots:
            
            for name, snapshot in self.snapshots.items():

                # creamos un nombre codificado a partir del nombre del grafo
                # necesario para poder reconstruir correctamente
                encoded_name = base64.urlsafe_b64encode(
                    name.encode("utf-8")
                ).decode("ascii")

                # creamos el grafo con un indentificador,
                # para distinguirlo del grafo principal y de otros snapshots
                snapshot_graph = dataset.graph(
                    URIRef(self._SNAPSHOT_GRAPH_PREFIX + encoded_name)
                )
                for triple in snapshot:
                    snapshot_graph.add(triple)
                for prefix, namespace in snapshot.namespaces():
                    dataset.bind(prefix, namespace, replace=True)

        # serializamos el dataset
        dataset.serialize(destination=str(file_path), format="trig")

    def loadGraph(
        self, file_path: str | Path, load_snapshots: bool = True
    ) -> None:
        """Carga el grafo activo y, opcionalmente, snapshots desde un archivo TriG.

        Política: reemplaza el grafo y el mapa de snapshots actuales una vez
        que el archivo se haya leído correctamente. Si `load_snapshots` es
        falso, carga solo el grafo activo y deja el mapa de snapshots vacío.
        Los errores de lectura o de formato se propagan al llamador.
        """
        # dataset es un conjunto de grafos
        dataset = Dataset()

        # deserializamos el dataset 
        dataset.parse(source=str(file_path), format="trig")

        # leer grafo principal
        loaded_graph = Graph()
        for triple in dataset.default_graph:
            loaded_graph.add(triple)
        for prefix, namespace in dataset.namespaces():
            loaded_graph.bind(prefix, namespace, replace=True)

        loaded_snapshots: dict[str, Graph] = {}

        # leer snapshots (si corresponde)
        if load_snapshots:
            for named_graph in dataset.graphs():
                graph_identifier = str(named_graph.identifier)
                if not graph_identifier.startswith(self._SNAPSHOT_GRAPH_PREFIX):
                    continue

                encoded_name = graph_identifier[len(self._SNAPSHOT_GRAPH_PREFIX) :]
                name = base64.urlsafe_b64decode(encoded_name).decode("utf-8")
                snapshot = Graph()
                for triple in named_graph:
                    snapshot.add(triple)
                for prefix, namespace in dataset.namespaces():
                    snapshot.bind(prefix, namespace, replace=True)
                loaded_snapshots[name] = snapshot

        # asignamos las variables (SOBREESCRIBEN las actuales)
        self.graph = loaded_graph
        self.snapshots = loaded_snapshots
        declared_ontologies = list(loaded_graph.subjects(RDF.type, OWL.Ontology))
        self.ontology_uri = (
            declared_ontologies[0] if len(declared_ontologies) == 1 else None
        )


# endregion

