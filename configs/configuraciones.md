# Comparativa de configuraciones JSON (`P7/configs/`)

Este documento resume a grandes rasgos qué política aplica cada fichero JSON disponible en `P7/configs/` para comparar fácilmente sus diferencias y elegir la más adecuada en pruebas o evaluación.

Para el detalle técnico de cada atributo consulta [formatos.md](formatos.md).

---

## 1. Tabla comparativa rápida

| Aspecto | `sparql_rules.json` | `vector_tfidf.json` | `vector_embeddings.json` | `hybrid_default.json` | `hybrid_parallel.json` | `hybrid_qwen_local.json` | `llm_only_qwen_local.json` |
|---|---|---|---|---|---|---|---|
| **Nombre (`name`)** | `sparql_rules_only` | `vector_tfidf_balanced` | `vector_embeddings_balanced` | `hybrid_sparql_then_vector` | `hybrid_parallel_merge` | `hybrid_qwen25_05b_local` | `sparql_llm_only_qwen25_05b` |
| **Política Manager** | `sparql_only` | `vector_only` | `vector_only` | `sparql_then_vector` | `parallel_merge` | `sparql_then_vector` | `sparql_only` |
| **Fallback si vacío** | No (`false`) | No (`false`) | No (`false`) | Sí (`true`) | Sí (`true`) | Sí (`true`) | No (`false`) |
| **Modo SPARQL** | `rules_only` | *(no se usa)* | *(no se usa)* | `rules_then_llm` | `rules_then_llm` | `rules_then_llm` | `llm_only` |
| **Reintentos LLM SPARQL** | `0` | *(no se usa)* | *(no se usa)* | `2` | `2` | `2` | `2` |
| **Estilo de prompt LLM** | `direct` | *(no se usa)* | *(no se usa)* | `direct` | `cot` *(Chain-of-Thought)* | `direct` | `direct` |
| **Ejemplos few-shot** | *(no se usa)* | *(no se usa)* | *(no se usa)* | `sparql_examples.json` | `sparql_examples.json` | `sparql_examples_extended.json` | `sparql_examples_extended.json` |
| **Backend vectorial** | *(no se usa)* | `tfidf` | `sentence_transformer` | `tfidf` | `tfidf` | `tfidf` | *(no se usa)* |
| **Estrategia vectorial** | *(no se usa)* | `expand_1hop_balanced` | `expand_1hop_balanced` | `expand_1hop_balanced` | `expand_1hop_balanced` | `expand_1hop_balanced` | *(no se usa)* |
| **Semillas / Máx. tripletas** | *(no se usa)* | `8` / `25` | `8` / `25` | `8` / `25` | `6` / `15` | `8` / `20` | *(no se usa)* |
| **Mostrar SPARQL en chat** | Sí (`true`) | No (`false`) | No (`false`) | Sí (`true`) | Sí (`true`) | Sí (`true`) | Sí (`true`) |
| **Máx. hechos mostrados** | `8` | `8` | `8` | `8` | `6` | `8` | `8` |
| **Proveedor LLM** | `disabled` | `disabled` | `disabled` | `disabled` | `disabled` | `huggingface` (`Qwen2.5-0.5B-Instruct`) | `huggingface` (`Qwen2.5-0.5B-Instruct`) |

---

## 2. Resumen de cada configuración

### `sparql_rules.json` — Baseline simbólico puro
- **Qué hace:** fuerza al sistema a responder **exclusivamente** mediante Text2SPARQL por reglas (`sparql_only` + `rules_only`), sin fallback vectorial ni LLM.
- **Ventaja:** respuestas exactas, deterministas, rapidísimas y con contexto mínimo; ideal para medir la **cobertura y precisión pura** de las plantillas SPARQL y del `SPARQLValidator`.
- **Limitación:** si una pregunta no encaja con ninguna plantilla o devuelve 0 filas, responde vacío.

### `vector_tfidf.json` — Baseline semántico puro
- **Qué hace:** ignora SPARQL y responde **siempre** mediante similitud TF-IDF de n-gramas de caracteres sobre las tripletas verbalizadas (`vector_only`), expandiendo 1 salto de forma balanceada (`expand_1hop_balanced`) hasta un máximo de `25` tripletas.
- **Ventaja:** siempre recupera contexto incluso ante preguntas abiertas, parafraseadas o fuera de plantilla, evitando que entidades muy conectadas monopolicen el contexto.
- **Limitación:** no ejecuta agregaciones exactas (`COUNT`, `ORDER BY`, rankings) ni responde booleanos `ASK` con exactitud simbólica.

### `hybrid_default.json` — Política híbrida secuencial (recomendada para el Chat)
- **Qué hace:** intenta primero Text2SPARQL (`rules_then_llm`); si la pregunta no es reconocida, falla validación o devuelve 0 filas, recurre automáticamente a la recuperación vectorial TF-IDF balanceada (`sparql_then_vector`).
- **Ventaja:** combina lo mejor de ambos mundos: exactitud y bajo coste en preguntas estructuradas, más alta cobertura en preguntas abiertas.
- **Preparado para Gemini:** cuando se active el LLM en `llm.provider`, intentará reglas primero y delegará al LLM (con prompt `direct` y hasta 2 reintentos de autocorrección) antes de caer a vectorial.

### `hybrid_parallel.json` — Política híbrida paralela con fusión de contexto
- **Qué hace:** ejecuta **siempre ambos** recuperadores (`parallel_merge`) y fusiona filas SPARQL + hechos vectoriales + procedencia sin duplicados en un único `RetrievalResult`.
- **Diferencias clave frente a `hybrid_default.json`:**
  - Reduce el presupuesto vectorial (`top_k_seeds: 6`, `max_triples: 15`, `max_facts_display: 6`) para no saturar el contexto al juntarlo con las filas SPARQL.
  - Configura el prompt Text2SPARQL en modo `cot` (*Chain-of-Thought*) en lugar de `direct` para comparar su eficacia cuando se active el LLM.
- **Cuándo usarla:** especialmente útil cuando se active la redacción generativa en el Chat (`chat.response_mode = "llm"`), ya que aporta al LLM tanto el dato exacto como el contexto vecinal del grafo.

### `vector_embeddings.json` — Baseline semántico con embeddings neuronales
- **Qué hace:** sustituye TF-IDF por el modelo neuronal multilingüe `paraphrase-multilingual-MiniLM-L12-v2` (`sentence_transformer`) manteniendo la misma política (`vector_only`) y estrategia de expansión (`expand_1hop_balanced`, `top_k_seeds: 8`, `max_triples: 25`).
- **Configuración específica:** eleva `min_similarity` a `0.3` (acorde a la escala de similitud coseno de embeddings densos frente a TF-IDF).
- **Cuándo usarla:** para comparar directamente la ganancia semántica de embeddings neuronales frente a TF-IDF (`vector_tfidf.json`), especialmente en paráfrasis con sinónimos.

### `hybrid_qwen_local.json` — Política híbrida secuencial con LLM local (`Qwen2.5-0.5B-Instruct`)
- **Qué hace:** combina reglas deterministas + LLM local HuggingFace (`rules_then_llm`, hasta `2` reintentos guiados por `SPARQLValidator`) y fallback vectorial TF-IDF si la consulta falla o devuelve vacío.
- **Chat generativo:** usa `chat.response_mode = "llm"` para redactar respuestas en lenguaje natural a partir del contexto recuperado.
- **Requiere:** extra opcional `local-llm` (`uv sync --extra local-llm` en `P7/`).

### `llm_only_qwen_local.json` — Evaluación pura del LLM local (`llm_only`)
- **Qué hace:** fuerza a que **todas** las preguntas pasen exclusivamente por `SPARQLLLMGenerator` (`sparql_only` + `llm_only`, sin reglas previas ni fallback vectorial), usando los ejemplos *few-shot* limpios de `sparql_examples_extended.json`.
- **Ventaja metodológica:** permite **aislar el rendimiento real** de `Qwen/Qwen2.5-0.5B-Instruct` en Text2SPARQL sin que las plantillas deterministas ni el fallback vectorial enmascaren los resultados.
- **Requiere:** extra opcional `local-llm` (`uv sync --extra local-llm` en `P7/`).

---

## 3. Ficheros auxiliares de ejemplos few-shot

Además de las 7 políticas anteriores, en esta carpeta se encuentran los conjuntos de ejemplos pregunta–SPARQL referenciables desde `sparql.prompt.examples_path` (ambos auditados para evitar *data leakage* frente a `preguntas_pokemon.yml`):
- **`sparql_examples.json`**: conjunto mínimo (5 ejemplos) para prompts cortos y pruebas rápidas.
- **`sparql_examples_extended.json`**: conjunto ampliado (26 ejemplos) que cubre consultas simples, evoluciones, listas jerárquicas, filtros, agregaciones, rankings y booleanos `ASK` con entidades y esqueletos disjuntos del benchmark para mejorar la selección `few_shot_selection = "similar"`.
