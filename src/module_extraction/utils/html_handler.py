from bs4 import BeautifulSoup
from bs4.element import Tag

class HtmlHandler():
    """
    Clase encargada del manejo de html mediante el uso de la libreria de BeautifulSoup
    """

    

    def get_element(self, html: str, tag: str):

        soup = BeautifulSoup(html, "html.parser")
        return soup.find_all(tag)

    def get_element(self, html: str, tag: str, name: str):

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

