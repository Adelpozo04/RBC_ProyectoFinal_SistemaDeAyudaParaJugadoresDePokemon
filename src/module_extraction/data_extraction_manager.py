from data_html_extractor import DataHtmlExtractor
from.utils.html_handler import HtmlHandler

class DataExtractionManager():
    """
    Ejecuta la pipeline personalizada segun el tipo de llamadas que quiera hacer el usuario. El Pipeline en concreto consiste en:

    Obtener la información html -> tomar distintos conjuntos de datos -> procesar cada conjunto de una forma concreta -> 
    -> formatear los conjuntos y devolverlos en un diccionario
    
    Es recomendable definir al menos un metodo por cada clase del juego cuyos datos deban poblarse.
    """

    data_extractor: DataHtmlExtractor
    html_handler: HtmlHandler

    def __init__(self):
        self.data_extractor = DataHtmlExtractor()
        self.html_handler = HtmlHandler()

    def getPokemonInfo(self, name, format):
        html = self.data_extractor.get_page_html("nombre")

        #Tomado de elementos especificos

        evolucion = self.html_handler.getElement(html, "table", "Evolución")
        #html_procesado_evolucion = procesado_tabla_tipoA(evolucion, config...)

        evolucion = self.html_handler.getElement(html, "table", "Tipos")
        #html_procesado_tipos = procesado_tabla_tipoA(evolucion, config...)

        evolucion = self.html_handler.getElement(html, "table", "Descripción Pokédex")
        #html_procesado_descripcion = procesado_tabla_tipoB(evolucion, config...)

        #dict_formatos = {}

        #dict_formatos.append(key, formateo_df.formatear(html_procesado_evolucion))
        #dict_formatos.append(key, formateo_df.formatear(html_procesado_tipos))
        #dict_formatos.append(key, formateo_df.formatear(html_procesado_descripcion))

        #return dict_formatos