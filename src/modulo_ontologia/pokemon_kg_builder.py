"""Construye la ontología Pokémon descrita en las celdas 7-50 del notebook."""

from collections.abc import Sequence

from rdflib import Namespace, OWL, URIRef, XSD

from graph.rdf_graph_handler import RDFGraphHandler


class PokemonKGBuilder:
    """Orquesta la creación de namespaces, ontología, clases y propiedades Pokémon.

    """

# region Atributos de clase y constructor

    graph_handler: RDFGraphHandler
    LOCAL: Namespace
    POK: Namespace
    MIPOK: Namespace
    BULB: Namespace
    WD: Namespace
    SCHEMA: Namespace
    FOAF: Namespace

    def __init__(self, graph_handler: RDFGraphHandler | None = None) -> None:
        """Crea el builder, usando el handler recibido o uno nuevo."""
        self.graph_handler = (
            graph_handler if graph_handler is not None else RDFGraphHandler()
        )

        # Namespaces y URIs equivalentes a los definidos en el notebook.
        self.LOCAL = Namespace("http://example.org/my-ontology-pokemon/")
        self.POK = Namespace("https://pokemonkg.org/ontology#")
        self.MIPOK = Namespace("https://w3id.org/doisr/pokemon#")
        self.BULB = Namespace("http://example.org/pokemon/")
        self.WD = Namespace("http://www.wikidata.org/entity/")
        self.SCHEMA = Namespace("https://schema.org/")
        self.FOAF = Namespace("http://xmlns.com/foaf/0.1/")

# endregion


    def BuildFullGraph(self) -> RDFGraphHandler:
        """Construye el esquema completo y devuelve el handler con sus snapshots.

        La operación agrega las declaraciones al handler actual. Las tripletas
        RDF idénticas no se duplican; los snapshots con nombres conocidos se
        reemplazan para reflejar el estado de cada etapa de esta construcción.
        """
        self._bind_prefixes()
        self._import_ontologies()
        self._declare_ontology()
        self.graph_handler.makeSnapshot("ontology-declared")

        self._add_classes()
        self.graph_handler.makeSnapshot("classes-defined")

        self._add_properties()
        self.graph_handler.makeSnapshot("properties-defined")

        return self.graph_handler

# region Metodos de construccion del grafo

    def _bind_prefixes(self) -> None:
        """Registra los prefijos locales, externos y estándar usados por el esquema."""
        self.graph_handler.BindPrefixs(
            [
                ("local", self.LOCAL),
                ("pok", self.POK),
                ("mipok", self.MIPOK),
                ("bulb", self.BULB),
                ("wd", self.WD),
                ("schema", self.SCHEMA),
                ("foaf", self.FOAF),
                ("owl", OWL),
                ("rdfs", URIRef("http://www.w3.org/2000/01/rdf-schema#")),
                ("xsd", XSD),
            ]
        )

    def _import_ontologies(self) -> None:
        """Declara las ontologías externas integradas por la ontología local."""
        self.graph_handler.ImportOntologies(
            [self.POK[""], self.MIPOK[""], self.BULB[""]],
            ontology_uri=self.LOCAL[""],
        )

    def _declare_ontology(self) -> None:
        """Declara y describe la ontología Pokémon local."""
        self.graph_handler.DeclareOntology(
            self.LOCAL[""],
            "Ontología de Pokemon Unificada",
            (
                "Integración de PokemonOntology, "
                "MiguelPokemonOntology y BulbapediaOntology"
            ),
        )

    def _add_classes(self) -> None:
        """Agrega las clases principales, sus equivalencias y subclases."""
        self.graph_handler.AddClass(
            self.LOCAL.PocketMonster, "Monstruo de bolsillo"
        )
        for external_class in (
            self.POK["Pokémon"],
            self.MIPOK.Pokemon,
            self.BULB.Pokemon,
        ):
            self.graph_handler.EquivalentClass(
                self.LOCAL.PocketMonster, external_class
            )

        self._add_subclasses(
            self.LOCAL.PocketMonster,
            [
                (
                    "PokemonLegendario",
                    "Pokemon de gran poder que solo se puede capturar una vez por partida",
                    self.MIPOK.LegendaryPokemon,
                )
            ],
        )

        self.graph_handler.AddClass(
            self.LOCAL.Objeto, "Objeto"
        )
        self.graph_handler.EquivalentClass(self.LOCAL.Objeto, self.POK.Item)
        self._add_object_hierarchy()

        self.graph_handler.AddClass(
            self.LOCAL.MovimientoPokemon,
            "Distintos ataques y acciones que puede hacer un pokemon",
        )
        for external_class in (self.POK.Move, self.MIPOK.Move):
            self.graph_handler.EquivalentClass(
                self.LOCAL.MovimientoPokemon, external_class
            )

        self.graph_handler.AddClass(
            self.LOCAL.TipoElemental,
            "Los tipos elementales que pueden tener pokemon o movimientos",
        )
        for external_class in (
            self.POK.type,
            self.MIPOK.pokemonType,
            self.BULB.type,
        ):
            self.graph_handler.EquivalentClass(
                self.LOCAL.TipoElemental, external_class
            )

    def _add_object_hierarchy(self) -> None:
        """Agrega la jerarquía de objetos respetando sus niveles."""
        hierarchy: Sequence[tuple[str, str, str]] = (
            ("Consumible", "Consumible", "Objeto"),
            ("Comun_Consumible", "Común", "Consumible"),
            ("EnCombate", "En combate", "Comun_Consumible"),
            ("Pokeball", "Pokeball", "EnCombate"),
            ("PokeballBasicas", "Básicas", "Pokeball"),
            ("PokeballEspeciales", "Especiales", "Pokeball"),
            ("Bonguris", "Bonguris", "PokeballEspeciales"),
            ("PokeballUnicas", "Únicas", "Pokeball"),
            ("Aumentos", "Aumentos", "EnCombate"),
            ("Ambos", "Ambos", "Comun_Consumible"),
            ("Medicina", "Medicina", "Ambos"),
            ("Recuperacion", "Recuperacion", "Medicina"),
            ("PS", "PS", "Recuperacion"),
            ("PP_Recuperacion", "PP", "Recuperacion"),
            ("Estados", "Estados", "Medicina"),
            ("Revivir", "Revivir", "Medicina"),
            ("FueraDeCombate", "Fuera de combate", "Comun_Consumible"),
            ("Repelente", "Repelente", "FueraDeCombate"),
            ("Cartas", "Cartas", "FueraDeCombate"),
            ("Mejoras", "Mejoras", "FueraDeCombate"),
            ("Estadisticas", "Estadísticas", "Mejoras"),
            ("PP_Mejoras", "PP", "Mejoras"),
            ("Nivel", "Nivel", "Mejoras"),
            ("Clave_Consumible", "Clave", "Consumible"),
            ("NoConsumible", "No consumible", "Objeto"),
            ("Comun_NoConsumible", "Común", "NoConsumible"),
            ("Clave_NoConsumible", "Clave", "NoConsumible"),
        )

        for local_name, label, parent_local_name in hierarchy:
            self.graph_handler.AddSubClass(
                self.LOCAL[local_name],
                self.LOCAL[parent_local_name],
                label,
            )

    def _add_subclasses(
        self,
        parent_uri: URIRef,
        subclasses: Sequence[tuple[str, str, URIRef | None]],
    ) -> None:
        """Agrega subclases y sus equivalencias externas cuando están definidas."""
        for local_name, label, external_class in subclasses:
            subclass_uri = self.LOCAL[local_name]
            self.graph_handler.AddSubClass(subclass_uri, parent_uri, label)
            if external_class is not None:
                self.graph_handler.EquivalentClass(
                    subclass_uri, external_class
                )

    def _add_properties(self) -> None:
        """Agrega propiedades de objeto y de datos descritas en el notebook."""

        #Pokemon
        #-----------------------------------
        self._add_property(
            self.LOCAL.preevolucion,
            "Fase evolutiva anterior",
            OWL.ObjectProperty,
            domain=self.LOCAL.PocketMonster,
            range=self.LOCAL.PocketMonster,
            equivalent_to=(
                self.POK.evolvesFrom,
                self.MIPOK.evolvesFrom,
                self.BULB.evolvesFrom,
            ),
        )
        self._add_property(
            self.LOCAL.evolucion,
            "Fase evolutiva siguiente",
            OWL.ObjectProperty,
            domain=self.LOCAL.PocketMonster,
            range=self.LOCAL.PocketMonster,
            equivalent_to=(
                self.POK.evolvesTo,
                self.MIPOK.evolvesInto,
            ),
        )
        self._add_property(
            self.LOCAL.puedeAprenderMovimiento,
            "puede aprender ese movimiento",
            OWL.ObjectProperty,
            domain=self.LOCAL.PocketMonster,
            range=self.LOCAL.MovimientoPokemon,
            equivalent_to=(self.POK.learnsMove, self.MIPOK.learnsMove),
        )
        self._add_property(
            self.LOCAL.creador,
            "Referencia URI al creador del pokemon",
            OWL.ObjectProperty,
            domain=self.LOCAL.PocketMonster,
        )
        self._add_property(
            self.LOCAL.pokedexNumber,
            "Numero de pokedex nacional del pokémon",
            OWL.DatatypeProperty,
            domain=self.LOCAL.PocketMonster,
            range=XSD.integer,
            equivalent_to=(self.MIPOK.pokedexNumber, self.BULB.identifier),
        )
        self._add_property(
            self.LOCAL.peso,
            "Peso en kilogramos del pokemon",
            OWL.DatatypeProperty,
            domain=self.LOCAL.PocketMonster,
            range=XSD.float,
            equivalent_to=(self.BULB.weight,)
        )
        self._add_property(
            self.LOCAL.altura,
            "Altura en metros del pokemon",
            OWL.DatatypeProperty,
            domain=self.LOCAL.PocketMonster,
            range=XSD.float,
            equivalent_to=(self.BULB.height,)
        )
        self._add_property(
            self.LOCAL.color,
            "Color del pokemon segun se registra en la pokedex",
            OWL.DatatypeProperty,
            domain=self.LOCAL.PocketMonster,
            range=XSD.string
        )

        #Movimientos
        #----------------------------------------
        self._add_property(
            self.LOCAL.claseMovimiento,
            "La clase a la que pertenece el movimiento pokemon, pudiendo ser fisica especial o de estado",
            OWL.DatatypeProperty,
            domain=self.LOCAL.MovimientoPokemon,
            range=XSD.string
        )
        self._add_property(
            self.LOCAL.potencia,
            "Daño base de un movimiento pokémon",
            OWL.DatatypeProperty,
            domain=self.LOCAL.MovimientoPokemon,
            range=XSD.integer
        )
        self._add_property(
            self.LOCAL.precision,
            "Probabilidad de que el movimiento impacte exitosamente",
            OWL.DatatypeProperty,
            domain=self.LOCAL.MovimientoPokemon,
            range=XSD.integer
        )
        self._add_property(
            self.LOCAL.pp,
            "Cuantas veces se puede usar el movimiento antes de curar",
            OWL.DatatypeProperty,
            domain=self.LOCAL.MovimientoPokemon,
            range=XSD.integer
        )

        #Objetos
        #----------------------------------------
        self._add_property(
            self.LOCAL.coste,
            "Precio de compra de los objetos",
            OWL.DatatypeProperty,
            domain=self.LOCAL.Objeto,
            range=XSD.integer,
        )
        
        self._add_property(
            self.LOCAL.precioVenta,
            "Precio de venta del objeto",
            OWL.DatatypeProperty,
            domain=self.LOCAL.Objeto,
            range=XSD.integer,
        )

        #Mezcla
        #--------------------------------
        self._add_property(
            self.LOCAL.generacion,
            "Generación en la que se introdujo el Pokémon o el objeto",
            OWL.DatatypeProperty,
            domain=(self.LOCAL.PocketMonster, self.LOCAL.Objeto),
            range=XSD.integer,
            equivalent_to=(self.BULB.introductedInGeneration,),
        )
        self._add_property(
            self.LOCAL.descripcion,
            "Descripción de la pokedex del Pokémon u descripción del objeto",
            OWL.DatatypeProperty,
            domain=(self.LOCAL.Objeto, self.LOCAL.PocketMonster),
            range=XSD.string,
        )
        self._add_property(
            self.LOCAL.location,
            "Localización del Pokémon u descripción del objeto",
            OWL.DatatypeProperty,
            domain=(self.LOCAL.Objeto, self.LOCAL.PocketMonster),
            range=XSD.string,
        )
        self._add_property(
            self.LOCAL.tieneTipo,
            "Tiene ese tipo elemental",
            OWL.ObjectProperty,
            domain=(self.LOCAL.PocketMonster, self.LOCAL.MovimientoPokemon),
            range=self.LOCAL.TipoElemental,
            equivalent_to=(self.POK.hasType, self.MIPOK.hasType),
        )
        

    def _add_property(
        self,
        property_uri: URIRef,
        label: str,
        property_type: URIRef,
        domain: URIRef | Sequence[URIRef] | None = None,
        range: URIRef | Sequence[URIRef] | None = None,
        equivalent_to: Sequence[URIRef] = (),
    ) -> None:
        """Centraliza la declaración de una propiedad y sus equivalencias."""
        self.graph_handler.AddProperty(
            property_uri,
            label,
            property_type,
            domain=domain,
            range=range,
        )
        for external_property in equivalent_to:
            self.graph_handler.EquivalentProperty(
                property_uri, external_property
            )

# endregion
