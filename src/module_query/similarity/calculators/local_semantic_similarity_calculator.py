"""Métricas de similitud semántica sobre un grafo RDF local."""

import math
from typing import TypedDict

from rdflib import Graph, URIRef
from rdflib.query import ResultRow


WIKIDATA_ENTITY_NAMESPACE = "http://www.wikidata.org/entity/"


class SimilarEntity(TypedDict):
    """Resultado de similitud para una entidad candidata."""

    qid: str
    label: str
    similarity: float
    details: dict[str, float]


class LocalSemanticSimilarityCalculator:
    """Calcula métricas semánticas consultando un grafo RDF local.

    Las consultas SPARQL se ejecutan directamente sobre el `rdflib.Graph`
    recibido. Los resultados se cachean por texto de consulta para reutilizar
    las respuestas durante el cálculo de las distintas métricas.
    """

    graph: Graph
    cache: dict[str, list[ResultRow]]

    def __init__(self, graph: Graph) -> None:
        """Inicializa el calculador con una ontología RDF ya cargada."""
        self.graph = graph
        self.cache = {}

        print(f"Calculador inicializado con {len(self.graph)} triples")
        print("Usando consultas SPARQL sobre grafo local\n")

    def execute_query(self, query: str) -> list[ResultRow]:
        """Ejecuta una consulta SPARQL y cachea sus filas.

        Los errores de consulta se propagan para no confundir fallos con una
        respuesta legítima sin resultados.
        """
        if query not in self.cache:
            results = self.graph.query(query)
            self.cache[query] = list(results)
        return self.cache[query]

    @staticmethod
    def _entity_uri(entity_id: str | URIRef) -> URIRef:
        """Resuelve un QID de Wikidata o una URI completa del grafo local."""
        if isinstance(entity_id, URIRef):
            return entity_id
        if entity_id.startswith(("http://", "https://", "urn:")):
            return URIRef(entity_id)
        if entity_id.startswith("Q") and entity_id[1:].isdigit():
            return URIRef(f"{WIKIDATA_ENTITY_NAMESPACE}{entity_id}")
        raise ValueError(
            "La entidad debe ser un QID de Wikidata o una URI completa: "
            f"{entity_id!r}"
        )

    @staticmethod
    def _property_filter(entity_uri: URIRef) -> str:
        """Limita propiedades a wdt: o excluye metadatos RDF en grafos locales."""
        if str(entity_uri).startswith(WIKIDATA_ENTITY_NAMESPACE):
            return "FILTER(STRSTARTS(STR(?property), STR(wdt:)))"
        return "FILTER(?property NOT IN (rdf:type, rdfs:label))"

    def get_least_common_subsumer(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> tuple[str | None, str | None]:
        """Encuentra el ancestro común más específico de dos entidades."""
        entity1_uri = self._entity_uri(entity1_qid)
        entity2_uri = self._entity_uri(entity2_qid)
        query = f"""
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

        SELECT ?lcs ?lcsLabel WHERE {{
          {entity1_uri.n3()} rdf:type ?class1 .
          {entity2_uri.n3()} rdf:type ?class2 .

          FILTER NOT EXISTS {{
            {entity1_uri.n3()} rdf:type ?moreSpecificClass1 .
            ?moreSpecificClass1 rdfs:subClassOf+ ?class1 .
          }}
          FILTER NOT EXISTS {{
            {entity2_uri.n3()} rdf:type ?moreSpecificClass2 .
            ?moreSpecificClass2 rdfs:subClassOf+ ?class2 .
          }}

          ?class1 rdfs:subClassOf* ?lcs .
          ?class2 rdfs:subClassOf* ?lcs .

          FILTER NOT EXISTS {{
            ?sublcs rdfs:subClassOf+ ?lcs .
            ?class1 rdfs:subClassOf* ?sublcs .
            ?class2 rdfs:subClassOf* ?sublcs .
          }}

          OPTIONAL {{ ?lcs rdfs:label ?lcsLabel . }}
        }}
        LIMIT 1
        """

        results = self.execute_query(query)
        if not results:
            return None, None

        row = results[0]
        lcs_uri = str(row.lcs)
        lcs_id = (
            lcs_uri.removeprefix(WIKIDATA_ENTITY_NAMESPACE)
            if lcs_uri.startswith(WIKIDATA_ENTITY_NAMESPACE)
            else lcs_uri
        )
        lcs_label = str(row.lcsLabel) if row.lcsLabel else "Unknown"
        return lcs_id, lcs_label

    def get_depth(self, entity_qid: str | URIRef) -> int:
        """Cuenta las clases ancestras de una entidad mediante SPARQL."""
        entity_uri = self._entity_uri(entity_qid)
        query = f"""
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>

        SELECT (COUNT(DISTINCT ?parent) AS ?depth) WHERE {{
          {entity_uri.n3()} rdf:type ?class .
          ?class rdfs:subClassOf* ?parent .
        }}
        """

        results = self.execute_query(query)
        return int(results[0].depth) if results else 0

    def _get_class_depth(self, class_uri: URIRef) -> int:
        """Cuenta una clase y todos sus ancestros en la jerarquía."""
        query = f"""
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT (COUNT(DISTINCT ?parent) AS ?depth) WHERE {{
          {class_uri.n3()} rdfs:subClassOf* ?parent .
        }}
        """

        results = self.execute_query(query)
        return int(results[0].depth) if results else 0

    def get_shortest_path_length(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> int | float:
        """Calcula la longitud de camino usando las profundidades y el LCS."""
        lcs_qid, _ = self.get_least_common_subsumer(entity1_qid, entity2_qid)
        if not lcs_qid:
            return math.inf

        depth1 = self.get_depth(entity1_qid)
        depth2 = self.get_depth(entity2_qid)
        depth_lcs = self._get_class_depth(self._entity_uri(lcs_qid))
        return (depth1 - depth_lcs) + (depth2 - depth_lcs)

    def path_similarity(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> float:
        """Calcula la similitud Path: ``1 / (1 + shortest_path)``."""
        path_length = self.get_shortest_path_length(entity1_qid, entity2_qid)
        if math.isinf(path_length):
            return 0.0
        return 1.0 / (1.0 + path_length)

    def wu_palmer_similarity(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> float:
        """Calcula la similitud Wu-Palmer basada en la profundidad del LCS."""
        lcs_qid, _ = self.get_least_common_subsumer(entity1_qid, entity2_qid)
        if not lcs_qid:
            return 0.0

        depth1 = self.get_depth(entity1_qid)
        depth2 = self.get_depth(entity2_qid)
        depth_lcs = self._get_class_depth(self._entity_uri(lcs_qid))
        if depth1 + depth2 == 0:
            return 0.0
        return (2.0 * depth_lcs) / (depth1 + depth2)

    def get_properties(self, entity_qid: str | URIRef) -> set[str]:
        """Devuelve propiedades directas de Wikidata o del grafo local."""
        entity_uri = self._entity_uri(entity_qid)
        property_filter = self._property_filter(entity_uri)
        query = f"""
        PREFIX wdt: <http://www.wikidata.org/prop/direct/>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT DISTINCT ?property WHERE {{
          {entity_uri.n3()} ?property ?value .
          {property_filter}
        }}
        """

        return {
            str(row.property)
            for row in self.execute_query(query)
        }

    def get_property_values(
        self, entity_qid: str | URIRef
    ) -> list[tuple[str, str]]:
        """Devuelve pares directos de URI de propiedad y valor."""
        entity_uri = self._entity_uri(entity_qid)
        property_filter = self._property_filter(entity_uri)
        query = f"""
        PREFIX wdt: <http://www.wikidata.org/prop/direct/>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT ?property ?value WHERE {{
          {entity_uri.n3()} ?property ?value .
          {property_filter}
        }}
        """

        return [
            (str(row.property), str(row.value))
            for row in self.execute_query(query)
        ]

    def jaccard_property_similarity(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> float:
        """Calcula Jaccard entre los conjuntos de propiedades de dos entidades."""
        properties1 = self.get_properties(entity1_qid)
        properties2 = self.get_properties(entity2_qid)
        union_size = len(properties1 | properties2)
        if union_size == 0:
            return 0.0
        return len(properties1 & properties2) / union_size

    def shared_value_similarity(
        self, entity1_qid: str | URIRef, entity2_qid: str | URIRef
    ) -> float:
        """Calcula Jaccard entre pares de propiedad-valor compartidos."""
        entity1_uri = self._entity_uri(entity1_qid)
        entity2_uri = self._entity_uri(entity2_qid)
        property_filter = self._property_filter(entity1_uri)
        query = f"""
        PREFIX wdt: <http://www.wikidata.org/prop/direct/>
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT (COUNT(DISTINCT ?property) AS ?sharedProps)
               (COUNT(DISTINCT ?sharedValue) AS ?sharedValues)
        WHERE {{
          {{
            SELECT DISTINCT ?property ?sharedValue WHERE {{
              {entity1_uri.n3()} ?property ?sharedValue .
              {entity2_uri.n3()} ?property ?sharedValue .
              {property_filter}
            }}
          }}
        }}
        """

        if not self.execute_query(query):
            return 0.0

        pairs1 = set(self.get_property_values(entity1_qid))
        pairs2 = set(self.get_property_values(entity2_qid))
        union_size = len(pairs1 | pairs2)
        if union_size == 0:
            return 0.0
        return len(pairs1 & pairs2) / union_size

    def get_all_entities(self) -> list[str]:
        """Obtiene los QID de entidades Wikidata que tienen una clase."""
        query = """
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX owl: <http://www.w3.org/2002/07/owl#>
        PREFIX wd: <http://www.wikidata.org/entity/>

        SELECT DISTINCT ?entity WHERE {
          ?entity rdf:type ?class .
          FILTER NOT EXISTS { ?entity rdf:type owl:Class }
          FILTER NOT EXISTS { ?entity rdf:type owl:ObjectProperty }
          FILTER(STRSTARTS(STR(?entity), STR(wd:)))
        }
        """

        entities: list[str] = []
        for row in self.execute_query(query):
            qid = str(row.entity).split("/")[-1]
            if qid.startswith("Q") and qid[1:].isdigit():
                entities.append(qid)
        return entities

    def get_label(self, entity_qid: str | URIRef) -> str:
        """Obtiene una etiqueta de la entidad o devuelve su QID si no hay una."""
        entity_uri = self._entity_uri(entity_qid)
        query = f"""
        PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

        SELECT ?label WHERE {{
          {entity_uri.n3()} rdfs:label ?label .
        }}
        LIMIT 1
        """

        results = self.execute_query(query)
        return str(results[0].label) if results else entity_qid

    def hybrid_similarity(
        self, entity1_qid: str, entity2_qid: str
    ) -> dict[str, float]:
        """TODO: combinar métricas estructurales y de propiedades.

        Deberá calcular un valor total y devolver también el detalle de las
        métricas Path, Wu-Palmer, Jaccard de propiedades y valores compartidos.
        El notebook no define cómo normalizarlas ni qué ponderaciones aplicar,
        por lo que esta función permanece sin implementar.
        """
        raise NotImplementedError(
            "TODO: definir normalización y ponderación para la similitud híbrida "
            f"(entidades {entity1_qid!r} y {entity2_qid!r})"
        )

    def find_similar_entities(
        self, target_qid: str, top_k: int = 5
    ) -> list[SimilarEntity]:
        """Ordena las entidades por similitud híbrida descendente.

        Esta función necesita `hybrid_similarity`; hasta que se implemente,
        propaga explícitamente su `NotImplementedError`.
        """
        all_entities = self.get_all_entities()
        candidates = [entity for entity in all_entities if entity != target_qid]

        similarities: list[SimilarEntity] = []
        for candidate_qid in candidates:
            similarity = self.hybrid_similarity(target_qid, candidate_qid)
            similarities.append(
                {
                    "qid": candidate_qid,
                    "label": self.get_label(candidate_qid),
                    "similarity": similarity["total"],
                    "details": similarity,
                }
            )

        similarities.sort(
            key=lambda result: result["similarity"],
            reverse=True,
        )
        return similarities[:top_k]
