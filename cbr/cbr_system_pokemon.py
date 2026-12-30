from rdflib import Graph, Namespace
from rdflib.namespace import RDFS
import cbrkit
from cbrkit.sim.embed import sentence_transformers, build, cosine
from typing import List
import pandas as pd
import os
import utils.sbc_tools as sbc
from similarity.embeddings_similarity_calculator import EmbeddingsSimilarityCalculator

class embeddings_similarity_function:
    """Clase enfocada en la comparación de elementos mediante el uso de similitud por embeddings"""

    def __init__(self, graph):
        self.calculator = EmbeddingsSimilarityCalculator(graph)
        self.calculator.entrenar_transX()
    
    def __call__(self, x: str, y: str, **kwargs) -> float:
        """Devuelve la similitud entre dos elementos del grafo mediante el uso de embeddings"""
        if x == y:
            return 1.0
        
        entidades_seleccionadas = [x, y]

        sim_matrix, objetos_validos, embeddings = self.calculator.calcular_similitudes_objetos(
            entidades_seleccionadas, etiquetas=[x, y]
        )

        if len(objetos_validos) < 2:
            return 0.0

        return float(sim_matrix[0][1])

class sentence_similarity_function():

    def __init__(self):
            self.sentence_similarity = cbrkit.sim.embed.build(
                cbrkit.sim.embed.sentence_transformers(
                    model="paraphrase-multilingual-MiniLM-L12-v2"
                ),
                cbrkit.sim.embed.cosine()
            )
        
    def __call__(self, x, y, **kwargs) -> float:
        
        return float(self.sentence_similarity([(x, y)])[0])

class CbrSystemPokemon():
    """Clase enfocada en el manejo de las consultas CBR sobre los elementos de los pokemon presentes en el grafo de conocimiento"""

    graph: Graph

    def __init__(self, graph):
        """Inicialización de la clase donde se carga el csv con los pokemons del grafo y que se convierte en una base de casos 
        sobre la que iterar y obtener la información necesaria.
        
        """
        self.graph = graph

        file_path = os.path.join(sbc.data_path, "pokemons.csv")
        df = pd.read_csv(file_path)

        self.casebase = {row['Pokémon']: row.to_dict() for _, row in df.iterrows()}
        print(f"✓ Casebase creada con {len(self.casebase)} casos")

        self._create_similarity_function()
        print(f"✓ Funcion de similaridad creada")

    def _get_optional_value(self, case, attribute):
        """Metodo que devuelve None en caso de que uno de los atributos no tenga valor"""
        return case.get(attribute)

    def _create_similarity_function(self):
        """Creamos una funcion de similaridad sobre las distintas propiedades que componen a un pokemon"""

        transE_similarity = embeddings_similarity_function(self.graph)

        # Definimos una función de similitud para la base de casos de coches
        self.simFunction = cbrkit.sim.attribute_value(
            attributes={
                # Para el año usamos una función de similitud lineal
                # (entre un mínimo y un máximo, de acuerdo a los datos de la base de casos)
                "Preevolucion": transE_similarity,
                "Evolucion": transE_similarity,
                "Peso": cbrkit.sim.numbers.linear(max=100),
                "Altura": cbrkit.sim.numbers.linear(max=10),
                "Color": cbrkit.sim.generic.equality(),
                "Generación": cbrkit.sim.numbers.linear(max=4),
                "Localización": sentence_similarity_function(),
                "Descripción": sentence_similarity_function(),
                "Movimientos": cbrkit.sim.collections.jaccard(),
                "Tipos": cbrkit.sim.collections.jaccard()
            },
            value_getter=self._get_optional_value,
            default=0, #Sustituye los valores None por 0
            # Como medida de similitud global utilizamos la media y establecemos unos pesos concretos 
            aggregator=cbrkit.sim.aggregator(pooling="mean", pooling_weights={
                "Preevolucion": 0.01, 
                "Evolucion": 0.01,
                "Peso": 0.1,
                "Altura": 0.1,
                "Color": 0.03,
                "Generación": 0.1,
                "Localización": 0.05,
                "Descripción": 0.15,
                "Movimientos": 0.15,
                "Tipos": 0.30
            }),
        )

    def ask_query(self, query, limit = 10):
        """Metodo encargado de manejar las distintas queries de los usuarios al sistema CBR, el cual devolvera un resultado con los 
        elementos destacados
        """

        # Creamos el retriever
        retriever = cbrkit.retrieval.dropout(
            cbrkit.retrieval.build(self.simFunction), # A retriever
            limit=limit,
        )

        # Ejecutamos la consulta
        result = cbrkit.retrieval.apply_query(self.casebase, query, retriever)

        # Revisamos los valores de similitud
        result.similarities

        return result

    def check_result(self, result, index = 0):
        """Metodo encargado de mostrar un elemento aislado de los resultados de una query enviada"""
    
        print(self.casebase[result.ranking[index]])
