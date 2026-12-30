# `graphrag/domain/` — Estructuras de datos y contratos comunes

Esta carpeta agrupa las entidades de dominio (`@dataclass`) que circulan entre todos los subsistemas del paquete `graphrag/`.

## Propósito y estructura común

Todos los scripts siguen la misma filosofía:
- **Una clase por fichero**, con tipado estricto y sin acoplamiento a detalles de implementación externos.
- **Contratos de entrada/salida compartidos**: tanto `SPARQLRetriever` como `VectorialRetriever` y `GraphRAGManager` devuelven exactamente el mismo tipo (`RetrievalResult`), de modo que `GraphRAGChat` y el futuro módulo de evaluación no necesitan conocer qué estrategia interna se ejecutó.
- **Sin lógica de infraestructura**: solo encapsulan datos estructurados y helpers ligeros de consulta/formato sobre esos mismos datos.

## Ficheros incluidos

| Fichero | Clase | Rol en el flujo |
|---|---|---|
| `graph_schema.py` | `GraphSchema` | Fotografía en memoria de la ontología viva del `rdflib.Graph` (prefijos, clases, `subClassOf`, propiedades, dominios, rangos, etiquetas e instancias). Asume grafo estático tras la carga. |
| `fact.py` | `Fact` | Tripleta RDF verbalizada `(text, subject, predicate, obj)` producida por `TripleVerbalizer` e indexada por `VectorialRetriever`. |
| `validation_result.py` | `ValidationResult` | Diagnóstico devuelto por `SPARQLValidator` (`is_valid`, `errors`, `warnings`, `normalized_query`, `query_type`). |
| `retrieval_result.py` | `RetrievalResult` | Contrato unificado de recuperación (`strategy_used`, `rows`, `facts`, `provenance`, `sparql_query`, `validation`, `elapsed_ms`, `metadata`). |
| `chat_response.py` | `ChatResponse` | Respuesta final producida por `GraphRAGChat`, incluyendo texto legible, procedencia y trazabilidad completa del `RetrievalResult`. |
