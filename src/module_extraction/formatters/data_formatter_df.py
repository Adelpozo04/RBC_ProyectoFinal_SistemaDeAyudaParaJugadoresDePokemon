import logging
import pandas as pd

from collections.abc import Sequence
from io import StringIO
from typing import TypeAlias, TypedDict
from bs4.element import Tag

from data_formatter import DataFormatter

PageDictionary: TypeAlias = dict[str, list[pd.DataFrame]]

LOGGER = logging.getLogger(__name__)

class DataFormatterDf(DataFormatter):
    """
    Clase que se encarga de formatear la informacion recibida de un elemento concreta de html para convertirla en un Dataframe.

    Actualmente solo esta configurada para su funcionamiento para tablas. En caso de pasar otra estructura dicha entrada del 
    diccionario no se agregara.
    """

    def format_data(self, data: list[tuple[Tag, str]]):
        """
        Metodo encargado de formatear un conjunto de elementos y titulos a un diccionario compuesto por el titulo como key y los 
        datos del elemento en formato de dataframe como value

        Parametros:
            - data: lista de elementos y titulos que engloban su informacion en formato de tupla

        Devuelve:
        Diccionario cuyas keys son los titulos que se haya establecido al elemento y cuyo values son los elementos formateados a
        dataframes
        
        """

        page_dictionary: PageDictionary = {}
        
        for index, data in enumerate(data):

            if data[0].name == "table":
                dataframe = self._create_dataframe_from_table(
                    data[0], index
                )
            else:
                dataframe = None

            if dataframe is not None and not dataframe.empty:
                page_dictionary.setdefault(data[1], []).append(dataframe)

        return page_dictionary

    @staticmethod
    def _create_dataframe_from_table(table: Tag, index: int, title: str) -> pd.DataFrame:
        """
        Metodo enfocado en convertir una tabla y su informacion en un dataframe valido
        
        Parametros:
            - table: tabla que deseamos convertir
            - index: numero de la tabla en la lista de tuplas, usado para los mensajes de error
            - title: titulo de la tabla, usado para mensajes de error

        Devuelve:
        Dataframe con la informacion de la tabla
        """

        try:
            dataframes = pd.read_html(
                StringIO(str(table)),
                flavor="lxml",
            )
            dataframe = dataframes[0]
        except (IndexError, ValueError) as error:
            LOGGER.warning("No se pudo procesar la tabla %d con nombre %s: %s", index, title, error)
            return None

        return dataframe