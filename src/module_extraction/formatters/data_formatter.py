from abc import ABC, abstractmethod

class DataFormatter(ABC):
    """Clase interfaz que declara los distintos metodos que todo formateador de datos html debe tener para la correcta llamada del
    manager"""

    @abstractmethod
    def format_data(self):
        pass