"""Validador exhaustivo de seguridad, sintaxis y esquema para consultas SPARQL."""

from __future__ import annotations

import re

from pyparsing import ParseException
from rdflib import OWL, RDF, RDFS, URIRef
from rdflib.plugins.sparql.parser import parseQuery

from graphrag.config.sparql_validator_config import SPARQLValidatorConfig
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.validation_result import ValidationResult


class SPARQLValidator:
    """Valida la seguridad, sintaxis e integridad semántica de consultas SPARQL.

    Actúa como cortafuegos obligatorio antes de ejecutar cualquier consulta
    (ya proceda de reglas o de un LLM) sobre el ``rdflib.Graph``. Comprueba:
      1. Saneamiento básico (no vacía, longitud máxima, sin caracteres de control).
      2. Seguridad de solo lectura (bloqueo de SPARQL Update y ``SERVICE``).
      3. Whitelist de tipo de consulta (``SELECT`` / ``ASK``).
      4. Declaración e inyección automática de prefijos.
      5. Parseo sintáctico real con ``rdflib.plugins.sparql.parser.parseQuery``.
      6. Validación semántica contra ``GraphSchema`` (clases, propiedades,
         compatibilidad de dominio e instancias conocidas).
      7. Integridad estructural (``WHERE`` no vacío, variables proyectadas ligadas)
         y normalización de ``LIMIT``.

    Attributes:
        schema: Esquema vivo del grafo RDF contra el que se validan URIs y prefijos.
        config: Parámetros que activan/desactivan cada comprobación.
    """

    # Palabras reservadas de SPARQL Update prohibidas en modo solo lectura.
    _FORBIDDEN_WRITE_KEYWORDS: tuple[str, ...] = (
        "INSERT",
        "DELETE",
        "LOAD",
        "CLEAR",
        "DROP",
        "CREATE",
        "COPY",
        "MOVE",
        "ADD",
        "MODIFY",
        "WITH",
    )

    # Propiedades RDF/RDFS/OWL estándar permitidas en cualquier consulta legítima.
    _STANDARD_ALLOWED_PREDICATES: set[URIRef] = {
        RDF.type,
        RDFS.label,
        RDFS.subClassOf,
        RDFS.comment,
        RDFS.domain,
        RDFS.range,
        OWL.sameAs,
        OWL.equivalentClass,
        OWL.equivalentProperty,
    }

    # Prefijos propios de la ontología Pokémon cuya existencia se exige en GraphSchema.
    _ONTOLOGY_PREFIXES: tuple[str, ...] = ("local", "pok", "mipok", "bulb")

    schema: GraphSchema
    config: SPARQLValidatorConfig

    def __init__(
        self,
        schema: GraphSchema,
        config: SPARQLValidatorConfig | None = None,
    ) -> None:
        """Inicializa el validador con el esquema del grafo y su configuración.

        Args:
            schema: Instancia de ``GraphSchema`` del grafo objetivo.
            config: Configuración de validaciones. Si se omite, usa valores seguros.
        """
        self.schema = schema
        self.config = config if config is not None else SPARQLValidatorConfig()

    def validate(self, raw_query: str) -> ValidationResult:
        """Ejecuta toda la batería de comprobaciones sobre una consulta SPARQL.

        Args:
            raw_query: Consulta SPARQL en bruto (con o sin bloques Markdown/PREFIX).

        Returns:
            ``ValidationResult`` con errores, avisos y consulta normalizada si es válida.
        """
        errors: list[str] = []
        warnings: list[str] = []

        # Paso 1: Saneamiento básico y comprobación de tamaño/caracteres.
        cleaned_query = self._clean_raw_query(raw_query)
        if not cleaned_query:
            return ValidationResult(
                is_valid=False,
                errors=["La consulta SPARQL está vacía."],
            )

        if len(cleaned_query) > self.config.max_query_length:
            errors.append(
                f"La consulta supera la longitud máxima permitida "
                f"({len(cleaned_query)} > {self.config.max_query_length} caracteres)."
            )

        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", cleaned_query):
            errors.append("La consulta contiene caracteres de control no permitidos.")

        # Eliminamos comentarios y literales entrecomillados para inspeccionar palabras clave
        # sin falsos positivos (p. ej. un literal que contenga la palabra 'DELETE').
        scrubbed = self._strip_comments_and_literals(cleaned_query)

        # Paso 2: Seguridad de solo lectura y bloqueo de consultas federadas.
        if self.config.check_read_only:
            self._check_read_only(scrubbed, errors)

        if self.config.block_federated_service:
            if re.search(r"\bSERVICE\b", scrubbed, flags=re.IGNORECASE):
                errors.append(
                    "Cláusula SERVICE bloqueada: no se permiten consultas federadas externas."
                )

        # Paso 3: Detectar y verificar el tipo de consulta (SELECT / ASK / etc.).
        query_type = self._detect_query_type(scrubbed)
        if query_type is None:
            errors.append(
                "No se detectó un tipo de consulta SPARQL válido (SELECT, ASK, CONSTRUCT o DESCRIBE)."
            )
        elif query_type not in self.config.allowed_query_types:
            errors.append(
                f"Tipo de consulta {query_type!r} no permitido. "
                f"Permitidos: {self.config.allowed_query_types}."
            )

        # Paso 4: Prefijos (inyección automática + verificación de prefijos declarados).
        query_with_prefixes = self._prepare_prefixes(cleaned_query)
        if self.config.check_prefixes:
            self._check_prefixes(query_with_prefixes, errors)

        # Paso 5: Normalización opcional de LIMIT en consultas SELECT.
        normalized_query = self._enforce_limit(
            query_with_prefixes, query_type, warnings
        )

        # Paso 6: Validación sintáctica real con el parser de rdflib.
        if self.config.check_syntax:
            self._check_syntax(normalized_query, errors)

        # Paso 7: Integridad estructural (WHERE no vacío y variables proyectadas ligadas).
        if not errors:
            self._check_where_clause(scrubbed, errors)
            if self.config.check_projected_variables and query_type == "SELECT":
                self._check_projected_variables(scrubbed, errors)

        # Paso 8: Validación semántica contra el esquema del grafo (clases, predicados, etc.).
        if self.config.check_schema and not errors:
            self._check_schema_terms(scrubbed, errors, warnings)

        # Si strict_warnings está activo, cualquier aviso invalida la consulta.
        if self.config.strict_warnings and warnings:
            errors.extend(f"[strict_warning] {w}" for w in warnings)

        is_valid = len(errors) == 0
        return ValidationResult(
            is_valid=is_valid,
            errors=errors,
            warnings=warnings,
            normalized_query=normalized_query if is_valid else None,
            query_type=query_type,
        )

    @staticmethod
    def _clean_raw_query(raw_query: str) -> str:
        """Elimina envoltorios Markdown (```sparql ... ```) y espacios sobrantes."""
        if not isinstance(raw_query, str):
            return ""
        text = raw_query.strip()
        fenced = re.search(r"```(?:sparql)?\s*(.*?)```", text, flags=re.DOTALL | re.IGNORECASE)
        if fenced:
            text = fenced.group(1).strip()
        return text

    @staticmethod
    def _strip_comments_and_literals(query: str) -> str:
        """Elimina comentarios ``#...`` y literales entrecomillados para análisis léxico seguro."""
        # Primero reemplazamos literales entre comillas dobles o simples por "".
        no_literals = re.sub(r'"(?:\\.|[^"\\])*"', '""', query)
        no_literals = re.sub(r"'(?:\\.|[^'\\])*'", "''", no_literals)
        # Luego eliminamos comentarios de línea que comienzan por #.
        no_comments = re.sub(r"#[^\n]*", "", no_literals)
        return no_comments

    def _check_read_only(self, scrubbed_query: str, errors: list[str]) -> None:
        """Comprueba que la consulta no contenga operaciones de escritura SPARQL Update."""
        for keyword in self._FORBIDDEN_WRITE_KEYWORDS:
            if re.search(rf"\b{keyword}\b", scrubbed_query, flags=re.IGNORECASE):
                errors.append(
                    f"Operación de modificación prohibida detectada: {keyword}."
                )

    @staticmethod
    def _detect_query_type(scrubbed_query: str) -> str | None:
        """Extrae la cláusula principal de la consulta ignorando declaraciones PREFIX/BASE."""
        without_headers = re.sub(
            r"(?im)^\s*(?:PREFIX\s+\w*:\s*<[^>]+>|BASE\s+<[^>]+>)\s*",
            "",
            scrubbed_query,
        ).strip()
        match = re.match(
            r"\b(SELECT|ASK|CONSTRUCT|DESCRIBE)\b",
            without_headers,
            flags=re.IGNORECASE,
        )
        return match.group(1).upper() if match else None

    def _prepare_prefixes(self, query: str) -> str:
        """Inyecta declaraciones ``PREFIX`` del ``GraphSchema`` usadas en la consulta."""
        if not self.config.auto_inject_prefixes:
            return query

        scrubbed = self._strip_comments_and_literals(query)
        declared = set(
            re.findall(r"(?i)\bPREFIX\s+([A-Za-z_][\w-]*)\s*:", scrubbed)
        )
        body = re.sub(r"(?im)^\s*PREFIX\s+.*$", "", scrubbed)
        body = re.sub(r"<[^>]*>", "", body)
        used_prefixes = set(re.findall(r"\b([A-Za-z_][\w-]*):[\w-]+", body))

        missing_lines = [
            f"PREFIX {prefix}: <{namespace}>"
            for prefix, namespace in sorted(self.schema.prefixes.items())
            if prefix in used_prefixes and prefix not in declared
        ]
        if not missing_lines:
            return query
        return "\n".join(missing_lines) + "\n" + query

    def _check_prefixes(self, full_query: str, errors: list[str]) -> None:
        """Verifica que todos los prefijos usados en el cuerpo estén declarados."""
        scrubbed = self._strip_comments_and_literals(full_query)
        declared = set(
            re.findall(r"(?i)\bPREFIX\s+([A-Za-z_][\w-]*)\s*:", scrubbed)
        )
        # Eliminamos las líneas PREFIX y URIs completas <http://...> antes de buscar prefijos.
        body = re.sub(r"(?im)^\s*PREFIX\s+.*$", "", scrubbed)
        body = re.sub(r"<[^>]*>", "", body)
        # No incluimos '/' en el nombre local para evaluar ambos lados de un
        # property path (p. ej. rdf:type/rdfs:subClassOf*). Usamos [\w-] para
        # soportar letras acentuadas (p. ej. local:TipoEléctrico, local:Arañazo).
        used_prefixes = set(
            re.findall(r"\b([A-Za-z_][\w-]*):[\w-]+", body)
        )
        # Ignoramos esquemas comunes que pudiesen quedar fuera de <> (http, https, urn).
        ignored = {"http", "https", "urn"}
        undeclared = sorted(used_prefixes - declared - ignored)
        if undeclared:
            errors.append(
                f"Prefijos utilizados sin declarar: {', '.join(undeclared)}."
            )

    def _enforce_limit(
        self,
        query: str,
        query_type: str | None,
        warnings: list[str],
    ) -> str:
        """Aplica o acota la cláusula ``LIMIT`` en consultas ``SELECT`` si está configurado."""
        if query_type != "SELECT" or self.config.max_limit <= 0:
            return query

        limit_match = re.search(r"\bLIMIT\s+(\d+)\b", query, flags=re.IGNORECASE)
        if limit_match:
            current_limit = int(limit_match.group(1))
            if current_limit > self.config.max_limit:
                warnings.append(
                    f"LIMIT {current_limit} excede el máximo ({self.config.max_limit}); "
                    f"se acota automáticamente."
                )
                return re.sub(
                    r"\bLIMIT\s+\d+\b",
                    f"LIMIT {self.config.max_limit}",
                    query,
                    count=1,
                    flags=re.IGNORECASE,
                )
            return query

        # Si la consulta no tiene LIMIT (y no es puramente un agregado escalar), añadimos tope.
        if not re.search(r"\b(COUNT|SUM|AVG|MIN|MAX)\s*\(", query, flags=re.IGNORECASE):
            return f"{query.rstrip()}\nLIMIT {self.config.max_limit}"
        return query

    @staticmethod
    def _check_syntax(full_query: str, errors: list[str]) -> None:
        """Valida la gramática SPARQL real usando el parser interno de ``rdflib``."""
        try:
            parseQuery(full_query)
        except ParseException as exc:
            errors.append(
                f"Error de sintaxis SPARQL (línea {exc.lineno}, col {exc.col}): {exc.msg}"
            )
        except Exception as exc:  # pragma: no cover - red de seguridad adicional
            errors.append(f"Error al parsear la consulta SPARQL: {exc}")

    @staticmethod
    def _check_where_clause(scrubbed_query: str, errors: list[str]) -> None:
        """Comprueba que exista un bloque ``{ ... }`` no vacío en el cuerpo."""
        brace_match = re.search(r"\{(.*)\}", scrubbed_query, flags=re.DOTALL)
        if not brace_match or not brace_match.group(1).strip():
            errors.append("La consulta no contiene un patrón de grafo válido en WHERE.")

    @staticmethod
    def _check_projected_variables(scrubbed_query: str, errors: list[str]) -> None:
        """Verifica que toda variable proyectada en ``SELECT`` aparezca ligada en ``WHERE``."""
        header_match = re.search(
            r"\bSELECT\b(?:\s+DISTINCT|\s+REDUCED)?(.*?)\bWHERE\b",
            scrubbed_query,
            flags=re.IGNORECASE | re.DOTALL,
        )
        if not header_match:
            return

        select_clause = header_match.group(1)
        if "*" in select_clause:
            return

        # Variables alias de expresiones tipo (COUNT(?x) AS ?total) están definidas en el SELECT.
        alias_vars = set(
            re.findall(r"\bAS\s+\?([A-Za-z_]\w*)", select_clause, flags=re.IGNORECASE)
        )
        # Eliminamos expresiones entre paréntesis para quedarnos con las variables proyectadas.
        outside_parens = re.sub(r"\([^)]*\)", "", select_clause)
        projected_vars = set(re.findall(r"\?([A-Za-z_]\w*)", outside_parens))

        where_pos = header_match.end()
        where_body = scrubbed_query[where_pos:]
        bound_vars = set(re.findall(r"\?([A-Za-z_]\w*)", where_body)) | alias_vars

        unbound = sorted(projected_vars - bound_vars)
        if unbound:
            errors.append(
                "Variables proyectadas en SELECT que no aparecen en WHERE: "
                + ", ".join(f"?{v}" for v in unbound)
            )

    def _check_schema_terms(
        self,
        scrubbed_query: str,
        errors: list[str],
        warnings: list[str],
    ) -> None:
        """Valida clases, predicados, dominios e instancias nombradas frente a ``GraphSchema``."""
        where_match = re.search(r"\{(.*)\}", scrubbed_query, flags=re.DOTALL)
        if not where_match:
            return
        where_body = where_match.group(1)

        # 1. Extraemos pares (variable/sujeto, clase) de patrones 'X a pref:Clase' o 'rdf:type'.
        typed_vars: dict[str, set[URIRef]] = {}
        class_patterns = re.findall(
            r"(\?[A-Za-z_]\w*|<[^>]+>|[A-Za-z_][\w-]*:[\w-]+)\s+"
            r"(?:a|rdf:type(?:/rdfs:subClassOf\*)?)\s+"
            r"([A-Za-z_][\w-]*:[\w-]+)",
            where_body,
        )
        for subject_token, class_token in class_patterns:
            prefix = class_token.split(":", maxsplit=1)[0]
            if prefix not in self._ONTOLOGY_PREFIXES:
                continue
            class_uri = self.schema.expand_prefixed_name(class_token)
            if class_uri is None or class_uri not in self.schema.classes:
                errors.append(
                    f"La clase '{class_token}' no existe en la ontología del grafo."
                )
            elif subject_token.startswith("?"):
                typed_vars.setdefault(subject_token, set()).add(class_uri)

        # 2. Extraemos predicados en patrones de tripleta 'S pred O' y '; pred O',
        # soportando sujetos escritos como variable, nombre con prefijo o IRI <...>.
        predicate_patterns = re.findall(
            r"(?:(?:\?[A-Za-z_]\w*|<[^>]+>|[A-Za-z_][\w-]*:[\w-]+)|;)\s+"
            r"([A-Za-z_][\w-]*:[\w-]+)\s+"
            r"(?:\?[A-Za-z_]\w*|<[^>]+>|[A-Za-z_][\w-]*:[\w-]+|\"\"|\'\'|\d)",
            where_body,
        )
        valid_properties = self.schema.all_properties | self._STANDARD_ALLOWED_PREDICATES
        for pred_token in predicate_patterns:
            prefix = pred_token.split(":", maxsplit=1)[0]
            if prefix not in self._ONTOLOGY_PREFIXES:
                continue
            pred_uri = self.schema.expand_prefixed_name(pred_token)
            if pred_uri is None or pred_uri not in valid_properties:
                errors.append(
                    f"La propiedad '{pred_token}' no existe en la ontología del grafo."
                )

        # 3. Compatibilidad básica de rdfs:domain para variables con tipo explícito.
        if self.config.check_domain_compatibility and typed_vars:
            var_pred_pairs = re.findall(
                r"(\?[A-Za-z_]\w*)\s+([A-Za-z_][\w-]*:[A-Za-z0-9_-]+)\s+",
                where_body,
            )
            for var_name, pred_token in var_pred_pairs:
                if var_name not in typed_vars:
                    continue
                pred_uri = self.schema.expand_prefixed_name(pred_token)
                if pred_uri is None or pred_uri not in self.schema.domains:
                    continue
                allowed_domains = self.schema.domains[pred_uri]
                var_ancestors: set[URIRef] = set()
                for cls_uri in typed_vars[var_name]:
                    var_ancestors |= self.schema.get_ancestors(cls_uri)
                if not (var_ancestors & allowed_domains):
                    warnings.append(
                        f"Posible incompatibilidad de dominio: {var_name} usa "
                        f"'{pred_token}', cuyo dominio esperado es "
                        f"{[self.schema.get_label(d) for d in allowed_domains]}."
                    )

        # 4. Aviso si se referencia una instancia local (prefijada o IRI completa)
        # que no existe en el grafo actual.
        if self.config.check_known_instances and self.schema.instance_uris:
            body_without_iris = re.sub(r"<[^>]*>", "", where_body)
            all_prefixed = set(
                re.findall(r"\b([A-Za-z_][\w-]*:[\w-]+)\b", body_without_iris)
            )
            for token in sorted(all_prefixed):
                prefix = token.split(":", maxsplit=1)[0]
                if prefix != "local":
                    continue
                uri = self.schema.expand_prefixed_name(token)
                if uri is None:
                    continue
                if uri not in self.schema.ontology_terms and uri not in self.schema.instance_uris:
                    warnings.append(
                        f"La instancia '{token}' no aparece en el grafo actual."
                    )

            local_ns = self.schema.prefixes.get("local")
            if local_ns is not None:
                local_base = str(local_ns)
                for iri_str in sorted(set(re.findall(r"<([^>]+)>", where_body))):
                    if not iri_str.startswith(local_base):
                        continue
                    uri = URIRef(iri_str)
                    if uri not in self.schema.ontology_terms and uri not in self.schema.instance_uris:
                        warnings.append(
                            f"La instancia '<{iri_str}>' no aparece en el grafo actual."
                        )
