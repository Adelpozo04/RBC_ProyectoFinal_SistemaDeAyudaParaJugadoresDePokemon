from bs4 import BeautifulSoup

from data_processing import DataProcessing
from utils.data_processing_utils import DataProcessingUtils

class DataProcessingBase(DataProcessing):
    """ Clase encargada del procesamiento de un html para una pagina web en especifico, en este caso Wikidex

    Sus funciones principales son:
    - Conversión de datos según la estructura html en especifico
    - Separación de terminos mediante caracteres (?)
    - Delimitación de los datos y separaciones por nomenclatura de los mismos
    """
    data_processing_utils: DataProcessingUtils

    def __init__(self, element):
        self.element = element

    def process_data(self):

        labels = ("alt", "title")
        parsed_element = self.data_processing_utils.change_img_for_text(self.element, False, labels)

        types = ("sup", "i")
        parsed_element = self.data_processing_utils.delete_structure_elements(parsed_element, types)

        pass

