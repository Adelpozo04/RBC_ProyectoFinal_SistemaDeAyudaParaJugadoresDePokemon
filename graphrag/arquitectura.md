# Arquitectura GraphRAG — Dominio Pokémon (Práctica 7)

Sistema **GraphRAG modular, tipado y configurable mediante JSON** construido sobre el grafo de conocimiento RDF/OWL de Pokémon. Combina recuperación simbólica exacta (**Text2SPARQL** con validación de seguridad y esquema) y recuperación semántica aproximada (**similitud vectorial + expansión de subgrafo**), bajo un orquestador híbrido único.

---

## 1. Visión general de componentes

Todos los módulos siguen dos reglas de diseño: **una clase por fichero** y **nombres de script únicos** en todo el paquete. Ningún componente de `graphrag/` depende de cómo se construyó el grafo (`PokemonKGBuilder` o carga desde `.trig`); todos leen el grafo vivo a través de `GraphSchema`.

```mermaid
flowchart TD
    JSON["Configuración JSON (P7/configs/*.json)"] --> CFG["GraphRAGConfig (dataclasses)"]
    RDF["Grafo RDF de Pokémon (rdflib.Graph)"] --> SCHEMA["GraphSchema (esquema vivo cacheado)"]

    CFG --> MGR["GraphRAGManager (orquestador híbrido)"]
    RDF --> MGR
    SCHEMA --> MGR

    MGR --> VERB["TripleVerbalizer (Apartado B)"]
    SCHEMA --> VERB
    VERB -->|"list[Fact]"| VEC["VectorialRetriever (Apartado D)"]

    MGR --> SPARQL["SPARQLRetriever (Apartado C)"]
    MGR --> VEC

    SPARQL --> RULES["SPARQLRulesGenerator (plantillas)"]
    SPARQL --> LLMGEN["SPARQLLLMGenerator (stub Gemini)"]
    LLMGEN --> PBUILDER["SPARQLPromptBuilder"]
    RULES --> VAL["SPARQLValidator (seguridad + sintaxis + esquema)"]
    LLMGEN --> VAL
    SCHEMA --> VAL
    SCHEMA --> PBUILDER

    VEC --> EMB["BaseVectorialEmbedder (TF-IDF / SentenceTransformer)"]

    LLM["LLMClient (contrato Gemini, deshabilitado)"] -.-> LLMGEN
    LLM -.-> CHAT

    MGR -->|"RetrievalResult"| CHAT["GraphRAGChat (Apartado F)"]
    CHAT -->|"ChatResponse"| USER["Usuario / Notebook / Evaluador"]
```

---

## 2. Flujo de ejecución

El ciclo de vida se divide en dos fases claramente separadas: **inicialización** (una sola vez al cargar el grafo) y **consulta** (por cada pregunta del usuario).

### 2.1 Fase de inicialización (arranque)

```mermaid
flowchart LR
    A["1. Cargar o construir Graph (.trig / PokemonKGBuilder)"] --> B["2. GraphSchema.from_graph(graph)"]
    B --> C["3. TripleVerbalizer.verbalize_graph(graph)"]
    C --> D["4. VectorialRetriever: fit(facts) en Embedder"]
    B --> E["5. SPARQLRulesGenerator: indexar entidades del grafo"]
    B --> F["6. SPARQLValidator + SPARQLPromptBuilder listos"]
```

> **Política de grafo estático:** `GraphSchema` toma una fotografía en memoria de clases, propiedades, prefijos, etiquetas e instancias al arrancar. Se asume que el grafo es de solo lectura durante las consultas; si en el futuro se mutara en vivo, habría que refrescar o reconstruir `GraphSchema` (y re-indexar `VectorialRetriever`).

### 2.2 Fase de consulta (de pregunta a respuesta)

```mermaid
flowchart TD
    Q["Pregunta del usuario"] --> CHAT["GraphRAGChat.ask(question)"]
    CHAT --> MGR["GraphRAGManager.retrieve(question)"]
    MGR --> POL{"Política JSON (manager.policy)"}

    POL -->|"sparql_only"| S1["SPARQLRetriever"]
    POL -->|"vector_only"| V1["VectorialRetriever"]
    POL -->|"sparql_then_vector"| S2["1. SPARQLRetriever"]
    POL -->|"vector_then_sparql"| V2["1. VectorialRetriever"]
    POL -->|"parallel_merge"| PAR["SPARQL + Vectorial en paralelo y fusión"]

    S2 --> CHK1{"¿Filas válidas y no vacías?"}
    CHK1 -->|"Sí"| RES["RetrievalResult unificado"]
    CHK1 -->|"No (fallback)"| V1

    V2 --> CHK2{"¿Hechos encontrados?"}
    CHK2 -->|"Sí"| RES
    CHK2 -->|"No (fallback)"| S1

    S1 --> RES
    V1 --> RES
    PAR --> RES

    RES --> FMT{"chat.response_mode"}
    FMT -->|"template"| TPL["Formateo determinista (filas/hechos + fuentes)"]
    FMT -->|"llm (futuro)"| LLMFMT["Redacción con LLMClient (Gemini)"]
    TPL --> OUT["ChatResponse"]
    LLMFMT --> OUT
```

---

## 3. Detalle de cada subsistema

### 3.1 Contratos de datos (`domain/`)
Todas las capas intercambian `dataclasses` inmutables o tipadas para desacoplar la recuperación de la presentación y facilitar la evaluación en lote:

| Clase | Fichero | Propósito |
|---|---|---|
| `GraphSchema` | `domain/graph_schema.py` | Introspección única de la ontología (clases, `subClassOf`, propiedades, dominios, rangos, prefijos, etiquetas e instancias). |
| `Fact` | `domain/fact.py` | Tripleta RDF verbalizada `(text, subject, predicate, obj)`. |
| `ValidationResult` | `domain/validation_result.py` | Diagnóstico de `SPARQLValidator` (`is_valid`, `errors`, `warnings`, `normalized_query`, `query_type`). |
| `RetrievalResult` | `domain/retrieval_result.py` | Salida unificada de SPARQL, Vectorial y Manager (`strategy_used`, `rows`, `facts`, `provenance`, `sparql_query`, `validation`, `elapsed_ms`, `metadata`). |
| `ChatResponse` | `domain/chat_response.py` | Respuesta final legible + procedencia + trazabilidad completa. |

---

### 3.2 Verbalización — Apartado B (`verbalization/`)
- **`TripleVerbalizer`** (`triple_verbalizer.py`): convierte cada tripleta factual `(s, p, o)` en una frase natural en español.
- **Filtrado**: descarta declaraciones de ontología (`owl:Class`, `owl:ObjectProperty`, etc.), predicados de metadatos configurados (`rdfs:label`, `owl:sameAs`, `rdfs:comment`), precios desconocidos (`-1`) y, opcionalmente, `local:descripcion` (que se reserva como fragmento de procedencia).
- **Plantillas**: aplica plantillas con unidades del dominio Pokémon (`peso` en kg, `altura` en m, `coste` en Pokécuartos, etc.) y cae automáticamente a `rdfs:label` si un predicado no tiene plantilla propia.

---

### 3.3 Recuperación Text2SPARQL y Validador — Apartado C (`sparql/`)

`SPARQLRetriever` coordina dos generadores configurables según `sparql.mode` (`rules_only`, `llm_only`, `rules_then_llm`, `llm_then_rules`), haciendo pasar **siempre** la consulta por `SPARQLValidator` antes de ejecutarla en `rdflib`:

```mermaid
flowchart LR
    Q["Pregunta"] --> GEN{"Motor (rules / llm)"}
    GEN -->|"rules"| RG["SPARQLRulesGenerator (IRIs completas)"]
    GEN -->|"llm"| LG["SPARQLLLMGenerator + SPARQLPromptBuilder"]
    RG --> VAL["SPARQLValidator.validate()"]
    LG --> VAL
    VAL -->|"Inválida (si LLM y quedan reintentos)"| RETRY["Prompt de autocorrección con errores"]
    RETRY --> LG
    VAL -->|"Válida (normalized_query)"| EXEC["graph.query()"]
    EXEC -->|"Filas no vacías"| OK["RetrievalResult + procedencia"]
    EXEC -->|"Vacío o error"| NEXT["Siguiente motor o :empty"]
```

**Capas de control de `SPARQLValidator` (`sparql_validator.py`)**:
1. **Saneamiento**: limpia bloques Markdown, rechaza consultas vacías, exceso de longitud y caracteres de control.
2. **Seguridad solo lectura**: bloquea `INSERT`, `DELETE`, `DROP`, `CLEAR`, `LOAD`, `CREATE`, `COPY`, `MOVE`, `ADD`, `MODIFY`, `WITH` (ignorando literales/comentarios).
3. **Anti-exfiltración**: bloquea cláusulas federadas `SERVICE`.
4. **Whitelist de tipo**: permite solo `SELECT` y `ASK` por defecto.
5. **Prefijos**: inyecta los `PREFIX` de `GraphSchema` si faltan y comprueba que ningún prefijo usado (incluidos *property paths* como `rdf:type/rdfs:subClassOf*`) quede sin declarar.
6. **Sintaxis real**: valida la gramática con `rdflib.plugins.sparql.parser.parseQuery`.
7. **Integridad estructural y volumen**: verifica `WHERE` no vacío, variables proyectadas en `SELECT` ligadas en `WHERE` y aplica/acota `LIMIT` máximo.
8. **Esquema semántico**: comprueba que clases y propiedades del dominio existen en `GraphSchema`, avisa si hay incompatibilidad de `rdfs:domain` o si una instancia nombrada no existe en el grafo.

---

### 3.4 Recuperación Vectorial — Apartado D (`vector/`)

`VectorialRetriever` indexa los `Fact` generados por `TripleVerbalizer` mediante un `BaseVectorialEmbedder` intercambiable:
- **`TfidfVectorialEmbedder`**: n-gramas de caracteres + similitud coseno (sin dependencias externas ni descargas).
- **`TransformerVectorialEmbedder`**: embeddings densos multilingües con `sentence-transformers` (carga perezosa).

Políticas configurables de selección (`vector.selection_strategy`):
- **`top_k_only`**: devuelve directamente los `max_triples` hechos con mayor similitud coseno por encima de `min_similarity`.
- **`expand_1hop`**: extrae entidades ancla de los `top_k_seeds` mejores hechos (descartando clases OWL), expande a todos sus vecinos a 1 salto y ordena por similitud hasta `max_triples`.
- **`expand_1hop_balanced`**: igual que `expand_1hop`, pero reparte la cuota en *round-robin* entre entidades ancla para evitar que un nodo con muchos enlaces (p. ej. un Pokémon con 40 movimientos) monopolice el contexto.

En paralelo, recupera fragmentos de procedencia (`local:descripcion` y `local:location`) de las entidades ancla.

---

### 3.5 Configuración por JSON (`config/` y `P7/configs/`)

Cada experimento o política se define en un fichero JSON cargado con `GraphRAGManager.from_json(graph, "configs/...")`:

| Preset incluido | Política Manager | SPARQL | Vectorial | Uso típico |
|---|---|---|---|---|
| `sparql_rules.json` | `sparql_only` | `rules_only` | — | Baseline simbólico exacto |
| `vector_tfidf.json` | `vector_only` | — | `tfidf` + `expand_1hop_balanced` | Baseline semántico |
| `hybrid_default.json` | `sparql_then_vector` | `rules_then_llm` | `tfidf` + `expand_1hop_balanced` | Producción / Chat híbrido |
| `hybrid_parallel.json` | `parallel_merge` | `rules_then_llm` (`cot`) | `tfidf` + `expand_1hop_balanced` | Máxima cobertura para síntesis LLM |

Para probar una nueva combinación (por ejemplo, cambiar `max_triples`, activar `strict_warnings` o pasar a `sentence_transformer`), basta con duplicar y editar un JSON sin tocar código Python.

---

### 3.6 Integración futura de LLMs (`llm/`)

`LLMClient` (`llm/llm_client.py`) define el contrato único (`is_available()` y `generate(prompt, system_prompt)`). Actualmente devuelve `False` / `None` de forma controlada, con la llamada a **Gemini API** (`google-genai`) ya escrita y comentada en tres puntos bien acotados:
1. `LLMClient.is_available()` y `LLMClient.generate()` (conexión con `GEMINI_API_KEY`).
2. `SPARQLLLMGenerator.generate()` (generación + bucle de autocorrección con `SPARQLValidator`).
3. `GraphRAGChat._format_with_llm()` (redacción en lenguaje natural restringida al contexto recuperado).

---

## 4. Estructura de directorios

```text
P7/graphrag/
├── arquitectura.md                             # Este documento
├── __init__.py                                 # Re-exportaciones principales
├── domain/                                     # Estructuras de datos y esquema vivo
│   ├── graph_schema.py                         # GraphSchema
│   ├── fact.py                                 # Fact
│   ├── validation_result.py                    # ValidationResult
│   ├── retrieval_result.py                     # RetrievalResult
│   └── chat_response.py                        # ChatResponse
├── config/                                     # Dataclasses de configuración JSON
│   ├── graphrag_config.py                      # GraphRAGConfig (raíz)
│   ├── manager_config.py                       # ManagerConfig
│   ├── verbalizer_config.py                    # VerbalizerConfig
│   ├── sparql_config.py                        # SPARQLConfig
│   ├── sparql_validator_config.py              # SPARQLValidatorConfig
│   ├── sparql_prompt_config.py                 # SPARQLPromptConfig
│   ├── vector_config.py                        # VectorConfig
│   ├── chat_config.py                          # ChatConfig
│   └── llm_config.py                           # LLMConfig
├── llm/
│   └── llm_client.py                           # LLMClient (contrato Gemini)
├── verbalization/
│   └── triple_verbalizer.py                    # TripleVerbalizer (Apartado B)
├── sparql/
│   ├── sparql_validator.py                     # SPARQLValidator
│   ├── sparql_prompt_builder.py                # SPARQLPromptBuilder
│   ├── sparql_rules_generator.py               # SPARQLRulesGenerator
│   ├── sparql_llm_generator.py                 # SPARQLLLMGenerator
│   └── sparql_retriever.py                     # SPARQLRetriever (Apartado C)
├── vector/
│   ├── base_vectorial_embedder.py              # BaseVectorialEmbedder (ABC)
│   ├── tfidf_vectorial_embedder.py             # TfidfVectorialEmbedder
│   ├── transformer_vectorial_embedder.py       # TransformerVectorialEmbedder
│   └── vectorial_retriever.py                  # VectorialRetriever (Apartado D)
├── orchestration/
│   └── graphrag_manager.py                     # GraphRAGManager (gestor híbrido)
└── interface/
    └── graphrag_chat.py                        # GraphRAGChat (Apartado F)
```
