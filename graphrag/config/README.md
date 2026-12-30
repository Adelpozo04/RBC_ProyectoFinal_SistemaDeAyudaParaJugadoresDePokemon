# `graphrag/config/` — Dataclasses de configuración

Esta carpeta contiene las clases que modelan y validan la configuración del sistema GraphRAG cargada desde los ficheros JSON de `P7/configs/`.

## Patrón común

Todos los scripts de este directorio siguen exactamente la misma estructura:
- **Una clase por fichero** implementada con `@dataclass` y tipado estricto.
- **Valores por defecto seguros** para todos los atributos (cualquier campo omitido en el JSON funciona sin errores).
- **Deserialización homogénea** mediante `from_dict(data: dict[str, Any])` (y `from_json(path)` en la clase raíz `GraphRAGConfig`).
- **Validación temprana** en `__post_init__` cuando existen valores enumerados o rangos obligatorios.

## Ficheros incluidos

| Fichero | Clase | Sección JSON que modela |
|---|---|---|
| `graphrag_config.py` | `GraphRAGConfig` | Objeto raíz del JSON; agrupa todas las subconfiguraciones y expone `from_json()`. |
| `manager_config.py` | `ManagerConfig` | `manager`: política híbrida global (`sparql_only`, `vector_only`, `sparql_then_vector`, etc.). |
| `verbalizer_config.py` | `VerbalizerConfig` | `verbalizer`: filtrado de predicados/ontología y plantillas de verbalización Pokémon. |
| `sparql_config.py` | `SPARQLConfig` | `sparql`: modo de generación Text2SPARQL (`rules`/`llm`), reintentos y procedencia. |
| `sparql_validator_config.py` | `SPARQLValidatorConfig` | `sparql.validator`: comprobaciones de seguridad, sintaxis, esquema y `LIMIT`. |
| `sparql_prompt_config.py` | `SPARQLPromptConfig` | `sparql.prompt`: detalle del esquema, *few-shot* y estilo (`direct`/`cot`) para el LLM. |
| `vector_config.py` | `VectorConfig` | `vector`: backend (`tfidf`/`sentence_transformer`), `top_k_seeds`, `max_triples` y estrategia de expansión. |
| `chat_config.py` | `ChatConfig` | `chat`: modo de respuesta (`template`/`llm`) y opciones de visualización. |
| `llm_config.py` | `LLMConfig` | `llm`: proveedor, modelo, temperatura y variable de entorno de la clave API. |

> Para la referencia detallada parámetro por parámetro de cada campo JSON, consulta [../../configs/formatos.md](../../configs/formatos.md).
