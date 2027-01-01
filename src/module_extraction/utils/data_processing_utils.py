import re
import unicodedata

from bs4 import BeautifulSoup
from bs4.element import Tag

class DataProcessingUtils():
    """ Clase con metodos de ayuda para el establecimiento de distintos patrones de datos para su procesado en especifico"""

    def change_img_for_text(structure: Tag, text_from_uris: bool, tags: list[str]) -> Tag | None:
        """Reemplaza imágenes de una tabla por su texto alternativo disponible."""
        structure_soup = BeautifulSoup(str(structure), "html.parser")

        for image in structure_soup.find_all("img"):

            text = None

            if text_from_uris:
                parent = image.find_parent("a")
                if parent:
                    for tag in tags:
                        text = parent.get(tag)

                        if text:
                            break

            if not text_from_uris or not text:
                for tag in tags:
                    text = image.get(tag)

                    if text:
                        break             

            if isinstance(text, str) and text:
                image.replace_with(text + ".")

        return structure_soup.find()

    #TODO, hacer las llamadas con 'sup' y con 'i'
    def delete_structure_elements(structure: Tag, types: list[str]):
        structure_soup = BeautifulSoup(str(structure), "html.parser")

        for type in types:
            for ref in structure_soup.find_all([type]):
                ref.decompose()

    def normalize_uri_name(name):
            name = str(name).strip().rstrip(".")
    
            name = unicodedata.normalize("NFKD", name)
            name = "".join(
                char for char in name
                if not unicodedata.combining(char)
            )
    
            name = re.sub(r"[^a-zA-Z0-9_]", "", name)
    
            return name.casefold()
    