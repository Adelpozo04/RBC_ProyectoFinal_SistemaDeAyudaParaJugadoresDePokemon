import logging
import pandas as pd

from collections.abc import Sequence
from io import StringIO
from typing import TypeAlias, TypedDict

from bs4.element import Tag

PageDictionary: TypeAlias = dict[str, list[pd.DataFrame]]

LOGGER = logging.getLogger(__name__)

class DataFormatterDf():

    def format_data(
        self, tables: Sequence[Tag], titles: Sequence[str]
    ) -> PageDictionary:
        """Parsea tablas y las agrupa por título, conservando títulos repetidos."""
        page_dictionary: PageDictionary = {}
        
        for index, table in enumerate(tables):

            dataframe, title = self._create_dataframe_and_title_from_table(
                table, index
            )
            if dataframe is not None and not dataframe.empty and title:
                page_dictionary.setdefault(title, []).append(dataframe)

        return page_dictionary

    @staticmethod
    def _create_dataframe_and_title_from_table(
        table: Tag, index: int
    ) -> tuple[pd.DataFrame | None, str | None]:
        """Convierte una tabla en DataFrame y busca su encabezado HTML."""
        try:
            dataframes = pd.read_html(
                StringIO(str(table)),
                flavor="lxml",
            )
            dataframe = dataframes[0]
        except (IndexError, ValueError) as error:
            LOGGER.warning("No se pudo procesar la tabla %d: %s", index, error)
            return None, None

        heading = html_info.find_previous(
            ["h1", "h2", "h3", "h4", "h5", "h6"]
        )
        if heading is not None:
            title = heading.get_text(" ", strip=True)
            title = title.replace(" [ editar código | editar ]", "")
        elif dataframe.astype(str).eq("Pronunciación").any().any() or dataframe.astype(str).eq("Compra:").any().any():
            title = "Ficha"
        else:
            title = f"Tabla {index}"

        return dataframe, title