"""Generador Text2SPARQL basado en reglas y plantillas para el grafo Pokémon."""

from __future__ import annotations

import re
import unicodedata

from rdflib import Graph, RDF, URIRef

from graphrag.domain.graph_schema import GraphSchema


class SPARQLRulesGenerator:
    """Traduce preguntas en español a consultas SPARQL mediante plantillas deterministas.

    Inspecciona el grafo al inicializarse para indexar los nombres normalizados
    de Pokémon, movimientos, tipos elementales, objetos y categorías presentes.
    De este modo las reglas se adaptan dinámicamente al subconjunto de datos
    cargado en cada momento.

    Attributes:
        graph: Grafo RDF activo.
        schema: Esquema extraído del grafo.
        pokemon_index: Mapa ``nombre_normalizado -> URI completa``.
        move_index: Mapa ``nombre_normalizado -> URI completa``.
        type_index: Mapa ``nombre_normalizado -> URI completa``.
        object_index: Mapa ``nombre_normalizado -> URI completa``.
        object_class_index: Mapa ``nombre_normalizado_categoria -> nombre_local_uri``.
    """

    graph: Graph
    schema: GraphSchema
    pokemon_index: dict[str, str]
    move_index: dict[str, str]
    type_index: dict[str, str]
    object_index: dict[str, str]
    object_class_index: dict[str, str]

    def __init__(self, graph: Graph, schema: GraphSchema) -> None:
        """Inicializa el generador e indexa entidades del grafo para reconocimiento.

        Args:
            graph: Grafo RDF de Pokémon.
            schema: Instancia de ``GraphSchema`` asociada al grafo.
        """
        self.graph = graph
        self.schema = schema
        self.pokemon_index = {}
        self.move_index = {}
        self.type_index = {}
        self.object_index = {}
        self.object_class_index = {}
        self._build_entity_indexes()

    @staticmethod
    def normalize_text(text: str) -> str:
        """Normaliza texto a minúsculas sin tildes para emparejamiento robusto."""
        decomposed = unicodedata.normalize("NFD", str(text).lower())
        return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")

    def _local_name(self, uri: URIRef) -> str:
        """Extrae la parte relativa al namespace ``local:`` de una URI."""
        local_ns = self.schema.prefixes.get("local")
        uri_str = str(uri)
        if local_ns is not None and uri_str.startswith(str(local_ns)):
            return uri_str[len(str(local_ns)) :]
        return uri_str.rsplit("#", maxsplit=1)[-1].rsplit("/", maxsplit=1)[-1]

    def _build_entity_indexes(self) -> None:
        """Recorre el grafo para indexar Pokémon, movimientos, tipos y objetos."""
        local_ns = self.schema.prefixes.get("local")
        if local_ns is None:
            return

        # 1. Pokémon (regulares y legendarios). Usamos URI completa para soportar
        # nombres con caracteres especiales (p. ej. Farfetch'd, Mr.Mime, Nidoran♀).
        for cls_uri in (local_ns.PocketMonster, local_ns.PokemonLegendario):
            for subj in self.graph.subjects(RDF.type, cls_uri):
                if isinstance(subj, URIRef):
                    key = self.normalize_text(self.schema.get_label(subj))
                    self.pokemon_index[key] = str(subj)

        # 2. Movimientos.
        for subj in self.graph.subjects(RDF.type, local_ns.MovimientoPokemon):
            if isinstance(subj, URIRef):
                key = self.normalize_text(self.schema.get_label(subj))
                self.move_index[key] = str(subj)

        # 3. Tipos elementales (aceptando tanto "Tipo Fuego" como "Fuego").
        for subj in self.graph.subjects(RDF.type, local_ns.TipoElemental):
            if isinstance(subj, URIRef):
                label_norm = self.normalize_text(self.schema.get_label(subj))
                uri_str = str(subj)
                self.type_index[label_norm] = uri_str
                short_type = re.sub(r"^tipo\s+", "", label_norm).strip()
                if short_type:
                    self.type_index[short_type] = uri_str

        # 4. Objetos (URI completa porque contienen '/' como 'objetos/UltraBall',
        # ilegal sin escapar en nombres prefijados SPARQL 1.1) y sus categorías.
        for subj in self.graph.subjects(RDF.type, local_ns.Objeto):
            if isinstance(subj, URIRef):
                key = self.normalize_text(self.schema.get_label(subj))
                self.object_index[key] = str(subj)

        for cls_uri in self.schema.classes:
            if local_ns.Objeto in self.schema.get_ancestors(cls_uri):
                label_norm = self.normalize_text(self.schema.get_label(cls_uri))
                local_name = self._local_name(cls_uri)
                self.object_class_index[label_norm] = local_name
                self.object_class_index[self.normalize_text(local_name)] = local_name

    @staticmethod
    def _find_entity(normalized_question: str, index: dict[str, str]) -> str | None:
        """Busca la entidad más larga del índice que aparezca como palabra completa."""
        for name_norm in sorted(index.keys(), key=len, reverse=True):
            if not name_norm:
                continue
            pattern = rf"(?<!\w){re.escape(name_norm)}(?!\w)"
            if re.search(pattern, normalized_question):
                return index[name_norm]
        return None

    def generate(self, question: str) -> str | None:
        """Genera una consulta SPARQL si la pregunta encaja con alguna plantilla.

        Args:
            question: Pregunta en lenguaje natural.

        Returns:
            Cadena SPARQL (sin ``PREFIX``) o ``None`` si ninguna regla aplica.
        """
        q = self.normalize_text(question)

        pokemon = self._find_entity(q, self.pokemon_index)
        move = self._find_entity(q, self.move_index)
        elem_type = self._find_entity(q, self.type_index)
        obj = self._find_entity(q, self.object_index)

        # --- Reglas sobre un Pokémon concreto ---
        if pokemon:
            if "legendario" in q and ("es " in q or "son " in q or "?" in question):
                return f"ASK {{ <{pokemon}> a local:PokemonLegendario . }}"

            if "preevolucion" in q or "evoluciona de" in q or "antes de" in q:
                return f"SELECT ?preevolucion WHERE {{ <{pokemon}> local:preevolucion ?preevolucion }}"

            if "evolucion" in q or "evoluciona" in q:
                return f"SELECT ?evolucion WHERE {{ <{pokemon}> local:evolucion ?evolucion }}"

            if "tipo" in q:
                return f"SELECT ?tipo WHERE {{ <{pokemon}> local:tieneTipo ?tipo }}"

            if "movimiento" in q or "ataque" in q or "aprende" in q:
                if "cuanto" in q or "cuanta" in q:
                    return (
                        "SELECT (COUNT(?m) AS ?total) WHERE { "
                        f"<{pokemon}> local:puedeAprenderMovimiento ?m }}"
                    )
                return (
                    "SELECT ?movimiento WHERE { "
                    f"<{pokemon}> local:puedeAprenderMovimiento ?movimiento }} "
                    "ORDER BY ?movimiento"
                )

            if "peso" in q or "pesa" in q:
                return f"SELECT ?peso WHERE {{ <{pokemon}> local:peso ?peso }}"

            if "altura" in q or "mide" in q:
                return f"SELECT ?altura WHERE {{ <{pokemon}> local:altura ?altura }}"

            if "color" in q:
                return f"SELECT ?color WHERE {{ <{pokemon}> local:color ?color }}"

            if "generacion" in q:
                return f"SELECT ?generacion WHERE {{ <{pokemon}> local:generacion ?generacion }}"

            if "donde" in q or "localizacion" in q or "encontrar" in q or "capturar" in q:
                return f"SELECT ?localizacion WHERE {{ <{pokemon}> local:location ?localizacion }}"

            if "descripcion" in q or "pokedex" in q:
                return f"SELECT ?descripcion WHERE {{ <{pokemon}> local:descripcion ?descripcion }}"

        # --- Reglas sobre un movimiento concreto ---
        if move:
            if "potencia" in q or "dano" in q:
                return f"SELECT ?potencia WHERE {{ <{move}> local:potencia ?potencia }}"
            if "precision" in q:
                return f"SELECT ?precision WHERE {{ <{move}> local:precision ?precision }}"
            if "pp" in q or "usos" in q:
                return f"SELECT ?pp WHERE {{ <{move}> local:pp ?pp }}"
            if "clase" in q or "categoria" in q:
                return f"SELECT ?clase WHERE {{ <{move}> local:claseMovimiento ?clase }}"
            if "tipo" in q:
                return f"SELECT ?tipo WHERE {{ <{move}> local:tieneTipo ?tipo }}"

        # --- Reglas sobre un objeto concreto ---
        # En Wikidex, -1 indica que el objeto no se puede comprar (coste) o vender (precioVenta).
        if obj:
            if "venta" in q or "vender" in q:
                return (
                    'SELECT (IF(?precioVenta < 0, "No se puede vender", ?precioVenta) AS ?resultado) '
                    f"WHERE {{ <{obj}> local:precioVenta ?precioVenta }}"
                )
            if "cuesta" in q or "coste" in q or "precio" in q or "compra" in q:
                return (
                    'SELECT (IF(?coste < 0, "No se puede comprar", ?coste) AS ?resultado) '
                    f"WHERE {{ <{obj}> local:coste ?coste }}"
                )
            if "descripcion" in q or "sirve" in q or "hace" in q:
                return f"SELECT ?descripcion WHERE {{ <{obj}> local:descripcion ?descripcion }}"
            if "generacion" in q:
                return f"SELECT ?generacion WHERE {{ <{obj}> local:generacion ?generacion }}"

        # --- Reglas agregadas / globales ---
        if "legendario" in q:
            if "cuanto" in q:
                return "SELECT (COUNT(?p) AS ?total) WHERE { ?p a local:PokemonLegendario }"
            return (
                "SELECT ?pokemon WHERE { "
                "?p a local:PokemonLegendario ; rdfs:label ?pokemon } ORDER BY ?pokemon"
            )

        if ("mas pesado" in q or "mayor peso" in q) and "pokemon" in q:
            return (
                "SELECT ?pokemon ?peso WHERE { "
                "?p local:peso ?peso ; rdfs:label ?pokemon } "
                "ORDER BY DESC(?peso) LIMIT 5"
            )

        if ("mas alto" in q or "mayor altura" in q) and "pokemon" in q:
            return (
                "SELECT ?pokemon ?altura WHERE { "
                "?p local:altura ?altura ; rdfs:label ?pokemon } "
                "ORDER BY DESC(?altura) LIMIT 5"
            )

        if ("mas potente" in q or "mayor potencia" in q) and ("movimiento" in q or "ataque" in q):
            return (
                "SELECT ?movimiento ?potencia WHERE { "
                "?movimiento a local:MovimientoPokemon ; "
                "local:potencia ?potencia } ORDER BY DESC(?potencia) LIMIT 5"
            )

        if ("mas caro" in q or "mayor coste" in q or "mayor precio" in q) and "objeto" in q:
            return (
                "SELECT ?objeto ?coste WHERE { "
                "?o a local:Objeto ; rdfs:label ?objeto ; local:coste ?coste . "
                "FILTER(?coste > 0) } ORDER BY DESC(?coste) LIMIT 5"
            )

        if elem_type and "pokemon" in q:
            if "cuanto" in q:
                return (
                    "SELECT (COUNT(DISTINCT ?p) AS ?total) WHERE { "
                    "?p rdf:type/rdfs:subClassOf* local:PocketMonster ; "
                    f"local:tieneTipo <{elem_type}> }}"
                )
            return (
                "SELECT DISTINCT ?pokemon WHERE { "
                "?p rdf:type/rdfs:subClassOf* local:PocketMonster ; "
                f"local:tieneTipo <{elem_type}> ; rdfs:label ?pokemon }} "
                "ORDER BY ?pokemon"
            )

        if "objeto" in q or "pokeball" in q or "medicina" in q or "pocion" in q:
            obj_class = self._find_entity(q, self.object_class_index)
            if obj_class:
                if "cuanto" in q:
                    return (
                        "SELECT (COUNT(DISTINCT ?o) AS ?total) WHERE { "
                        f"?o rdf:type/rdfs:subClassOf* local:{obj_class} }}"
                    )
                return (
                    "SELECT DISTINCT ?objeto WHERE { "
                    f"?o rdf:type/rdfs:subClassOf* local:{obj_class} ; rdfs:label ?objeto }} "
                    "ORDER BY ?objeto"
                )

        return None
