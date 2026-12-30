# Sistema de ayuda para jugadores de Pokémon

## Dominio de Videojuegos

#### Adrián del Pozo Hernández
#### Samuel García Bazán

# Descripción del problema
Actualmente hay una gran cantidad de videojuegos y sagas las cuales a medida que han obtenido nuevas actualizaciones o lanzamientos su complejidad ha aumentado significativamente. Un ejemplo es la saga de pokemon que ha pasado de 151 monstruos de bolsillo a más de 1000, muchos de ellos con mecánicas únicas.

Para solventar el desconocimiento y confusión que sufren jugadores novatos buscamos crear un asistente, enriquecido con ontologías de la saga y rellenado bajo distintas páginas webs enfocadas y gestionadas por los propios fans, que sea capaz de ayudar a jugadores novatos a lo largo de la aventura.

Alguna de las funcionalidades que incorpora nuestro asistente son descripción de pokémons y de objetos, localización de objetos clave para el progreso de la aventura, búsqueda de pokémons similares a distintos niveles (tipos, estadísticas, obtención) entre otras cosas.

# Fuentes de conocimiento/datos analizados
## Fuentes utilizadas
### Bulbapedia Ontology
Ontología de pokemon la cual se basa principalmente en la estructura de fichas técnicas que sigue la web de Bulbapedia, donde un pokemon esta descrito con múltiples propiedades. De esta forma la ontología solo define una clase llamada pokemon con varias propiedades en ella.

Esta ontología no tiene casi entidades ya creadas, por lo que se trata de una fuente de conocimiento de **vocabulario**.

En cuanto a su relación con otras ontologías, si bien comparte conceptos con el resto de las ontologías de pokemon esta hace uso de propiedades de datos en todas ellas, mientras que las demás usan las propiedades como medio de relación con otras entidades. Por ejemplo, bulbapedia tiene una propiedad string de tipo, mientras que las otras tienen la propiedad de tieneTipo y lo relaciona a la entidad que representa al tipo.

### Pokemon Ontology
Ontología de pokémon que implementa los elementos principales de la franquicia y cuyas propiedades son principalmente de relación entre entidades lo que permite establecer navegación entre los principales nodos del grafo.

Esta ontología no está casi poblada lo que la convierte en una fuente de conocimiento de **vocabulario** en lugar de instancias.

Esta ontología presenta una gran cantidad de entidades definidas a diferencia del resto de ontologías aunque con una menor cantidad de propiedades, centrando de hecho la mayoría en propiedades de objetos. También presenta subclases que no se ven en otras ontologías y más relacionadas al apartado de objetos.

### Pokémon Ontology by Miguel
Ontología de Pokémon muy parecida a la Pokemon Ontology, realizada como trabajo reciente de un estudiante de otra universidad. Si bien esta ontología está menos poblada, incluye propiedades de objeto, subtipos y entidades que no aparecen en la otra.

Tal como pasaba antes esta ontología está muy poco poblada, solo con algunos pocos ejemplos lo que la convierte en una fuente de conocimiento de **vocabulario**.

En cuanto a su relación, el trato que sigue a las entidades es como el de la pokemon Ontology, presentando múltiples de propiedades de objetos y propiedades de datos que no aparecían en otras, aunque con un número más reducido de entidades.

### Wikidex
Wikidex es la principal página de información que existe de pokémon. Esta web esta creada por los fans y se mantiene actualizada a los últimos lanzamientos y noticias de la franquicia.

Esta página hace uso de uris y tablas para mostrar la información, pero no tienen ninguna ontologia o grafo de conocimiento que permita extraer la información de forma estructurada. Unido a esto, su información sigue el formato de html. Cada página de la web se puede obtener mediante una petición especifica y en ella hay múltiples tablas que engloban la información de cada encabezado de esta.

En nuestro caso vamos a utilizar esta página como nuestra principal fuente de conocimiento de instancias, lo que supone un gran reto al tener que pasar del formato html que la api de la página devuelve, a el formato de nuestro grafo de conocimiento. Para ello hace falta detectar los distintos elementos, aislarlos, procesarlos para que sigan las reglas estipuladas y formatearlos a un tipo de dato fácilmente navegable y que nos permita extraer la información cómodamente en el momento del poblado inicial.

Su relación respecto a las ontologías es mínima, ya que no mantiene ningún formato común con ellas, sino que simplemente habla sobre el mismo tema que las otras. Por tanto, relacionar las clases y propiedades de las anteriores ontologías a la información de la página no es un trabajo banal

## Conexión y reutilización de las ontologías
Una vez vistas las ontologías y fuentes de información es necesario aclarar que se va a usar de cada una y que se va a descartar. La idea del proyecto gira alrededor del poblado inicial mediante una web/wiki. Por lo tanto, el uso de ontologías externas no sería necesario.

No obstante, tal como hemos visto en clase la ventaja de hacer uso de estas especificaciones es mantener un lenguaje estándar que puedan compartir múltiples ontologías para que la información que aparece en una sea fácilmente traspasada a la otra. Bajo esta premisa en nuestro caso vamos a crear una ontología propia, pero a su vez vamos a hacerla equivalente a la estructura que siguen las ontologías de Pokemon mencionadas. 

La única que se queda más atrás es la de Bulbapedia, cuyo diseño mediante propiedades de datos al completa resta muchas ventajas al uso de un grafo de conocimiento, por tanto, esta será solo usada como referencia cuando se necesiten declarar propiedades de datos de pokémons. 

Este mapeado se hará de forma manual, aunque mediante estructuras que abstraigan y automaticen las llamadas a la construcción del grafo de conocimiento.

# Justificación del enfoque basado en conocimiento
## Que aportan las ontologías frente a los datos
La razón de porque hacemos uso de ontologías y grafos de conocimientos para solucionar este problema se puede dividir en varios puntos importantes que demuestran las ventajas de esta arquitectura.

### Abstracción
Al hacer uso de ontologías podemos representar varios individuos bajo unas mismas definiciones y propiedades, lo que no solo nos permite relacionarlos sino que también nos permite compartir el trato que le aportamos a estos individuos.

De esta forma cualquier consulta o dato que queramos obtener de los mismos se podrán hacer mediante llamadas comunes al propio grafo, sin necesidad de especificar por cada uno de ellos. Incluso se puede dar lugar a unas navegaciones entre distintos términos que guarden relación, lo que amplia la forma en la que se obtiene esa información, cosa que no sería posible o implicaría arquitecturas muy complejas y especializadas para cada entidad con la que se pueble el grafo.

### Relación y Estructura coherente
El uso de ontologías nos permite representar la información de manera coherente y estructurada, de forma que las entidades comunes se relacionen y compartan propiedades al mismo tiempo que se relacionan a otras. 

Estas relaciones entre entidades y propiedades se expresan de forma más natural en un modelo basado en grafos de conocimiento que en un modelo basado en datos tabulares, por lo que constituye un enfoque bastante más intuitivo y manejable. Además, algunas de las consultas que vamos a manejar, implican navegar ampliamente por distintas relaciones en el grafo, cosa que con datos tabulares sería más lento y complicado.

Otra ventaja que tienen las ontologías respecto a un enfoque basado únicamente en datos es que podemos relacionar dicha estructura a otras ontologías de forma que se ambas compartan terminología y vocabulario para estandarizar el trato de los datos. Además, si dichas ontologías vienen acompañadas de entidades se puede poblar nuestro grafo con sus instancias ya declaradas.

Por último, en cuanto a las funcionalidades relacionadas con la similitud, el uso de un grafo de conocimiento nos permite aplicar medidas de similitud estructurales como las basadas en jerarquías o en similitud de vecinos, las cuales pueden aportar más información que una similitud basada solo en la similitud de atributos que es la que podríamos realizar si trabajáramos únicamente con datos. 

## Ejemplos de consultas
A continuación, comentamos algunos ejemplos de consultas que van a ser contestadas por nuestro asistente dividido en sus funciones principales.

### Información sobre elementos
Son consultas las cuales buscan obtener información acerca de propiedades de datos de ciertas entidades del grafo.

- ¿En qué lugar puedo encontrar cierto Pokémon u objeto?

- ¿Qué estadísticas tiene cierto Pokémon?

- ¿Qué descripción tiene cierto Pokémon u objeto?

- ¿Qué pokémons pertenecen a la primera generación?

- ¿Cuál es el precio de compra o venta de cierto objeto?

### Navegación
Son consultas las cuales buscan obtener información acerca de distintas relaciones entre entidades definidas mediante propiedades de objetos.

- ¿Qué tipos son los que le hacen daño por dos a cierto Pokémon?

- ¿Qué movimientos puede aprender cierto Pokémon?

- ¿A qué Pokémon puede evolucionar otro Pokémon y que objetos necesita para llevar tal acción?

- ¿Qué objeto necesito para llegar hasta cierta localización del juego?

- ¿Este movimiento puede golpear de forma super-eficaz a este Pokémon?

### Similitudes
Son consultas que hacen uso de la similitud entre los distintos objetos para buscar alternativas o poder recibir recomendaciones según preferencias especificadas.

- ¿Qué Pokémon me recomiendas si quiero uno similar a Pikachu (búsqueda por tipo, localización y estadísticas)?

- ¿Qué objetos puedo usar para curar a mis Pokémon si no me quedan pociones?

- ¿Qué movimientos puede aprender un Pokémon que sea similar al movimiento X?

- Estoy en el sitio X y mi equipo cuenta con los siguientes Pokémon. ¿Qué Pokémons cercanos me recomiendas añadir en mi equipo?

- ¿Qué tipos son los que más se parecen o menos se parecen al tipo X?

# Diseño del sistema
El asistente tiene dos funcionalidades principales relacionadas con el uso del grafo de conocimiento, el razonador sobre consultas, y el cálculo de la similitud entre instancias. Sin embargo, conviene mencionar también otras partes de la aplicación para entender cuál será el flujo del funcionamiento, dichas partes son la construcción del grafo de conocimiento y la creación de una interfaz para las consultas.

## Construcción del grafo de conocimiento 
Antes si quiera de poner en funcionamiento el asistente, debemos crear un grafo de conocimiento con una ontología extensa de pokemon, y poblarlo de instancias. 

Cómo ya hemos comentado antes, las ontologías de pokemon existentes son algo limitadas, por lo que deberemos desarrollar una ontología propia para poder cubrir las consultas que sea capaz de contestar el asistente.

Por otro lado, tampoco existe ningún grafo de conocimiento poblado con instancias de pokemon (o al menos, no poblado con las propiedades y jerarquía que nos interesan), por lo que deberemos realizar la extracción de instancias a partir de Wikidex como se comentó en su apartado correspondiente.

Esta creación del grafo de conocimiento constituye una parte importante de nuestra aplicación, ya que estamos convirtiendo información poco manejable, dispersada entre diferentes páginas webs, en información estructurada e interrelacionada, cubriendo una gran variedad de propiedades de nuestro dominio.

## Interfaz para las consultas
Para que los jugadores puedan interactuar con el asistente crearemos una pequeña interfaz gráfica en la que los usuarios puedan realizar consultas y recibir sus respuestas. 

Esta interfaz se hará utilizando un API gráfica de python y contará con distintas opciones, todas seleccionables a través de botones, para escoger entre distintos campos fijos, es decir, **no habrá entrada de texto libre por parte del usuario**. Las respuestas de la aplicación se mostrarán en un cuadro de texto o en formato de tabla, según se considere más adecuado mostrando los campos extraídos del grafo de conocimiento. Por tanto esta interfaz nos proporciona una forma sencilla de obtener la información clave sobre la consulta del usuario.

Solo en caso de que nos diera tiempo a desarrollarlo, sustituiríamos tanto la entrada por botones, cómo la respuesta del asistente, por texto libre. De esta manera, un LLM interpretaría el texto del usuario para extraer la información clave sobre la consulta, y después recibiría la información obtenida del grafo de conocimiento, es decir, estaríamos utilizando un graphRAG para que el LLM sea capaz de responder correctamente a las preguntas del usuario.

## Razonador sobre consultas
Una vez obtenida la información clave de la consulta del usuario, si la consulta se trata de una consulta que no pide la similitud entre instancias, pasaría a un módulo en el que se realizaría el razonamiento sobre la consulta. 

En este módulo, se usaría la información de la consulta para colocarnos sobre un nodo del grafo y según el problema concreto preguntado, haríamos un recorrido sobre las propiedades más relevantes para esa consulta. Es decir, diseñaremos diferentes procedimientos para recorrer el grafo según la consulta y se usará el más adecuado en cada situación. 

En el caso de implementar un graphRAG, podríamos considerar la opción de dejar que sea un agente el que aprenda a navegar por el grafo, pero solo implementaríamos dicha funcionalidad si diera tiempo.

## Similitud entre instancias
Si la consulta del usuario es una consulta de similitud, en la que el asistente debe devolver una instancia parecida a la consulta el usuario, realizaríamos distintas medidas de similitud entre las instancias del grafo, tanto similitud estructural como similitud entre los atributos de las instancias, y daremos una respuesta que combine el uso de ambos tipos de similitudes, probablemente cambiando la ponderación según el tipo de instancia que se haya consultado (ya que para algunos tipos de instancia puede ser más representativa cierto tipo de similitud).

# Arquitectura
## Modulo extractor (0%) Pipeline
### Extracción html -> Nosotros (3)
### Procesamiento de datos -> utils (10)
- Poner nombre de la imagen
- Escribir encabezados donde no los hay
- Separar términos con . en imagen

### Formateo de datos -> Plantilla variable (6)

## Modulo ontología (60%) Comunicación entre clases
### Graph handler -> Nosotros (3)
### Graph builder (clase principal) -> Usuario (1)
### Graph visualizer -> Plantilla variable (8)

## Modulo consultas (60%) Comunicación entre clases
### Consult Manager -> Usuario (2)
### SimilarityCalculator -> Nosotros (5)
### Similarity -> Plantilla variable (3)
### Reasoning -> Plantilla variable (8)
### GraphRag -> Plantilla variable (10)

## Modulo interfaz (0%)

# Experimentación y resultados
En cuanto a la experimentación por el momento hemos pensado 2 metodos de evaluación del funcionamiento de nuestro agente, según el tipo de consultas del usuario.

## Pruebas con usuarios
Para las consultas que impliquen un razonamiento sobre el grafo, diseñaríamos un plan de pruebas con usuarios reales, en los cuales, dejaríamos jugar a los usuarios al juego de pokemon concreto para el que está diseñado el asistente, y evaluaríamos cómo utiliza el usuario nuestro asistente y cuánto le ayuda a superar ciertas zonas del juego. 

El público objetivo son jugadores novatos o que no conozcan tanto el juego por lo que sería necesario encontrar usuarios que cuadren dichas características.

Las pruebas consistirían en sesiones de juego de 1 hora, donde se grabe y observe a los jugadores para ver el uso que se le da a la herramienta. Además los propios jugadores, si no se tiene la versión con LLM, se les daría una hoja con los distintos comandos y peticiones que le pueden hacer al asistente. También se enseñaría previamente como hacer uso de la Interfaz ya que la comprensión de esta no entra dentro de las cuestiones del proyecto.

Para terminar cabe resaltar que se haría pruebas con entre 2 y 4 personas debido al gran tiempo que supone desarrollarlas y analizar sus resultados.

## Encuestas sobre similitud
Para las consultas de similitud, crearemos un formulario de Google, en el que preguntaremos sobre instancias parecidas a unas dadas, es decir, damos una instancia y unas candidatas como "más parecidas", una de las candidatas será la propuesta por nuestro asistente.  Pasaremos el formulario por servidores de discord con jugadores activos de pokemon y así podremos obtener una valoración experta sobre cómo de bien funciona nuestro asistente en la similitud.

# Dificultades encontradas
- Experimentación no automatizable

- Dificultad en la construcción del grafo de conocimiento

# Conclusiones y trabajo futuro
- Expandir a una herramienta generalizable, tanto en la parte de extracción como en la de razonamiento, para poder aplicarlo a distintos juegos. 

- Agregar LLMs para realizar las consultas y recibir las respuestas. 

# Bibliografía

