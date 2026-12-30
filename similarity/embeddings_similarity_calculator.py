
import math
from typing import TypedDict
import numpy as np
import torch

from typing import List, Tuple, Dict
from rdflib import Graph, URIRef
from rdflib.query import ResultRow
from sklearn.metrics.pairwise import cosine_similarity

from pykeen.pipeline import pipeline
from pykeen.triples import TriplesFactory

class EmbeddingsSimilarityCalculator:
    """Calcula métricas de embeddings consultando un grafo RDF local.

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
        self._rdf_a_triples()

        print(f"Calculador inicializado con {len(self.graph)} triples")
        print("Usando consultas SPARQL sobre grafo local\n")

    def _rdf_a_triples(self):
        """
        Convierte un grafo RDF a formato de triples (en formato de texto) para PyKEEN
        Formato: (sujeto, predicado, objeto)
        """
        self.triples = []

        #Recogemos las tripletas del grafo que son sujeto, predicado y objeto (Poke ball, precio venta, 100)
        for s, p, o in self.graph:
            # Convertir URIs y literales a strings simplificados
            subj = str(s).split('#')[-1] if '#' in str(s) else str(s).split('/')[-1]
            pred = str(p).split('#')[-1] if '#' in str(p) else str(p).split('/')[-1]
            obj = str(o).split('#')[-1] if '#' in str(o) else str(o).split('/')[-1]
            
            # Filtrar literales de nombres (opcional, para simplificar)
            if not obj.startswith('"'):
                self.triples.append((subj, pred, obj))
        

    def entrenar_transX(self, 
                        embedding_dim: int = 50, 
                        num_epochs: int = 100,
                        batch_size: int = 32,
                        modelo: str = "TransE"):
        """
        Entrena un modelo de embeddings sobre el grafo de conocimiento.
        
        Parámetros:
        - embedding_dim: dimensión de los vectores de embedding
        - num_epochs: número de épocas de entrenamiento
        - batch_size: tamaño de los paquetes para aplicar mini batch
        - modelo: nombre del modelo de PyKEEN, por ejemplo TransE, TransD o TransH
        """
        print("=" * 70)
        print(f"ENTRENANDO MODELO {modelo}")
        print("=" * 70)
        
        # Crear TriplesFactory desde la lista de triples.
        # Basicamente transforma las tripletas que nos hemos declarado en
        # un formato interpretable por el modelo, preparando entidades y relaciones para el entrenamiento
        tf = TriplesFactory.from_labeled_triples(
            np.array(self.triples, dtype=str),
            create_inverse_triples=True  # Añade triples inversos (mejora resultados)
        )
        
        print(f"\nEstadísticas del grafo:")
        print(f"  - Número de entidades: {tf.num_entities}")
        print(f"  - Número de relaciones: {tf.num_relations}")
        print(f"  - Número de triples: {tf.num_triples}")
        
        model_kwargs = {'embedding_dim': embedding_dim}
        if modelo.lower() in ('transe', 'transh'):
            model_kwargs['scoring_fct_norm'] = 2

        # Configurar y entrenar el pipeline
        # IMPORTANTE, result no es el modelo, es toda la información del entrenamiento,
        # incluido el modelo, por lo que para acceder a el hay que hacer .model
        self.result = pipeline(
            model=modelo,
            training=tf,
            testing=tf,  # En aplicación real, separar train/test

            #Parametros del modelo
            model_kwargs=model_kwargs,

            optimizer='Adam',
            optimizer_kwargs={
                'lr': 0.01
            },

            #Parametros de entrenamiento
            training_kwargs={
                'num_epochs': num_epochs,
                'batch_size': batch_size
            },

            random_seed=42,
            device='cpu'
        )
        
        print(f"\n✓ Modelo entrenado exitosamente")
        print(f"  - Loss final: {self.result.losses[-1]:.4f}")

    def _obtener_embedding_entidad(self, entity_name: str, entity_to_id: Dict) -> np.ndarray:
        """
        Obtiene el vector embedding de una entidad

        - entity_name: nombre de la entidad cuyo embedding queremos recuperar
        - entity_to_id: diccionario que relaciona cada nombre de entidad con un valor numerico

        Devuelve:
        array del embedding
        """
        if entity_name not in entity_to_id:
            raise ValueError(f"Entidad '{entity_name}' no encontrada en el grafo")
        
        entity_id = entity_to_id[entity_name]
        embedding = self.result.model.entity_representations[0](
            torch.tensor([entity_id])
        ).detach().numpy()[0]
        
        return embedding

    def calcular_similitudes_objetos(
        self, objetos: List[str], etiquetas: List[str] | None = None
    ):
        """
        Calcula la matriz de similitud entre objetos usando los embeddings entrenados

        - objetos: lista con el nombre de cada uno de los objetos
        - etiquetas: nombres que se muestran en la matriz, en el mismo orden
        """

        if etiquetas is None:
            etiquetas = objetos
        if len(etiquetas) != len(objetos):
            raise ValueError("Debe haber una etiqueta por cada objeto")

        if not hasattr(self, "result"):
            
            print("Primero tienes que ejecutar el entrenamiento del modelo que desees usar")

            return

        
        # Sacamos un diccionario que relaciona cada entidad a un id numerico,
        # esto se hace porque PyKEEN no trabaja directamente
        # con los nombres en las operaciones matematicas 
        entity_to_id = self.result.training.entity_to_id
        
        print("\n" + "=" * 70)
        print(f"CÁLCULO DE SIMILITUDES CON EMBEDDINGS {type(self.result.model).__name__}")
        print("=" * 70)
        
        # Obtener embeddings de todos los objetos
        embeddings = []
        objetos_validos = [] #Nombre de los objetos cuyo embedding se a podido recuperar

        #Recuperamos cada embedding de cada uno de los objetos
        for objeto, etiqueta in zip(objetos, etiquetas):
            try:
                emb = self._obtener_embedding_entidad(objeto, entity_to_id)
                embeddings.append(emb)
                objetos_validos.append(etiqueta)
            except ValueError as e:
                print(f"⚠ {e}")
        
        embeddings = np.array(embeddings)
        
        # Calcular matriz de similitud coseno
        sim_matrix = cosine_similarity(embeddings)
        
        # Mostrar resultados
        print(f"\nMatriz de similitud (coseno) entre {len(objetos_validos)} objetos:\n")
        col_width = max(12, *(len(nombre) + 2 for nombre in objetos_validos))
        print(f"{'':{col_width}}", end='')
        for p in objetos_validos:
            print(f"{p:{col_width}}", end='')
        print()
        
        for i, p1 in enumerate(objetos_validos):
            print(f"{p1:{col_width}}", end='')
            for j, p2 in enumerate(objetos_validos):
                print(f"{sim_matrix[i][j]:{col_width}.4f}", end='')
            print()
        
        return sim_matrix, objetos_validos, embeddings

    def encontrar_objetos_similares(self, objeto_query: str, top_k: int = 3):
        """
        Encuentra los k objetos más similares a un objeto dado

        - objeto_query: nombre del objeto que queremos buscar sus similares
        - top_k: cuantos objetos similares queremos encontrar

        """
        if not hasattr(self, "result"):
            
            print("Primero tienes que ejecutar el entrenamiento del modelo que desees usar")
            return

        model = self.result.model
        entity_to_id = self.result.training.entity_to_id
        id_to_entity = {v: k for k, v in entity_to_id.items()}
        
        # Obtener todas los objetos del grafo
        todos_objetos = [ent for ent in entity_to_id.keys() 
                        if ent not in []] #Esto es para declarar exclusiones de nuestro grafo, por si hay elementos que no 
                                            #queremos que se consideren similares
        
        # Obtener embedding de la película query
        try:
            query_emb = self._obtener_embedding_entidad(objeto_query, entity_to_id)
        except ValueError as e:
            print(f"Error: {e}")
            return
        
        # Calcular similitud con todos los objetos
        similitudes = []
        for objeto in todos_objetos:
            if objeto != objeto_query:
                try:
                    emb = self._obtener_embedding_entidad(objeto, entity_to_id)
                    sim = cosine_similarity([query_emb], [emb])[0][0]
                    similitudes.append((objeto, sim))
                except:
                    pass
        
        # Ordenar por similitud
        similitudes.sort(key=lambda x: x[1], reverse=True)
        
        print(f"\n{'=' * 70}")
        print(f"Top {top_k} películas similares a '{objeto_query}':")
        print(f"{'=' * 70}")
        for i, (objeto, sim) in enumerate(similitudes[:top_k], 1):
            print(f"{i}. {objeto:20} (similitud: {sim:.4f})")
