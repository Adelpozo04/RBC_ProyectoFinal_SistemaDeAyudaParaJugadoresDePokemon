from abc import ABC, abstractmethod
from bs4.element import Tag

class DataFormatter(ABC):
    """Clase interfaz que declara los distintos metodos que todo formateador de datos html debe tener para la correcta llamada del
    manager"""

    @abstractmethod
    def format_data(self, data: list[tuple[Tag, str]]):
        pass