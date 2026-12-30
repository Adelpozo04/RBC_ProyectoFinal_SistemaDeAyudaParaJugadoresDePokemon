from rdflib import Graph, Namespace
from rdflib.namespace import RDFS
from typing import List
import pandas as pd
import os
import utils.sbc_tools as sbc
from IPython.display import display

class CsvExporter():

    """Saca Distintos CSV según los datos que componen el grafo de conocimiento de pokemon"""
    
    graph: Graph

    def __init__(self, graph: Graph) -> None:
        """Inicializa el exportador con una ontología RDF ya cargada."""
        self.graph = graph

        print(f"Calculador inicializado con {len(self.graph)} triples")
        print("Usando consultas SPARQL sobre grafo local\n")

    def extract_data_to_csv(self, query: str, keys: list[str], name: str):
        """Extracción de los datos especificados en la query del grafo enviado
        
        Parametros:
            query: consulta en formato SPARQL de la que se extrae un objeto de busqueda en especifico
            keys: nombres de los distintos atributos que se extraen en la consulta, con el mismo orden que siguen en la consulta
            name: nombre del archivo csv
        """

        extraction = []
        for row in self.graph.query(query):

            dict_data = {}
            for i, key in enumerate(keys):
                dict_data[key] = row[i]

            print(dict_data)

            extraction.append(dict_data)

        df = pd.DataFrame(extraction)
        os.makedirs(sbc.data_path, exist_ok=True)
        file_path = os.path.join(sbc.data_path, name)

        df.to_csv(
            file_path,
            index=False,
            sep=",",
            encoding="utf-8"
        )

        print(f"Datos extendidos guardados en '{file_path}'")