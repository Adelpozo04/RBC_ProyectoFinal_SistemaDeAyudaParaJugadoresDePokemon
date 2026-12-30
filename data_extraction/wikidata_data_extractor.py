"""Consulta Wikidata e incorpora las instancias Pokémon al grafo RDF."""

from collections.abc import Callable, Sequence

from rdflib import Literal, RDF, RDFS, URIRef, XSD

from graph.rdf_graph_handler import RDFGraphHandler
from data_extraction.wikidata_query import WikidataBinding, WikidataQuery


class WikidataDataExtractor:
    """Añade al handler las instancias obtenidas mediante una consulta SPARQL.

    La consulta recupera Pokémon con nombre en español, número de Pokédex,
    creador y peso. La cantidad máxima de entidades se puede configurar.
    """

    query: str
    query_results: list[WikidataBinding]
    max_entities: int
    _query_factory: Callable[[], WikidataQuery]

    def __init__(
        self,
        max_entities: int = 153,
        query_factory: Callable[[], WikidataQuery] = WikidataQuery,
    ) -> None:
        """Configura la consulta, el límite de entidades y el cliente SPARQL.

        `query_factory` facilita sustituir el cliente durante pruebas sin
        realizar peticiones de red.
        """
        if max_entities < 1:
            raise ValueError("max_entities debe ser al menos 1")

        self.max_entities = max_entities
        self._query_factory = query_factory
        self.query_results = []
        self.query = """
PREFIX onto: <http://example.org/ontology/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX p: <http://www.wikidata.org/prop/>
PREFIX ps: <http://www.wikidata.org/prop/statement/>
PREFIX pq: <http://www.wikidata.org/prop/qualifier/>
PREFIX wikibase: <http://wikiba.se/ontology#>
PREFIX xsd: <http://www.w3.org/2001/XMLSchema#>

SELECT DISTINCT ?pokemonURI ?pokemonName ?pokedexNumber
       (GROUP_CONCAT(DISTINCT ?weight; separator=",") AS ?weights) ?creador
WHERE {
  ?pokemonURI wdt:P31/wdt:P279* wd:Q3966183 ;
              rdfs:label ?pokemonName .

  ?pokemonURI p:P1685 ?statement .
  ?statement ps:P1685 ?pokedexNumber ;
             pq:P972 wd:Q20005020 .

  OPTIONAL { ?pokemonURI wdt:P170 ?creador . }
  OPTIONAL { ?pokemonURI wdt:P2067 ?weight . }

  FILTER(LANG(?pokemonName) = "es")
}
GROUP BY ?pokemonURI ?pokemonName ?pokedexNumber ?creador
ORDER BY xsd:integer(?pokedexNumber)
"""

    def AddInstances(self, graph_handler: RDFGraphHandler) -> int:
        """Consulta Wikidata, conserva el resultado y agrega las instancias.

        Crea un cliente `WikidataQuery`, ejecuta `self.query`, asigna la
        respuesta a `query_results` y delega la escritura RDF a `_add_instances`.
        Los errores de consulta o de datos mal formados se propagan.

        Devuelve el número de entidades procesadas, hasta `max_entities`.
        """
        wikidata_query = self._query_factory()
        self.query_results = wikidata_query.execute_query(self.query)
        return self._add_instances(graph_handler, self.query_results)

    def _add_instances(
        self,
        graph_handler: RDFGraphHandler,
        results: Sequence[WikidataBinding],
    ) -> int:
        """Escribe en el grafo las instancias y propiedades presentes."""
        graph = graph_handler.graph
        entities_added = 0

        for entity in results[: self.max_entities]:
            pokemon_uri = URIRef(entity["pokemonURI"]["value"])
            pokemon_name = entity["pokemonName"]["value"]
            pokedex_number = int(entity["pokedexNumber"]["value"])

            graph.add((pokemon_uri, RDF.type, self._local("PocketMonster")))
            graph.add(
                (pokemon_uri, RDFS.label, Literal(pokemon_name, lang="es"))
            )
            graph.add(
                (
                    pokemon_uri,
                    self._local("pokedexNumber"),
                    Literal(pokedex_number, datatype=XSD.integer),
                )
            )

            creator = entity.get("creador")
            if creator is not None and creator.get("value"):
                graph.add(
                    (
                        pokemon_uri,
                        self._local("creador"),
                        URIRef(creator["value"]),
                    )
                )

            weights = entity.get("weights")
            if weights is not None:
                for weight_value in weights["value"].split(","):
                    stripped_weight = weight_value.strip()
                    if not stripped_weight:
                        continue

                    weight = float(stripped_weight)
                    graph.add(
                        (
                            pokemon_uri,
                            self._local("peso"),
                            Literal(weight, datatype=XSD.float),
                        )
                    )
                    break

            entities_added += 1

        return entities_added

    @staticmethod
    def _local(local_name: str) -> URIRef:
        """Crea una URI de la ontología local usada también por el builder."""
        return URIRef(f"http://example.org/my-ontology-pokemon/{local_name}")