from abc import ABC, abstractmethod

class DataProcessing(ABC):
    """Clase interfaz que declara los distintos metodos que todo procesador de datos html debe tener para la correcta llamada del
    manager"""

    @abstractmethod
    def process_data(self):
        pass

