"""Obtiene datos de Wikidex y los integra en el grafo RDF de Pokémon."""

import json
import logging
import re
import unicodedata
from collections.abc import Sequence
from io import StringIO
from pathlib import Path
from typing import TypeAlias, TypedDict
from urllib.parse import quote

from IPython.display import display
import pandas as pd
import requests
import time
from bs4 import BeautifulSoup
from bs4.element import Tag
from rdflib import Literal, Namespace, RDF, RDFS, URIRef, XSD

import hierarchy_data_extractor as dict_jerarquia
from graph.rdf_graph_handler import RDFGraphHandler


PageDictionary: TypeAlias = dict[str, list[pd.DataFrame]]
PokemonPageCache: TypeAlias = dict[str, PageDictionary]


class WikidexObjectData(TypedDict):
    """Campos necesarios para integrar un objeto Wikidex en el grafo."""

    nombre: str
    descripcion: str
    generacion: int
    precio_compra: int
    precio_venta: int


LOGGER = logging.getLogger(__name__)


class WikidexDataExtractor:
    """Descarga, parsea y agrega al handler los datos de Wikidex.

    Se extraen los tipos, la lista de Pokémon de una generación, sus páginas y
    la clasificación de Pokémon legendarios. Los datos por Pokémon se cachean
    como JSON con tablas pandas en formato ``split``. Los datos de objetos usan
    temporalmente registros de prueba para validar su integración.
    """

    API_URL: str = "https://www.wikidex.net/api.php"
    REQUEST_TIMEOUT: int = 30
    CACHE_VERSION: int = 1
    LOCAL: Namespace = Namespace("http://example.org/my-ontology-pokemon/")
    session: requests.Session
    pokemon_names: list[str]
    pokemon_data: PokemonPageCache
    legendary_data: PageDictionary
    objects_data: list[WikidexObjectData]

    def __init__(self, session: requests.Session | None = None) -> None:
        """Crea el extractor y una sesión HTTP reutilizable."""
        self.session = session if session is not None else requests.Session()
        self.pokemon_names = []
        self.pokemon_data = {}
        self.legendary_data = {}
        self.objects_data = []

    #TODO Esto va a graph_populater_pokemon
    def AddInstances(
        self,
        graph_handler: RDFGraphHandler,
        generation_name: str = "Primera generación",
        limit: int = 153,
        cache_path: str | Path = "pokemons_cache.json",
    ) -> int:
        """Agrega Pokémon al grafo, como en la práctica 4.

        `generation_name` identifica la sección de la página «Lista de Pokémon»
        que se procesará; `limit` limita cuántos Pokémon se integran. La caché
        guarda las páginas individuales y se reutiliza para futuras llamadas.

        Devuelve el número de Pokémon procesados. Los errores HTTP de las
        páginas principales o los datos mal formados se propagan; los errores
        HTTP de páginas individuales se registran y esa entidad se omite.
        """
        if limit < 1:
            raise ValueError("limit debe ser al menos 1")
        if not generation_name.strip():
            raise ValueError("generation_name no puede estar vacío")

        type_data = self.get_page_info("Tipo")
        self._add_types(graph_handler, type_data)

        movement_data = self.get_page_info("Lista de movimientos")
        self._integrate_movements(graph_handler, movement_data)

        pokemon_listing = self.get_page_info("Lista de Pokémon")
        pokemon_names = self._get_pokemon_names(
            pokemon_listing, generation_name, limit
        )
        pokemon_data = self._load_or_fetch_pokemon_pages(
            pokemon_names, Path(cache_path)
        )

        legendary_data = self.get_page_info("Pokémon legendario")
        self.pokemon_names = pokemon_names
        self.pokemon_data = pokemon_data
        self.legendary_data = legendary_data

        return self._integrate_pokemon(graph_handler, pokemon_data, legendary_data)

    #TODO Esto va a graph_populater_pokemon
    def AddObjects(
        self,
        graph_handler: RDFGraphHandler,
    ) -> int:
        """Obtiene datos de objetos y agrega sus instancias al grafo.

        Los registros se generan con `_get_objects_data` para probar el flujo;
        ese método podrá sustituirse por la extracción real de Wikidex.
        Devuelve el número de objetos integrados.
        """
        self.objects_data = self._get_objects_data()
        return self._integrate_objects(graph_handler, self.objects_data)

    #TODO Esto va a graph_populater_pokemon
    def _get_objects_data(self) -> list[WikidexObjectData]:
        """Crea doce registros de prueba con nombres de dict_jerarquia."""

        object_data = []

        objetos_listing = self.get_page_info("Lista de objetos")

        table = objetos_listing["Lista de objetos"][2]

        if "Gen" not in table.columns:
            raise ValueError(f"Falta la generación para Lista de objetos")

        if "Icono" not in table.columns:
            raise ValueError(f"Falta el icono para Lista de objetos")

        if "Nombre" not in table.columns:
            raise ValueError(f"Falta el nombre para Lista de objetos")

        if "Descripción" not in table.columns:
            raise ValueError(f"Falta la descripción para Lista de objetos")

        for i in dict_jerarquia.objetos_por_categoria.values():
            if i:
                for j in i:

                    object_row = table[table['Nombre'].str.contains(j, case=False, na=False)]

                    if not object_row.empty:
                        link = object_row.iloc[0]["Icono"]

                        generation = int(object_row.iloc[0]["Gen"])

                        description = object_row.iloc[0]["Descripción"]

                        if isinstance(link, str):
                            link = link.split(".")[0]
                            buy_price, sell_price = self._get_object_prices(link)
                        else:
                            buy_price = -1
                            sell_price = -1

                        objeto: WikidexObjectData = {
                            "nombre": j,
                            "generacion": generation,
                            "descripcion": description,
                            "precio_compra": buy_price,
                            "precio_venta": sell_price
                        }

                        object_data.append(objeto)
       

        return object_data

    #TODO Esto va a graph_populater_pokemon
    def _get_object_prices(self, name) -> int:

        objeto_listing = self.get_page_info(name)

        if "Ficha" in objeto_listing:
            table = objeto_listing["Ficha"][0]

            buy_row = table[table[0].str.contains("Compra:", case=False, na=False)]
            sell_row = table[table[0].str.contains("Venta:", case=False, na=False)]

            buy_price = buy_row.iloc[0][1]
            sell_price = sell_row.iloc[0][1]

            if buy_price.isdigit():
                buy_price = int(buy_price)
            else:
                buy_price = -1

            if sell_price.isdigit():
                sell_price = int(sell_price)
            else:
                sell_price = -1
        else:
            buy_price = -1
            sell_price = -1

        return buy_price, sell_price

    #TODO a data_html_extractor
    def get_page_html(self, page_title: str) -> str:
        """Solicita una página a la API de MediaWiki y devuelve su HTML.

        Los errores HTTP, de conexión, timeout y de estructura JSON se propagan
        para que el llamador pueda decidir cómo gestionarlos.
        """

        for attempt in range(5):
            response = self.session.get(
                self.API_URL,
                params={
                    "action": "wikidexpage",
                    "format": "json",
                    "formatversion": 2,
                    "title": page_title,
                },
                timeout=self.REQUEST_TIMEOUT,
            )

            if response.status_code == 429:
                wait = int(response.headers.get("Retry-After", 2 ** (attempt + 1)))
                print(f"Demasiadas peticiones. Esperando {wait} segundos...")
                time.sleep(wait)
                continue

            response.raise_for_status()
            break
        else:
            raise RuntimeError("Demasiadas peticiones a wikidex")

        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("La API de Wikidex debe devolver un objeto JSON")
        page = payload.get("wikidexpage")
        if not isinstance(page, dict) or not isinstance(page.get("text"), str):
            raise ValueError(
                f"La respuesta de Wikidex no contiene HTML para {page_title!r}"
            )
        return page["text"]

    #TODO data_processing_pokemon
    def get_page_info(self, page_title: str) -> PageDictionary:
        """Descarga una página y agrupa sus tablas HTML por encabezado."""
        html = self.get_page_html(page_title)
        soup = BeautifulSoup(html, "html.parser")
        tables = soup.find_all("table")
        return self._get_page_dictionary(tables)

    #TODO data_processing_pokemon
    @staticmethod
    def _change_img_for_text(table: Tag) -> Tag | None:
        """Reemplaza imágenes de una tabla por su texto alternativo disponible."""
        table_soup = BeautifulSoup(str(table), "html.parser")

        for ref in table_soup.find_all(['sup']):
            ref.decompose()

        for ref in table_soup.find_all(['i']):
            ref.decompose()

        for image in table_soup.find_all("img"):
            text = image.get("alt") or image.get("title")
            
            if not text:
                parent = image.find_parent("a")
                if parent:
                    text = parent.get("title") or image.get("alt")

            if isinstance(text, str) and text:
                image.replace_with(text + ".")
        return table_soup.find("table")

    #TODO data_processing_pokemon y data_to_df
    @staticmethod
    def _create_dataframe_and_title_from_table(
        table: Tag, html_info: Tag, index: int
    ) -> tuple[pd.DataFrame | None, str | None]:
        """Convierte una tabla en DataFrame y busca su encabezado HTML."""
        try:
            dataframes = pd.read_html(
                StringIO(str(table)),
                flavor="lxml",
            )
            dataframe = dataframes[0]
        except (IndexError, ValueError) as error:
            LOGGER.warning("No se pudo procesar la tabla %d: %s", index, error)
            return None, None

        heading = html_info.find_previous(
            ["h1", "h2", "h3", "h4", "h5", "h6"]
        )
        if heading is not None:
            title = heading.get_text(" ", strip=True)
            title = title.replace(" [ editar código | editar ]", "")
        elif dataframe.astype(str).eq("Pronunciación").any().any() or dataframe.astype(str).eq("Compra:").any().any():
            title = "Ficha"
        else:
            title = f"Tabla {index}"

        return dataframe, title

    #TODO data_processing_pokemon
    @staticmethod
    def _normalize_uri_name(name):
        name = str(name).strip().rstrip(".")

        name = unicodedata.normalize("NFKD", name)
        name = "".join(
            char for char in name
            if not unicodedata.combining(char)
        )

        name = re.sub(r"[^a-zA-Z0-9_]", "", name)

        return name.casefold()

    #TODO data_to_df
    def _get_page_dictionary(
        self, tables: Sequence[Tag]
    ) -> PageDictionary:
        """Parsea tablas y las agrupa por título, conservando títulos repetidos."""
        page_dictionary: PageDictionary = {}
        for index, table in enumerate(tables):

            parsed_table = self._change_img_for_text(table)
            if parsed_table is None:
                continue

            dataframe, title = self._create_dataframe_and_title_from_table(
                parsed_table, table, index
            )
            if dataframe is not None and not dataframe.empty and title:
                page_dictionary.setdefault(title, []).append(dataframe)

        return page_dictionary

    #TODO Esto va a graph_populater_pokemon
    def _add_types(
        self, graph_handler: RDFGraphHandler, type_data: PageDictionary
    ) -> None:
        """Declara las entradas de la tabla de tipos como tipos elementales."""
        tables = type_data.get("Tipos")
        if not tables or "Imagen" not in tables[0].columns:
            raise ValueError("La página de tipos no contiene la tabla 'Tipos/Imagen'")

        for type_name in tables[0]["Imagen"].dropna().tolist():
            type_name_processed = type_name.split(".")[0]
            local_name = self._normalize_uri_name(type_name_processed)
            graph_handler.graph.add(
                (self.LOCAL[local_name], RDF.type, self.LOCAL.TipoElemental)
            )
            graph_handler.graph.add(
                (self.LOCAL[local_name], RDFS.label, Literal(local_name, lang="es"))
            )
            
    #TODO Esto va a graph_populater_pokemon
    def _integrate_movements(
        self, graph_handler: RDFGraphHandler, type_data: PageDictionary 
    ) -> None:
        """Pobla el grafo de conocimiento con las entradas de los movimientos hasta un limite y agrega las propiedades de cada uno"""
        tables = type_data.get("Lista de movimientos")

        if not tables:
            raise ValueError("No esta el encabezado 'Lista de movimientos'")

        for i, row in tables[0].iloc[:467].iterrows():

            local_move_name = self._normalize_uri_name(row["Nombre"])
            movement_uri = self.LOCAL[local_move_name]

            graph_handler.graph.add(
                (movement_uri, RDF.type, self.LOCAL.MovimientoPokemon)
            )

            graph_handler.graph.add(
                (movement_uri, RDFS.label, Literal(local_move_name, lang="es"))
            )

            self._add_type_to_movement(graph_handler, row, movement_uri)
            self._add_class_to_movement(graph_handler, row, movement_uri)
            self._add_potencia_to_movement(graph_handler, row, movement_uri)
            self._add_precision_to_movement(graph_handler, row, movement_uri)
            self._add_pp_to_movement(graph_handler, row, movement_uri)
        
    #TODO Esto va a graph_populater_pokemon
    def _add_class_to_movement(
            self,
            graph_handler: RDFGraphHandler,
            row,
            movement_uri: URIRef,
    ) -> None:
        graph_handler.graph.add(
            (
                movement_uri,
                self.LOCAL.claseMovimiento,
                Literal(str(row["Clase"]), datatype=XSD.string),
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_potencia_to_movement(
            self,
            graph_handler: RDFGraphHandler,
            row,
            movement_uri: URIRef,
    ) -> None:
        if "-" in str(row["Potencia"]):
            potencia = 0
        elif "Varía" in str(row["Potencia"]):
            potencia = -1
        else:
            potencia = int(row["Potencia"])

        graph_handler.graph.add(
            (
                movement_uri,
                self.LOCAL.potencia,
                Literal(potencia, datatype=XSD.integer),
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_precision_to_movement(
            self,
            graph_handler: RDFGraphHandler,
            row,
            movement_uri: URIRef,
    ) -> None:
        if "-" in str(row["Precisión"]):
            precision = 0
        else:
            precision = int(row["Precisión"])

        graph_handler.graph.add(
            (
                movement_uri,
                self.LOCAL.precision,
                Literal(precision, datatype=XSD.integer),
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_pp_to_movement(
            self,
            graph_handler: RDFGraphHandler,
            row,
            movement_uri: URIRef,
    ) -> None:
        if "-" in str(row["PP"]):
            pp = -1
        else:
            pp = int(row["PP"])

        graph_handler.graph.add(
            (
                movement_uri,
                self.LOCAL.pp,
                Literal(pp, datatype=XSD.integer),
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_type_to_movement(
            self,
            graph_handler: RDFGraphHandler,
            row,
            movement_uri: URIRef,
    ) -> None:
        
        type_text = str(row["Tipo"])
        for type_name in type_text.split("."):
            local_type_name = self._normalize_uri_name(type_name)
            if local_type_name:
                graph_handler.graph.add(
                    (
                        movement_uri,
                        self.LOCAL.tieneTipo,
                        self.LOCAL[local_type_name],
                    )
                )

    #TODO Esto va a graph_populater_pokemon
    @staticmethod
    def _get_pokemon_names(
        pokemon_listing: PageDictionary, generation_name: str, limit: int
    ) -> list[str]:
        """Extrae hasta `limit` nombres de la sección de generación solicitada."""
        tables = pokemon_listing.get(generation_name)
        if not tables or "Nombre" not in tables[0].columns:
            raise ValueError(
                f"La página no contiene la sección {generation_name!r} "
                "con una columna 'Nombre'"
            )

        names = [
            str(name).strip()
            for name in tables[0]["Nombre"].dropna().tolist()
            if str(name).strip()
        ]
        return names[:limit]

    #TODO Esto va a graph_populater_pokemon
    def _load_or_fetch_pokemon_pages(
        self, pokemon_names: Sequence[str], cache_path: Path
    ) -> PokemonPageCache:
        """Carga la caché JSON y consulta las páginas que falten."""
        pokemon_pages = self._load_cache(cache_path)

        for pokemon_name in pokemon_names:
            if pokemon_name in pokemon_pages:
                continue
            try:
                pokemon_pages[pokemon_name] = self.get_page_info(pokemon_name)
            except requests.exceptions.RequestException as error:
                LOGGER.warning(
                    "No se pudo obtener la página de %s: %s",
                    pokemon_name,
                    error,
                )

        self._save_cache(cache_path, pokemon_pages)
        return {
            pokemon_name: pokemon_pages[pokemon_name]
            for pokemon_name in pokemon_names
            if pokemon_name in pokemon_pages
        }

    #TODO Esto va a graph_populater_pokemon
    def _load_cache(self, cache_path: Path) -> PokemonPageCache:
        """Lee y valida la caché JSON; nunca deserializa objetos ejecutables."""
        if not cache_path.exists():
            return {}

        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        if (
            not isinstance(payload, dict)
            or payload.get("version") != self.CACHE_VERSION
            or not isinstance(payload.get("pokemon_pages"), dict)
        ):
            raise ValueError(f"El formato de caché no es válido: {cache_path}")

        pokemon_pages: PokemonPageCache = {}
        for pokemon_name, page_dictionary in payload["pokemon_pages"].items():
            if not isinstance(pokemon_name, str) or not isinstance(
                page_dictionary, dict
            ):
                raise ValueError(f"Entrada inválida en la caché: {cache_path}")

            decoded_pages: PageDictionary = {}
            for title, encoded_dataframes in page_dictionary.items():
                if not isinstance(title, str) or not isinstance(
                    encoded_dataframes, list
                ):
                    raise ValueError(f"Tabla inválida en la caché: {cache_path}")

                dataframes: list[pd.DataFrame] = []
                for encoded_dataframe in encoded_dataframes:
                    if not isinstance(encoded_dataframe, str):
                        raise ValueError(
                            f"DataFrame inválido en la caché: {cache_path}"
                        )
                    dataframes.append(
                        pd.read_json(
                            StringIO(encoded_dataframe),
                            orient="split",
                        )
                    )
                decoded_pages[title] = dataframes

            pokemon_pages[pokemon_name] = decoded_pages

        return pokemon_pages

    #TODO Esto va a graph_populater_pokemon
    def _save_cache(self, cache_path: Path, pokemon_pages: PokemonPageCache) -> None:
        """Guarda páginas parseadas en JSON usando la representación split de pandas."""
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": self.CACHE_VERSION,
            "pokemon_pages": {
                pokemon_name: {
                    title: [
                        dataframe.to_json(orient="split", force_ascii=False)
                        for dataframe in dataframes
                    ]
                    for title, dataframes in page_dictionary.items()
                }
                for pokemon_name, page_dictionary in pokemon_pages.items()
            },
        }
        cache_path.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )

    #TODO Esto va a graph_populater_pokemon
    def _integrate_pokemon(
        self,
        graph_handler: RDFGraphHandler,
        pokemon_data: PokemonPageCache,
        legendary_data: PageDictionary,
    ) -> int:
        """Agrega cada Pokémon, su generación, evolución y tipos al grafo."""
        added = 0
        for pokemon_name, page_data in pokemon_data.items():
            local_name = pokemon_name.replace(" ", "")
            pokemon_uri = self.LOCAL[local_name]

            if self._is_legendary(pokemon_name, legendary_data):
                pokemon_class = self.LOCAL.PokemonLegendario
            else:
                pokemon_class = self.LOCAL.PocketMonster

            graph_handler.graph.add((pokemon_uri, RDF.type, pokemon_class))
            graph_handler.graph.add(
                (pokemon_uri, RDFS.label, Literal(local_name, lang="es"))
            )

            self._add_generation(graph_handler, page_data, pokemon_uri)
            self._add_preevolution(
                graph_handler, page_data, pokemon_name, pokemon_uri
            )
            self._add_evolution(graph_handler, page_data, pokemon_name, pokemon_uri)
            self._add_location_to_pokemon(graph_handler, page_data, pokemon_uri)
            self._add_description_to_pokemon(graph_handler, page_data, pokemon_uri)
            self._add_specification_to_pokemon(graph_handler, page_data, pokemon_uri) #altura y peso y color

            self._add_moves_to_pokemon(graph_handler, page_data, pokemon_uri)
            self._add_types_to_pokemon(graph_handler, page_data, pokemon_uri)
            added += 1

        return added

    #TODO Esto va a graph_populater_pokemon
    def _integrate_objects(
        self,
        graph_handler: RDFGraphHandler,
        objects_data: Sequence[WikidexObjectData],
    ) -> int:
        """Agrega objetos con las clases indicadas en dict_jerarquia.

        Los nombres pueden pertenecer a más de una categoría. Si un nombre no
        aparece en el diccionario, lanza `ValueError`.
        """
        object_classes: dict[str, list[str]] = {}
        for category_path, category_objects in (
            dict_jerarquia.objetos_por_categoria.items()
        ):
            class_name = category_path.rsplit("/", maxsplit=1)[-1]
            for category_object in category_objects:
                classes = object_classes.setdefault(category_object, [])
                if class_name not in classes:
                    classes.append(class_name)

        added = 0
        graph = graph_handler.graph
        for object_data in objects_data:
            name_value = object_data["nombre"]
            description = object_data["descripcion"]
            generation = object_data["generacion"]
            purchase_price = object_data["precio_compra"]
            sale_price = object_data["precio_venta"]

            if not isinstance(name_value, str):
                raise TypeError("El nombre del objeto debe ser texto")
            name = name_value.strip()
            if not name:
                raise ValueError("El nombre del objeto no puede estar vacío")
            if not isinstance(description, str):
                raise TypeError("La descripción del objeto debe ser texto")
            for field_name, value in (
                ("generacion", generation),
                ("precio_compra", purchase_price),
                ("precio_venta", sale_price),
            ):
                if isinstance(value, bool) or not isinstance(value, int):
                    raise TypeError(f"{field_name} debe ser un entero")

            class_names = object_classes.get(name)
            if not class_names:
                raise ValueError(
                    f"No se encontró una categoría para el objeto {name!r}"
                )

            object_uri = self.LOCAL["objetos/" + name.replace(" ", "")]
            graph.add((object_uri, RDF.type, self.LOCAL.Objeto))
            for class_name in class_names:
                graph.add((object_uri, RDF.type, self.LOCAL[class_name]))
            graph.add(
                (object_uri, RDFS.label, Literal(name, lang="es"))
            )
            graph.add(
                (
                    object_uri,
                    self.LOCAL.descripcion,
                    Literal(description, datatype=XSD.string),
                )
            )
            graph.add(
                (
                    object_uri,
                    self.LOCAL.generacion,
                    Literal(generation, datatype=XSD.integer),
                )
            )
            graph.add(
                (
                    object_uri,
                    self.LOCAL.coste,
                    Literal(purchase_price, datatype=XSD.integer),
                )
            )
            graph.add(
                (
                    object_uri,
                    self.LOCAL.precioVenta,
                    Literal(sale_price, datatype=XSD.integer),
                )
            )
            added += 1

        return added

    #TODO Esto va a graph_populater_pokemon
    @staticmethod
    def _is_legendary(
        pokemon_name: str, legendary_data: PageDictionary
    ) -> bool:
        """Comprueba si el nombre aparece en la tabla de clasificación legendaria."""
        tables = legendary_data.get("Clasificación")
        if not tables:
            raise ValueError(
                "La página de Pokémon legendarios no contiene "
                "la tabla 'Clasificación'"
            )

        classification_text = " ".join(
            str(value)
            for value in tables[0].fillna("").to_numpy().ravel()
        )
        return re.search(
            rf"(?<!\w){re.escape(pokemon_name)}(?!\w)",
            classification_text,
            flags=re.IGNORECASE,
        ) is not None

    #TODO Esto va a graph_populater_pokemon
    def _add_generation(
        self,
        graph_handler: RDFGraphHandler,
        page_data: PageDictionary,
        pokemon_uri: URIRef,
    ) -> None:
        """Añade la generación indicada en la tabla de localización."""
        table = self._require_table(page_data, "Localización", pokemon_uri)
        if "Gen." not in table.columns or table.empty:
            raise ValueError(f"Falta la generación para {pokemon_uri}")

        generation = int(table.iloc[0]["Gen."])
        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.generacion,
                Literal(generation, datatype=XSD.integer),
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_preevolution(
        self,
        graph_handler: RDFGraphHandler,
        page_data: PageDictionary,
        pokemon_name: str,
        pokemon_uri: URIRef,
    ) -> None:
        """Añade la preevolución cuando la tabla de evolución la especifica."""
        tables = page_data.get("Evolución")
        if not tables or tables[0].empty:
            return

        row = tables[0].iloc[0]
        for index, value in enumerate(row):
            if pokemon_name.casefold() not in str(value).casefold():
                continue
            if index >= 2:
                previous_name = str(row.iloc[index - 2]).split()
                previous_name = previous_name[0].split(".")[0]
                if previous_name:
                    graph_handler.graph.add(
                        (
                            pokemon_uri,
                            self.LOCAL.preevolucion,
                            self.LOCAL[previous_name],
                        )
                    )

            return

    #TODO Esto va a graph_populater_pokemon
    def _add_evolution(
        self,
        graph_handler: RDFGraphHandler,
        page_data: PageDictionary,
        pokemon_name: str,
        pokemon_uri: URIRef,
    ) -> None:
        """Añade la evolución cuando la tabla de evolución la especifica."""
        tables = page_data.get("Evolución")
        if not tables or tables[0].empty:
            return

        row = tables[0].iloc[0]
        for index, value in enumerate(row):
            if pokemon_name.casefold() not in str(value).casefold():
                continue
            if index <= 2 and len(row) > index + 2:
                next_name = str(row.iloc[index + 2]).split()
                next_name = next_name[0].split(".")[0]
                if next_name:
                    graph_handler.graph.add(
                        (
                            pokemon_uri,
                            self.LOCAL.evolucion,
                            self.LOCAL[next_name],
                        )
                    )

            return

    #TODO Esto va a graph_populater_pokemon
    def _add_location_to_pokemon(
            self,
            graph_handler: RDFGraphHandler,
            page_data: PageDictionary,
            pokemon_uri: URIRef,
    ) -> None:
        """Añade la localización del pokemon en la cuarta generacion segun su ficha"""
        table = self._require_table(page_data, "Localización", pokemon_uri)

        column_location = table.loc[table['Edición'] == 'Oro HeartGold', 'Localización']

        if column_location.empty:
            text = "Pertenece a una generación posterior a" + "Oro HeartGold"
        else:
            text = column_location.iloc[0]

        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.location,
                Literal(text, datatype=XSD.string)
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_description_to_pokemon(
            self,
            graph_handler: RDFGraphHandler,
            page_data: PageDictionary,
            pokemon_uri: URIRef,
    ) -> None:
        """Añade la descripción del pokemon en la cuarta generacion segun la pokedex"""
        table = self._require_table(page_data, "Descripción Pokédex", pokemon_uri)

        column_description = table.loc[table['Edición'] == 'Oro HeartGold', 'Descripción de la Pokédex']

        if column_description.empty:
            text = "Pertenece a una generación posterior a" + "Oro HeartGold"
        else:
            text = column_description.iloc[0]

        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.descripcion,
                Literal(text, datatype=XSD.string)
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_specification_to_pokemon(
            self,
            graph_handler: RDFGraphHandler,
            page_data: PageDictionary,
            pokemon_uri: URIRef,
    ) -> None:
        """Añade datos que se encuentran en la ficha al pokemon"""
        table = self._require_table(page_data, "Ficha", pokemon_uri)

        height_row = table.loc[table.iloc[:, 0].str.lower() == "altura", table.columns[1]]
        weigth_row = table.loc[table.iloc[:, 0].str.lower() == "peso", table.columns[1]]
        color_row = table.loc[table.iloc[:, 0].str.lower() == "color", table.columns[1]]

        if height_row.empty:
            raise ValueError(f"La ficha no contiene la altura de {pokemon_uri}")

        if weigth_row.empty:
            raise ValueError(f"La ficha no contiene el peso de {pokemon_uri}")

        if color_row.empty:
            raise ValueError(f"La ficha no contiene el color de {pokemon_uri}")

        height_text = str(height_row.iloc[0])
        weigth_text = str(weigth_row.iloc[0])

        height = float(height_text.replace(" m", "").replace(",", "."))
        weigth = float(weigth_text.replace(" kg", "").replace(",", "."))

        color_text = str(color_row.iloc[0])

        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.altura,
                Literal(height, datatype=XSD.float)
            )
        )

        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.peso,
                Literal(weigth, datatype=XSD.float)
            )
        )

        graph_handler.graph.add(
            (
                pokemon_uri,
                self.LOCAL.color,
                Literal(color_text, datatype=XSD.string)
            )
        )

    #TODO Esto va a graph_populater_pokemon
    def _add_types_to_pokemon(
        self,
        graph_handler: RDFGraphHandler,
        page_data: PageDictionary,
        pokemon_uri: URIRef,
    ) -> None:
        """Añade los tipos mostrados en la ficha del Pokémon."""
        table = self._require_table(page_data, "Ficha", pokemon_uri)
        if table.shape[0] <= 3 or table.shape[1] <= 1:
            raise ValueError(f"La ficha no contiene los tipos de {pokemon_uri}")

        type_text = str(table.iloc[3, 1])
        for type_name in type_text.split("."):
            local_type_name = self._normalize_uri_name(type_name)
            if local_type_name:
                graph_handler.graph.add(
                    (
                        pokemon_uri,
                        self.LOCAL.tieneTipo,
                        self.LOCAL[local_type_name],
                    )
                )

    #TODO Esto va a graph_populater_pokemon
    def _add_moves_to_pokemon(
            self,
            graph_handler: RDFGraphHandler,
            page_data: PageDictionary,
            pokemon_uri: URIRef,
        ) -> None:
            """Añade los movimientos por nivel del Pokémon."""
            table = self._require_table(page_data, "Subiendo de nivel", pokemon_uri)

            for i, row in table.iloc[:].iterrows():
                move_text = str(row["Movimiento"])
                local_move_name = self._normalize_uri_name(move_text)
                if local_move_name:
                    graph_handler.graph.add(
                        (
                            pokemon_uri,
                            self.LOCAL.puedeAprenderMovimiento,
                            self.LOCAL[local_move_name],
                        )
                    )

    #TODO Esto va a graph_populater_pokemon
    @staticmethod
    def _require_table(
        page_data: PageDictionary, title: str, pokemon_uri: URIRef
    ) -> pd.DataFrame:
        """Devuelve la primera tabla requerida o informa qué dato falta."""
        tables = page_data.get(title)
        if not tables:
            raise ValueError(f"Falta la tabla {title!r} para {pokemon_uri}")
        return tables[0]

    #TODO Esto va a graph_populater_pokemon
    @staticmethod
    def _require_table_without_uri(
        page_data: PageDictionary, title: str, search: str
    ) -> pd.DataFrame:
        """Devuelve la primera tabla requerida o informa qué dato falta."""
        tables = page_data.get(title)
        if not tables:
            raise ValueError(f"Falta la tabla {title!r} para {search}")
        return tables[0]