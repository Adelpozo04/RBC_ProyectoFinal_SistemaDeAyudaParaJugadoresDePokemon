# Formato y referencia de los ficheros JSON de configuración (`P7/configs/`)

Todos los ficheros de política (`*.json`) se cargan mediante `GraphRAGConfig.from_json(ruta)` (o directamente `GraphRAGManager.from_json(graph, ruta)`). Cualquier sección o atributo omitido toma automáticamente su **valor por defecto**.

---

## 1. Nivel raíz (`GraphRAGConfig`)

| Atributo | Tipo | Por defecto | Valores admitidos / Impacto |
|---|---|---|---|
| `name` | `string` | `"default"` | Nombre identificador de la política o experimento. Se usa en logs y será la etiqueta de la configuración al comparar resultados en evaluación (Apartado E). |
| `manager` | `object` | `{}` | Política global del orquestador híbrido (`ManagerConfig`). |
| `verbalizer` | `object` | `{}` | Reglas de filtrado y plantillas del verbalizador de tripletas (`VerbalizerConfig`). |
| `sparql` | `object` | `{}` | Política del recuperador simbólico Text2SPARQL, su validador y prompts (`SPARQLConfig`). |
| `vector` | `object` | `{}` | Motor de embeddings y estrategia de selección vectorial (`VectorConfig`). |
| `chat` | `object` | `{}` | Modo de respuesta y opciones de visualización del chat (`ChatConfig`). |
| `llm` | `object` | `{}` | Configuración del cliente LLM compartido (`LLMConfig`). |

---

## 2. Sección `manager` (`ManagerConfig`)

Controla **qué recuperadores** ejecuta `GraphRAGManager` y en qué orden.

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `policy` | `string` | `"sparql_then_vector"` | `"sparql_only"`, `"vector_only"`, `"sparql_then_vector"`, `"vector_then_sparql"`, `"parallel_merge"` | Define la estrategia global:<br>- `sparql_only`: solo ejecuta Text2SPARQL (máxima precisión, cobertura limitada a preguntas reconocidas).<br>- `vector_only`: solo ejecuta similitud vectorial (alta cobertura, respuesta aproximada).<br>- `sparql_then_vector`: intenta SPARQL y, si no obtiene resultados válidos, cae a vectorial.<br>- `vector_then_sparql`: prioriza vectorial y recurre a SPARQL si no halla nada.<br>- `parallel_merge`: ejecuta ambos y fusiona filas + hechos + procedencia en un único `RetrievalResult`. |
| `fallback_on_empty` | `bool` | `true` | `true`, `false` | Solo afecta a políticas con respaldo (`sparql_then_vector` y `vector_then_sparql`). Si es `false`, no invoca al recuperador secundario aunque el primario devuelva vacío. |

---

## 3. Sección `verbalizer` (`VerbalizerConfig`)

Controla cómo `TripleVerbalizer` convierte las tripletas RDF en frases indexables (`Fact`) para el recuperador vectorial.

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `exclude_predicates` | `list[string]` | `["rdfs:label", "owl:sameAs", "rdfs:comment"]` | Lista de nombres con prefijo (`prefijo:propiedad`) | Predicados que se omiten al verbalizar. Evita introducir ruido textual (etiquetas redundantes o enlaces externos) en el índice vectorial. |
| `include_descriptions_as_facts` | `bool` | `false` | `true`, `false` | Si es `false`, excluye `local:descripcion` de los hechos cortos y la reserva como fragmento de procedencia. Si es `true`, indexa también las descripciones largas como hechos (aumenta recall léxico pero añade texto largo al índice). |
| `include_ontology_triples` | `bool` | `false` | `true`, `false` | Si es `false`, filtra las declaraciones de esquema (`owl:Class`, `owl:ObjectProperty`, `owl:DatatypeProperty`, `owl:Ontology`) para indexar únicamente instancias reales. |
| `predicate_templates` | `object` | *(plantillas Pokémon por defecto)* | Mapa `{"prefijo:propiedad": "plantilla con {s} y {o}"}` | Permite sobrescribir o añadir frases personalizadas por predicado (p. ej. `{"local:peso": "{s} pesa {o} kg."}`). Se fusiona sobre las plantillas por defecto; si un predicado no tiene plantilla, se usa su `rdfs:label`. |

---

## 4. Sección `sparql` (`SPARQLConfig`)

Controla el funcionamiento de `SPARQLRetriever` (Apartado C).

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `mode` | `string` | `"rules_only"` | `"rules_only"`, `"llm_only"`, `"rules_then_llm"`, `"llm_then_rules"` | Decide cómo se genera la consulta SPARQL:<br>- `rules_only`: solo plantillas deterministas (`SPARQLRulesGenerator`).<br>- `llm_only`: solo generación con LLM (`SPARQLLLMGenerator`).<br>- `rules_then_llm`: intenta reglas rápido y sin coste; si no encaja o devuelve vacío, llama al LLM.<br>- `llm_then_rules`: intenta LLM primero y cae a reglas si falla validación o no está activo. |
| `max_retries` | `int` | `2` | Entero `>= 0` | Número máximo de reintentos de autocorrección en `SPARQLLLMGenerator` cuando `SPARQLValidator` rechaza la consulta (enviando los errores exactos al LLM). |
| `include_provenance` | `bool` | `true` | `true`, `false` | Si es `true`, busca `local:descripcion` de las entidades devueltas en las filas SPARQL para mostrarlas como fuentes de respaldo. |
| `validator` | `object` | `{}` | Ver sección `sparql.validator` | Reglas de seguridad, sintaxis y esquema de `SPARQLValidator`. |
| `prompt` | `object` | `{}` | Ver sección `sparql.prompt` | Estrategia de construcción de prompts de `SPARQLPromptBuilder`. |

### 4.1 Subsección `sparql.validator` (`SPARQLValidatorConfig`)

Activa, desactiva o ajusta cada comprobación de seguridad e integridad de `SPARQLValidator`:

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `check_read_only` | `bool` | `true` | `true`, `false` | Bloquea cualquier operación de escritura/borrado SPARQL Update (`INSERT`, `DELETE`, `DROP`, `CLEAR`, `LOAD`, `CREATE`, `COPY`, `MOVE`, `ADD`, `MODIFY`, `WITH`). |
| `block_federated_service` | `bool` | `true` | `true`, `false` | Bloquea la cláusula `SERVICE` para impedir consultas federadas hacia endpoints externos. |
| `allowed_query_types` | `list[string]` | `["SELECT", "ASK"]` | Subconjunto de `["SELECT", "ASK", "CONSTRUCT", "DESCRIBE"]` | Whitelist de tipos de consulta permitidos. Cualquier otro tipo es rechazado. |
| `check_syntax` | `bool` | `true` | `true`, `false` | Valida la gramática real con `rdflib.plugins.sparql.parser.parseQuery` antes de ejecutar la consulta. |
| `check_prefixes` | `bool` | `true` | `true`, `false` | Comprueba que todo prefijo usado en el cuerpo (incluidos *property paths* como `rdf:type/rdfs:subClassOf*`) esté declarado. |
| `auto_inject_prefixes` | `bool` | `true` | `true`, `false` | Inyecta automáticamente las declaraciones `PREFIX` del `GraphSchema` cuando la consulta generada las omite. |
| `check_schema` | `bool` | `true` | `true`, `false` | Verifica que todas las clases y propiedades de los namespaces del proyecto (`local:`, `pok:`, `mipok:`, `bulb:`) existan en `GraphSchema` (detecta alucinaciones del LLM). |
| `check_domain_compatibility` | `bool` | `true` | `true`, `false` | Emite un *warning* si una variable tipada con `a`/`rdf:type` usa una propiedad cuyo `rdfs:domain` es incompatible con su jerarquía `rdfs:subClassOf`. |
| `check_known_instances` | `bool` | `true` | `true`, `false` | Emite un *warning* si se referencia una instancia `local:*` o IRI `<http://...>` que no existe en el grafo actual (detecta erratas en nombres). |
| `check_projected_variables` | `bool` | `true` | `true`, `false` | En `SELECT` (cuando no es `SELECT *`), exige que todas las variables proyectadas aparezcan ligadas en `WHERE` o definidas con `AS ?var`. |
| `strict_warnings` | `bool` | `false` | `true`, `false` | Si es `true`, promueve cualquier *warning* (instancia desconocida, incompatibilidad de dominio o exceso de `LIMIT`) a error bloqueante. |
| `max_query_length` | `int` | `4000` | Entero `> 0` | Longitud máxima permitida de la consulta en caracteres. |
| `max_limit` | `int` | `100` | Entero `>= 0` (`0` desactiva) | Tope máximo de filas en `SELECT`. Si la consulta no tiene `LIMIT` (y no es un agregado escalar), se añade `LIMIT max_limit`; si supera este valor, se acota automáticamente. |

### 4.2 Subsección `sparql.prompt` (`SPARQLPromptConfig`)

Controla cómo `SPARQLPromptBuilder` redacta el prompt Text2SPARQL enviado al LLM:

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `schema_mode` | `string` | `"compact"` | `"minimal"`, `"compact"`, `"full"` | Nivel de detalle del esquema incluido en el prompt:<br>- `minimal`: solo nombres de clases y propiedades (menor coste de tokens).<br>- `compact`: incluye dominio → rango y etiquetas `rdfs:label`.<br>- `full`: igual que `compact` más una muestra de URIs de instancias reales (si `include_sample_instances` es `true`). |
| `few_shot_k` | `int` | `3` | Entero `>= 0` | Número de ejemplos pregunta–SPARQL inyectados en el prompt (`0` = *zero-shot*). |
| `few_shot_selection` | `string` | `"similar"` | `"static"`, `"similar"` | Cómo elige los `few_shot_k` ejemplos del fichero:<br>- `static`: toma siempre los primeros `k`.<br>- `similar`: selecciona los `k` más parecidos léxicamente a la pregunta actual. |
| `style` | `string` | `"direct"` | `"direct"`, `"cot"` | Estilo de salida solicitado al LLM:<br>- `direct`: pide únicamente el bloque ```` ```sparql ````.<br>- `cot`: pide un razonamiento breve previo (*Chain-of-Thought*) antes de escribir la consulta. |
| `examples_path` | `string \| null` | `null` | Ruta a un JSON de ejemplos (p. ej. `"configs/sparql_examples.json"`) o `null` | Fichero de donde se cargan los pares pregunta–SPARQL para *few-shot*. Si la ruta es relativa, se busca primero en el CWD y luego respecto a `P7/`. |
| `include_sample_instances` | `bool` | `true` | `true`, `false` | Cuando `schema_mode` es `"full"`, añade hasta 15 nombres de instancias reales para ayudar al LLM a respetar el formato de URIs. |

---

## 5. Sección `vector` (`VectorConfig`)

Controla el motor de embeddings y cómo `VectorialRetriever` construye el subgrafo de respuesta (Apartado D).

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `backend` | `string` | `"tfidf"` | `"tfidf"`, `"sentence_transformer"` | Motor de similitud textual:<br>- `tfidf`: n-gramas de caracteres (rápido, sin descargas).<br>- `sentence_transformer`: embeddings densos multilingües (requiere instalar el extra `embeddings`). |
| `model_name` | `string` | `"paraphrase-multilingual-MiniLM-L12-v2"` | Nombre de modelo HuggingFace / SentenceTransformers | Modelo usado exclusivamente cuando `backend` es `"sentence_transformer"`. |
| `tfidf_ngram_min` | `int` | `3` | Entero `>= 1` | Longitud mínima de n-gramas de caracteres (solo si `backend` es `"tfidf"`). |
| `tfidf_ngram_max` | `int` | `5` | Entero `>= tfidf_ngram_min` | Longitud máxima de n-gramas de caracteres (solo si `backend` es `"tfidf"`). |
| `top_k_seeds` | `int` | `8` | Entero `>= 1` | Número de hechos semilla más parecidos a la pregunta utilizados para detectar las **entidades ancla** del grafo. |
| `max_triples` | `int` | `30` | Entero `>= 1` | Número máximo de tripletas/hechos verbalizados devueltos en `RetrievalResult.facts` (controla el tamaño del contexto y el futuro coste en tokens). |
| `min_similarity` | `float` | `0.05` | Decimal en `[0.0, 1.0]` | Umbral mínimo de similitud coseno para aceptar semillas o hechos en `top_k_only`. Subirlo reduce ruido; bajarlo aumenta cobertura. |
| `selection_strategy` | `string` | `"expand_1hop"` | `"top_k_only"`, `"expand_1hop"`, `"expand_1hop_balanced"` | Cómo escoge las tripletas finales:<br>- `top_k_only`: devuelve los `max_triples` hechos más similares directamente, sin navegar el grafo.<br>- `expand_1hop`: toma las entidades ancla de las semillas, recoge todos los hechos a 1 salto y ordena globalmente por similitud hasta `max_triples`.<br>- `expand_1hop_balanced`: igual que `expand_1hop`, pero reparte en *round-robin* por entidad ancla para evitar que un nodo muy conectado (p. ej. un Pokémon con decenas de movimientos) monopolice el presupuesto. |
| `include_provenance` | `bool` | `true` | `true`, `false` | Si es `true`, adjunta `local:descripcion` y `local:location` de las entidades ancla en `RetrievalResult.provenance`. |

---

## 6. Sección `chat` (`ChatConfig`)

Controla cómo `GraphRAGChat` formatea y presenta la respuesta (Apartado F).

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `response_mode` | `string` | `"template"` | `"template"`, `"llm"` | - `template`: formatea filas SPARQL o hechos vectoriales de forma determinista sin LLM.<br>- `llm`: redacta la respuesta en lenguaje natural con `LLMClient` usando solo el contexto recuperado (si el LLM no está activo, cae automáticamente a `template`). |
| `show_sparql` | `bool` | `false` | `true`, `false` | Si es `true`, incluye la consulta SPARQL generada en `ChatResponse.sparql_query` y la imprime en `chat.display()`. |
| `show_provenance` | `bool` | `true` | `true`, `false` | Si es `true`, incluye los fragmentos de procedencia (`local:descripcion` / `local:location`) en la respuesta. |
| `max_facts_display` | `int` | `8` | Entero `>= 1` | Límite máximo de filas SPARQL o hechos vectoriales mostrados en modo `template`. |
| `max_provenance_display` | `int` | `2` | Entero `>= 0` | Límite máximo de fragmentos de procedencia mostrados al usuario. |

---

## 7. Sección `llm` (`LLMConfig`)

Controla el cliente compartido `LLMClient` (soporte local para modelos de HuggingFace y futura integración con Gemini API).

| Atributo | Tipo | Por defecto | Valores admitidos | Qué hace y en qué influye |
|---|---|---|---|---|
| `provider` | `string` | `"disabled"` | `"disabled"`, `"huggingface"`, `"gemini"` *(futuro)* | Proveedor de LLM activo. Con `"disabled"`, el sistema funciona sin LLM; con `"huggingface"`, carga y ejecuta el modelo localmente con `transformers` (`uv sync --extra local-llm`). |
| `model` | `string` | `"Qwen/Qwen2.5-0.5B-Instruct"` | Identificador del modelo en HuggingFace o del proveedor | Modelo objetivo (p. ej. `"Qwen/Qwen2.5-0.5B-Instruct"` para pruebas locales ligeras). |
| `api_key_env` | `string` | `"GEMINI_API_KEY"` | Nombre de variable de entorno | Variable de entorno de la clave API (solo para proveedores en la nube; no se usa en `"huggingface"`). |
| `device` | `string` | `"auto"` | `"auto"`, `"cpu"`, `"cuda"` | Dispositivo de ejecución local para `"huggingface"`. `"auto"` selecciona CUDA si hay GPU disponible y CPU en caso contrario. |
| `temperature` | `float` | `0.0` | Decimal `>= 0.0` | Aleatoriedad de generación (`0.0` activa decodificación *greedy* determinista, recomendada para Text2SPARQL). |
| `max_output_tokens` | `int` | `512` | Entero `>= 1` | Límite máximo de tokens nuevos generados en cada respuesta del LLM. |

---

## 8. Formato de los ficheros JSON de ejemplos few-shot (`sparql_examples*.json`)

Los ficheros de ejemplos referenciados en `sparql.prompt.examples_path` (como `sparql_examples.json` o `sparql_examples_extended.json`) contienen una **lista JSON** de objetos, donde cada elemento representa un par pregunta–consulta de referencia que `SPARQLPromptBuilder` inyecta en el prompt Text2SPARQL.

### Estructura de cada entrada

| Atributo | Tipo | Obligatorio | Descripción y uso |
|---|---|---|---|
| `pregunta` | `string` | Sí | Pregunta en lenguaje natural (en español) tal como la formularía un usuario. Cuando `few_shot_selection = "similar"`, se compara contra la pregunta actual para elegir los ejemplos más relevantes. |
| `sparql` | `string` | Sí | Consulta SPARQL 1.1 de referencia que responde exactamente a `pregunta`. Debe ser de solo lectura (`SELECT` o `ASK`) y válida según `SPARQLValidator`. |

> Cualquier entrada que no sea un objeto o a la que le falte `pregunta` o `sparql` se ignora automáticamente al cargar el fichero.

### Ejemplo válido

```json
[
  {
    "pregunta": "¿De qué tipo es Pikachu?",
    "sparql": "SELECT ?tipo WHERE { local:Pikachu local:tieneTipo ?tipo }"
  },
  {
    "pregunta": "¿Cuánto cuesta una Ultra Ball?",
    "sparql": "SELECT ?coste WHERE { <http://example.org/my-ontology-pokemon/objetos/UltraBall> local:coste ?coste }"
  },
  {
    "pregunta": "¿Es Mewtwo un Pokémon legendario?",
    "sparql": "ASK { local:Mewtwo a local:PokemonLegendario . }"
  }
]
```

### Convenciones importantes para el grafo de Pokémon

1. **Sin `PREFIX` obligatorios:** no hace falta repetir declaraciones `PREFIX` en cada ejemplo; `SPARQLPromptBuilder` incluye la cabecera global de prefijos en el prompt y `SPARQLValidator` los inyecta automáticamente si `auto_inject_prefixes = true`.
2. **IRIs completas para URIs con `/` o caracteres especiales:** en SPARQL 1.1 no está permitido usar `/` sin escapar en un nombre prefijado. Para objetos (`objetos/UltraBall`, `objetos/Poción`) o nombres especiales usa siempre `<http://example.org/my-ontology-pokemon/...>`.
3. **Tipos y movimientos sin `rdfs:label`:** en el grafo generado por `WikidexDataExtractor`, solo Pokémon y objetos tienen `rdfs:label`. Para tipos y movimientos selecciona directamente la variable URI (`?tipo`, `?movimiento`); `SPARQLRetriever` la formatea automáticamente con `GraphSchema.get_label()`.
4. **Respetar tildes en URIs:** las URIs de tipos elementales conservan las tildes de Wikidex (p. ej. `local:TipoEléctrico`, `local:TipoPsíquico`).
5. **Solo lectura:** todas las consultas deben ser `SELECT` o `ASK` (nunca `INSERT`, `DELETE` ni `SERVICE`).

### Cómo se enlaza con la configuración

En cualquier JSON de política (`hybrid_default.json`, etc.), basta con apuntar `sparql.prompt.examples_path` al fichero deseado y elegir cuántos ejemplos usar:

```json
"prompt": {
  "few_shot_k": 3,
  "few_shot_selection": "similar",
  "examples_path": "configs/sparql_examples_extended.json"
}
```
