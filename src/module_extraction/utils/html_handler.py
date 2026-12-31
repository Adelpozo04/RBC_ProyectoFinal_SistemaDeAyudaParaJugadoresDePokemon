from bs4 import BeautifulSoup
from bs4.element import Tag

class HtmlHandler():
    """
    Clase encargada del manejo de html mediante el uso de la libreria de BeautifulSoup
    """

    def get_elements_by_type(self, html: str, tag: str):
        """
        Metodo encargado de obtener un conjunto de elementos dado el tipo que tienen

        Parametros:
            - html: html de la web en formato texto, que sera parseado y sobre el que se buscaran los elementos
            - tag: tipo de elemento que queremos buscar

        Devuelve:
            Lista de Tags con los distintos elementos de ese tipo que se han encontrado
        """

        soup = BeautifulSoup(html, "html.parser")
        return soup.find_all(tag)

    def get_element_by_heading(self, html: str, tag: str, name: str):
        """
        Metodo encargado de obtener un elemento de un tipo concreto dado el cabezal que lo engloba

        Parametros:
            - html: html de la web en formato texto, que sera parseado y sobre el que se buscaran los elementos
            - tag: tipo de elemento que queremos buscar
            - name: nombre de la cabecera que contiene el elemento que buscamos

        Devuelve:
            Tag del primer elemento del tipo concreto que hemos encontrado en el cabezal especificado.

        **Nota** Puede ser ampliado para permitir la obtención todos los elementos del tipo concreto bajo dicho cabezal
        """

        soup = BeautifulSoup(html, "html.parser")

        #Revisamos si algun encabezado tiene como texto el nombre que se le ha pasado y devolvemos el primero 
        # que cumpla dicha condición
        heading = soup.find(
            lambda element: element.name in ["h1", "h2", "h3", "h4", "h5", "h6"]
            and element.get_text(strip=True).startswith(name)
        )

        #Si ninguno lo cumple devolvemos None
        if not heading:
            return None

        #Sacamos el nivel del encabezado, esto nos servira para la condición de parada al recorrerlo
        heading_level = int(heading.name[1])

        elements = heading.find_all_next()
        counter = 0

        #Que siga dentro de los elementos recorribles
        while (counter < len(elements) and 
               
                #Que el elemento no sea un cierre de cabecera superior
                (not ((elements[counter].name and elements[counter].name.startswith("h")) and 
                (elements[counter].name[1].isdigit() and int(elements[counter].name[1]) <= heading_level))) and 

                #Que aun no hayamos encontrado la estructura especifica del elemento que queremos
                elements[counter].name != tag):
            
            counter += 1

        if counter < len(elements) and elements[counter].name == tag:
            return elements[counter]
        else:
            return None

    def get_element_by_content(self, html: str, tag: str, content: str):
        """
        Metodo encargado de obtener un elemento de un tipo concreto dado un contenido dentro suyo o de sus elementos hijos

        Parametros:
            - html: html de la web en formato texto, que sera parseado y sobre el que se buscaran los elementos
            - tag: tipo de elemento que queremos buscar
            - content: contenido que debe aparecer dentro del elemento buscado o alguno de sus hijos

        Devuelve:
            Tag del primer elemento del tipo concreto que hemos encontrado con el contenido especificado.

        **Nota** Puede ser ampliado para permitir la obtención todos los elementos del tipo concreto bajo dicho cabezal
        """

        soup = BeautifulSoup(html, "html.parser")

        #El propio get_text del elemento hace la busqueda en todas las etiquetas que tenga dentro
        table = soup.find(
            lambda element: (
                element.name == tag
                and content in element.get_text(" ", strip=True)
            )
        )

        return table

