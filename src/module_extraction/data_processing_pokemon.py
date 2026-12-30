from bs4 import BeautifulSoup

from data_processing import DataProcessing
from utils.data_processing_utils import DataProcessingUtils

class DataProcessingPokemon(DataProcessing):
    """ Clase encargada del procesamiento de un html para una pagina web en especifico, en este caso Wikidex

    Sus funciones principales son:
    - Conversión de datos según la estructura html en especifico
    - Separación de terminos mediante caracteres (?)
    - Delimitación de los datos y separaciones por nomenclatura de los mismos
    """

    def __init__(self, html):
        self.soup = BeautifulSoup(html, "html.parser")

    def process_data(self):
        pass

