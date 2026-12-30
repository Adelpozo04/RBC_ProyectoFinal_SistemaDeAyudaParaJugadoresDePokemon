# `graphrag/evaluation/` — Evaluación comparativa de políticas (Apartado E)

Esta carpeta contiene las clases encargadas de evaluar y comparar de forma reproducible distintas configuraciones JSON de `P7/configs/` sobre un benchmark YAML de preguntas con redacción original y paráfrasis (p. ej. `P7/configs/preguntas_pokemon.yml`).

> **Nota sobre la respuesta esperada:** en todo este módulo llamamos **respuesta esperada** al resultado que nosotros hemos considerado correcto para cada pregunta, obtenido ejecutando su consulta SPARQL de referencia del YAML sobre el grafo.

## Ficheros incluidos

| Fichero | Clase | Propósito |
|---|---|---|
| `evaluation_question.py` | `EvaluationQuestion` | Modela una pregunta del YAML (`id`, `tipo`, `pregunta`, `parafrasis`, `sparql` de referencia y `respuesta_esperada`). |
| `evaluation_record.py` | `EvaluationRecord` | Almacena el resultado individual de una ejecución `(config_name, question_id, variante)`. |
| `graphrag_evaluator.py` | `GraphRAGEvaluator` | Ejecuta el benchmark sobre una o varias configs JSON, persiste/carga el CSV en `out/` y calcula resúmenes por política y por tipo de pregunta. |

---

## Significado de cada columna de evaluación

Las tablas resumen (`summarize_by_config` y `summarize_by_type`) excluyen automáticamente las preguntas de tipo `global` (`sparql: null`), ya que no tienen respuesta esperada exacta.

| Columna | Rango | Qué mide exactamente |
|---|---|---|
| **`cobertura_respuesta`** | `0.0 – 1.0` | Fracción de preguntas en las que el sistema devolvió **algún resultado útil** (filas SPARQL no vacías o hechos vectoriales). Mide si el sistema "sabe responder algo" o se queda en blanco. |
| **`cubre_sparql`** | `0.0 – 1.0` | Fracción de preguntas para las que el recuperador SPARQL generó una **consulta SPARQL válida** según `SPARQLValidator`. No garantiza que la consulta sea la correcta, solo que el generador reconoció la pregunta y produjo SPARQL válido. |
| **`acierto_sparql`** | `0.0 – 1.0` | Fracción de preguntas en las que las filas devueltas por SPARQL coinciden **exactamente** (mismo conjunto de tuplas) con la **respuesta esperada**. Es un criterio estricto: si falta una fila, sobra una columna o la regla aplicó una plantilla ligeramente distinta, cuenta como `0`. |
| **`recall_contexto`** | `0.0 – 1.0` | Fracción de las piezas de la **respuesta esperada** que aparecen explícitamente en el **contexto textual recuperado** (hechos verbalizados + procedencia + filas SPARQL si las hubo). Las preguntas booleanas (`sí`/`no`) no se evalúan aquí (`NaN`). |
| **`n_contexto_medio`** | `≥ 0` | Número medio de elementos devueltos al contexto (`filas SPARQL + hechos verbalizados + fragmentos de procedencia`). Aproxima el **coste en tokens** si ese contexto se pasara después a un LLM para redactar la respuesta. |
| **`ms_medio`** | `≥ 0` | Latencia media de recuperación por pregunta, en milisegundos. |

---

## Cómo se calcula `recall_contexto` paso a paso (ejemplo real)

Supongamos la pregunta **Q05**: *"¿Qué objetos son Poké Balls básicas?"*

1. **Aplanado de la respuesta esperada:**
   La consulta de referencia devuelve 3 filas:
   `{("Poké Ball",), ("Super Ball",), ("Ultra Ball",)}`  
   Se extraen las piezas únicas no booleanas:  
   `piezas = {"Poké Ball", "Super Ball", "Ultra Ball"}` *(3 piezas en total)*.
2. **Construcción del contexto textual normalizado:**
   Se concatenan todos los hechos verbalizados (`result.facts`), los fragmentos de procedencia (`result.provenance`) y las celdas de `result.rows` (si hubo SPARQL), convirtiendo todo a minúsculas y sin tildes.  
   Por ejemplo, supongamos que el recuperador vectorial devuelve hechos donde aparecen:
   `"... poke ball es un/a poke ball basica ... super ball es un/a poke ball basica ..."`  
   pero **no** aparece `"ultra ball"`.
3. **Generación de variantes de cada pieza:**
   Para cada pieza se contemplan variantes limpias (separando CamelCase como `TipoEléctrico` → `electrico`, o quitando prefijos redundantes `tipo ` / `clase `).
4. **Búsqueda con límites de palabra (`(?<!\w)pieza(?!\w)`):**
   Se comprueba qué piezas aparecen como palabra o frase completa (evitando falsos positivos como encontrar `"8"` dentro de `"18"`):
   - `"poke ball"` → **encontrada** ✔
   - `"super ball"` → **encontrada** ✔
   - `"ultra ball"` → **no encontrada** ✘
5. **Cálculo final:**
   $$\text{recall\_contexto} = \frac{\text{piezas encontradas}}{\text{total de piezas}} = \frac{2}{3} \approx 0.667$$

### ¿Es `recall_contexto` siempre `>= acierto_sparql`?
- **Pregunta a pregunta (no booleanas): SÍ, siempre.** Si `acierto_sparql == 1`, todas las filas de la respuesta esperada están en `result.rows`, y como `result.rows` se incluye en el texto donde busca `recall_contexto`, entonces `recall_contexto` vale `1.0`. En cambio, cuando `acierto_sparql == 0`, todavía pueden aparecer parte o todas las piezas en el contexto (por ejemplo por una consulta SPARQL parcial o por el recuperador vectorial), haciendo `recall_contexto > acierto_sparql`.
- **Matiz en la media global:** las preguntas **booleanas (`ASK`)** sí cuentan en `acierto_sparql` (`sí`/`no`), pero se excluyen (`NaN`) de `recall_contexto` porque buscar `"sí"` o `"no"` en texto libre generaría falsos positivos. Por eso, en el caso extremo de una política que solo acertara booleanas y fallara todas las demás, la media agregada de `acierto_sparql` podría superar a la de `recall_contexto`.

---

## Qué esperar de cada metodología

Los rangos orientativos siguientes corresponden a un benchmark variado de ~50 preguntas con original + paráfrasis (combinando preguntas simples, listas, recuentos, agregaciones, multi-salto, comparaciones y booleanas) sobre nuestro grafo Pokémon sin LLM:

### 1. Solo SPARQL por reglas (`sparql_rules_only`)
- **Esperable (sin LLM):** `cubre_sparql` y `cobertura_respuesta` moderados (**~0.55–0.70**), `acierto_sparql` en torno a **0.35–0.50** (porque las plantillas deterministas fallan en multi-salto complejo, `GROUP BY` y paráfrasis con sinónimos), `recall_contexto` de **~0.40–0.55**, **`n_contexto_medio` muy bajo (~3–5 elementos)** y latencia de **~25–35 ms**.
- **Cuando se active el LLM (`rules_then_llm` / `llm_only`):** deberían subir claramente `cubre_sparql` (~0.85–0.95) y `acierto_sparql` (~0.65–0.85), especialmente en `multi-salto`, `agregación` y paráfrasis, a costa de aumentar `ms_medio` por la llamada a la API.

### 2. Solo Vectorial (`vector_tfidf_balanced`)
- **Esperable:** `cobertura_respuesta = 1.0` (siempre devuelve hechos), `cubre_sparql = 0.0` y `acierto_sparql = 0.0` (**es lo normal**, ya que no ejecuta SPARQL), `recall_contexto` en torno a **0.45–0.55**, `ms_medio` muy bajo (**~10–15 ms** con TF-IDF) y **`n_contexto_medio` alto (~25–30 elementos)** al recuperar un subgrafo entero.
- **Por qué `recall_contexto` suele quedarse en torno a ~0.50:** en preguntas de `recuento` (`COUNT`) o `agregación` (`GROUP BY`), el número exacto (p. ej. `12` o `191`) **no existe como tripleta** en el grafo, así que ningún recuperador vectorial puede encontrar ese número literalmente en el texto; ahí es donde brilla SPARQL.
- **Con embeddings neuronales (`sentence_transformer`):** debería mejorar `recall_contexto` (+5–15 puntos) en paráfrasis con vocabulario distinto al del grafo (p. ej. *"daño base"* vs. *"potencia"*).

### 3. Híbrido secuencial (`hybrid_sparql_then_vector`)
- **Esperable:** el **mejor equilibrio global**: mantiene el `acierto_sparql` exacto (~0.35–0.50 sin LLM), sube `cobertura_respuesta` a **1.0** gracias al fallback vectorial, alcanza un **`recall_contexto` de ~0.55–0.65** (superando tanto a SPARQL solo como a vectorial solo y manteniéndose estable en paráfrasis), con un **`n_contexto_medio` moderado (~12–16 elementos)** y latencia de **~30–40 ms**.

### 4. Híbrido paralelo (`hybrid_parallel_merge`)
- **Esperable:** ofrece un `recall_contexto` similar o ligeramente superior al secuencial (**~0.58–0.65**), con mayor redundancia de respaldo cuando un LLM redactará la respuesta final, pero a cambio de **mayor `n_contexto_medio` (~18–24 elementos)** y **mayor `ms_medio` (~45–60 ms)** al ejecutar ambos motores en todas las preguntas.

> **Nota sobre redacción original vs. paráfrasis:** `evaluate_config()` evalúa **ambas variantes** (`pregunta` y `parafrasis`) para cada entrada del YAML. `summarize_by_config(df)` muestra la media conjunta, y `summarize_by_variant(df)` desglosa por separado el rendimiento en redacción original frente a paráfrasis.
