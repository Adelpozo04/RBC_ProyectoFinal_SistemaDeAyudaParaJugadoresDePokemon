"""Enlaza entidades Pokémon equivalentes entre Wikidata y Wikidex."""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from urllib.parse import quote

from rdflib import Literal, Namespace, OWL, RDF, RDFS, URIRef, XSD

from graph.rdf_graph_handler import RDFGraphHandler
from data_extraction.wikidata_query import WikidataBinding
from data_extraction.wikidex_data_extractor import PageDictionary


class WikisLinker:
    """Crea recursos locales y relaciones ``owl:sameAs`` entre ambas wikis.

    Los nombres se normalizan para emparejar diferencias de acentos,
    mayúsculas, espacios y signos. Cada coincidencia enlaza la URI local, la
    URI de Wikidata y la URI de Wikidex.
    """

    LOCAL: Namespace
    wikidex_base: str

    def __init__(
        self,
        local_namespace: Namespace | None = None,
        wikidex_base: str = "https://www.wikidex.net/wiki/",
    ) -> None:
        """Configura el namespace local y la base de las páginas de Wikidex."""
        self.LOCAL = (
            local_namespace
            if local_namespace is not None
            else Namespace("http://example.org/my-ontology-pokemon/")
        )
        self.wikidex_base = wikidex_base

    def LinkWikis(
        self,
        graph_handler: RDFGraphHandler,
        wikidata_results: Sequence[WikidataBinding],
        wikidex_pokemons: Iterable[str],
        legendary_data: PageDictionary | None = None,
    ) -> int:
        """Empareja nombres y escribe sus datos y vínculos en el grafo.

        Los nombres de Wikidex pueden provenir de una lista o de las claves del
        diccionario `pokemon_data` de `WikidexDataExtractor`. Las entradas sin
        coincidencia se omiten. Los campos opcionales de Wikidata se agregan
        solo cuando están presentes; errores de conversión de datos se propagan.

        Devuelve el número de Pokémon enlazados.
        """
        wikidex_by_name = {
            self.normalize_pokemon_name(name): name
            for name in wikidex_pokemons
        }
        legendary_text = self._get_legendary_text(legendary_data)

        linked = 0
        for entity in wikidata_results:
            pokemon_wikidata = URIRef(entity["pokemonURI"]["value"])
            pokemon_name = entity["pokemonName"]["value"]
            wikidex_name = wikidex_by_name.get(
                self.normalize_pokemon_name(pokemon_name)
            )
            if wikidex_name is None:
                continue

            pokemon_local = self.LOCAL[wikidex_name.replace(" ", "")]
            graph = graph_handler.graph
            graph.add((pokemon_local, RDF.type, self.LOCAL.PocketMonster))
            graph.add(
                (pokemon_local, RDFS.label, Literal(wikidex_name, lang="es"))
            )

            if self._is_legendary(wikidex_name, legendary_text):
                graph.add(
                    (pokemon_local, RDF.type, self.LOCAL.PokemonLegendario)
                )

            pokedex_number = entity.get("pokedexNumber", {}).get("value")
            if pokedex_number:
                graph.add(
                    (
                        pokemon_local,
                        self.LOCAL.pokedexNumber,
                        Literal(int(pokedex_number), datatype=XSD.integer),
                    )
                )

            weights = entity.get("weights", {}).get("value", "")
            for weight_value in weights.split(","):
                weight_value = weight_value.strip()
                if weight_value:
                    graph.add(
                        (
                            pokemon_local,
                            self.LOCAL.peso,
                            Literal(float(weight_value), datatype=XSD.float),
                        )
                    )

            wikidex_uri = URIRef(
                self.wikidex_base + quote(wikidex_name.replace(" ", "_"))
            )
            self._add_same_as_links(
                graph_handler,
                (pokemon_local, pokemon_wikidata, wikidex_uri),
            )
            linked += 1

        return linked

    @staticmethod
    def normalize_pokemon_name(name: str) -> str:
        """Normaliza un nombre eliminando diacríticos y caracteres no alfanuméricos."""
        normalized = unicodedata.normalize("NFKD", str(name))
        without_diacritics = "".join(
            character
            for character in normalized
            if not unicodedata.combining(character)
        )
        without_diacritics = without_diacritics.replace("♀", "female")
        without_diacritics = without_diacritics.replace("♂", "male")
        return "".join(
            character
            for character in without_diacritics.casefold()
            if character.isalnum()
        )

    @staticmethod
    def _get_legendary_text(
        legendary_data: PageDictionary | None,
    ) -> str:
        """Concatena el texto de las tablas cuyo título indica clasificación."""
        if not legendary_data:
            return ""

        text_parts: list[str] = []
        for title, tables in legendary_data.items():
            if "clasific" not in WikisLinker.normalize_pokemon_name(title):
                continue
            for table in tables:
                text_parts.extend(
                    str(value)
                    for value in table.fillna("").to_numpy().ravel()
                )

        normalized = unicodedata.normalize("NFKD", " ".join(text_parts))
        return "".join(
            character
            for character in normalized
            if not unicodedata.combining(character)
        ).casefold()

    @staticmethod
    def _is_legendary(pokemon_name: str, legendary_text: str) -> bool:
        """Busca el nombre completo con límites para evitar coincidencias parciales."""
        normalized_name = unicodedata.normalize("NFKD", pokemon_name)
        normalized_name = "".join(
            character
            for character in normalized_name
            if not unicodedata.combining(character)
        ).casefold()
        return (
            re.search(
                r"(?<![a-z0-9])"
                + re.escape(normalized_name)
                + r"(?![a-z0-9])",
                legendary_text,
            )
            is not None
        )

    @staticmethod
    def _add_same_as_links(
        graph_handler: RDFGraphHandler,
        equivalent_uris: Sequence[URIRef],
    ) -> None:
        """Añade owl:sameAs en ambas direcciones para cada par de URIs distintos."""
        graph = graph_handler.graph
        for subject in equivalent_uris:
            for object_uri in equivalent_uris:
                if subject != object_uri:
                    graph.add((subject, OWL.sameAs, object_uri))
