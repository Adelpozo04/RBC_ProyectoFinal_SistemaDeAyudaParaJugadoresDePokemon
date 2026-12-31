import logging
import pandas as pd

from collections.abc import Sequence
from io import StringIO
from typing import TypeAlias, TypedDict

from bs4.element import Tag

PageDictionary: TypeAlias = dict[str, list[pd.DataFrame]]

LOGGER = logging.getLogger(__name__)

class DataFormatterDf():

    def format_data(self, data: list[tuple[Tag, str]]):
        """Parsea tablas y las agrupa por título, conservando títulos repetidos."""

        page_dictionary: PageDictionary = {}
        
        for index, data in enumerate(data):

            dataframe = self._create_dataframe_from_table(
                data[0], index
            )
            if dataframe is not None and not dataframe.empty:
                page_dictionary.setdefault(data[1], []).append(dataframe)

        return page_dictionary

    @staticmethod
    def _create_dataframe_from_table(table: Tag, index: int, title: str) -> pd.DataFrame:
        """Convierte una tabla en DataFrame y busca su encabezado HTML."""
        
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