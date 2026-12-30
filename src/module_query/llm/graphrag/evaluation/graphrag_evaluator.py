"""Evaluador reproducible de políticas GraphRAG sobre benchmarks YAML (Apartado E)."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, fields
from pathlib import Path
from typing import Any

import pandas as pd
import yaml
from rdflib import Graph

from graphrag.config.graphrag_config import GraphRAGConfig
from graphrag.config.verbalizer_config import VerbalizerConfig
from graphrag.domain.fact import Fact
from graphrag.domain.graph_schema import GraphSchema
from graphrag.domain.retrieval_result import RetrievalResult
from graphrag.evaluation.evaluation_question import EvaluationQuestion
from graphrag.evaluation.evaluation_record import EvaluationRecord
from graphrag.orchestration.graphrag_manager import GraphRAGManager
from graphrag.verbalization.triple_verbalizer import TripleVerbalizer


class GraphRAGEvaluator:
    """Ejecuta y compara múltiples configuraciones JSON sobre un benchmark YAML.

    Reutiliza un único ``GraphSchema`` y los hechos verbalizados ``facts`` entre
    todas las configuraciones para agilizar la evaluación en lote, persiste los
    resultados en ``out/`` en formato CSV y ofrece agregaciones por política y
    por tipo de pregunta.

    Attributes:
        graph: Grafo RDF evaluado.
        schema: Esquema vivo del grafo.
        facts: Hechos verbalizados compartidos por defecto entre configuraciones.
    """

    graph: Graph
    schema: GraphSchema
    facts: list[Fact]
    _facts_cache: dict[str, list[Fact]]

    def __init__(
        self,
        graph: Graph,
        schema: GraphSchema | None = None,
        facts: list[Fact] | None = None,
    ) -> None:
        """Inicializa el evaluador sobre el grafo RDF de Pokémon.

        Args:
            graph: Grafo RDF poblado.
            schema: ``GraphSchema`` precalculado opcional.
            facts: Lista de ``Fact`` precalculada para la configuración por defecto
                del verbalizador. Si un JSON evaluado usa una ``VerbalizerConfig``
                distinta, se re-verbaliza automáticamente y se cachea por separado.
        """
        self.graph = graph
        self.schema = schema if schema is not None else GraphSchema.from_graph(graph)
        default_key = self._verbalizer_cache_key(VerbalizerConfig())
        if facts is not None:
            self.facts = facts
        else:
            self.facts = TripleVerbalizer(schema=self.schema).verbalize_graph(graph)
        self._facts_cache = {default_key: self.facts}

    @staticmethod
    def _verbalizer_cache_key(config: VerbalizerConfig) -> str:
        """Genera una clave determinista para cachear hechos por configuración verbalizer."""
        return json.dumps(asdict(config), sort_keys=True, ensure_ascii=False)

    def _get_facts_for_config(self, config: VerbalizerConfig) -> list[Fact]:
        """Devuelve hechos cacheados para ``config`` o verbaliza si es una variante nueva."""
        key = self._verbalizer_cache_key(config)
        if key not in self._facts_cache:
            self._facts_cache[key] = TripleVerbalizer(
                schema=self.schema,
                config=config,
            ).verbalize_graph(self.graph)
        return self._facts_cache[key]

    def load_questions(self, yaml_path: str | Path) -> list[EvaluationQuestion]:
        """Carga las preguntas desde YAML y ejecuta sus consultas SPARQL de referencia.

        Args:
            yaml_path: Ruta al fichero YAML de evaluación (formato ``prefijos`` + ``preguntas``).

        Returns:
            Lista de ``EvaluationQuestion`` con el campo ``respuesta_esperada`` calculado.
        """
        path = Path(yaml_path)
        payload: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        prefixes = str(payload.get("prefijos", "")).strip()
        raw_questions = payload.get("preguntas") or []

        questions: list[EvaluationQuestion] = []
        seen_ids: set[str] = set()
        for item in raw_questions:
            question_id = str(item["id"]).strip()
            if question_id in seen_ids:
                raise ValueError(
                    f"ID de pregunta duplicado en {path}: {question_id!r}."
                )
            seen_ids.add(question_id)

            sparql_raw = item.get("sparql")
            sparql_str = str(sparql_raw).strip() if sparql_raw else None
            parafrasis_raw = item.get("parafrasis")
            parafrasis_str = (
                str(parafrasis_raw).strip()
                if parafrasis_raw is not None and str(parafrasis_raw).strip()
                else None
            )
            try:
                respuesta_esperada = (
                    self._execute_reference_sparql(prefixes, sparql_str)
                    if sparql_str
                    else None
                )
            except Exception as exc:
                raise ValueError(
                    f"Error ejecutando SPARQL de referencia en {question_id!r}: {exc}"
                ) from exc

            questions.append(
                EvaluationQuestion(
                    id=question_id,
                    tipo=str(item["tipo"]),
                    pregunta=str(item["pregunta"]),
                    parafrasis=parafrasis_str,
                    sparql=sparql_str,
                    respuesta_esperada=respuesta_esperada,
                )
            )
        return questions

    def evaluate_config(
        self,
        config_path: str | Path,
        questions: Sequence[EvaluationQuestion],
        verbose: bool = False,
    ) -> list[EvaluationRecord]:
        """Evalúa una configuración JSON sobre todas las preguntas y paráfrasis.

        Respeta la sección ``verbalizer`` propia de cada JSON (cacheando por
        configuración para no re-verbalizar innecesariamente).

        Args:
            config_path: Ruta al fichero JSON de política GraphRAG.
            questions: Preguntas cargadas mediante ``load_questions``.
            verbose: Si es ``True``, imprime progreso por pregunta (útil en LLM).

        Returns:
            Lista de ``EvaluationRecord`` (uno por variante presente en cada pregunta).
        """
        config = GraphRAGConfig.from_json(config_path)
        facts_for_config = self._get_facts_for_config(config.verbalizer)
        manager = GraphRAGManager(
            graph=self.graph,
            config=config,
            schema=self.schema,
            facts=facts_for_config,
        )
        config_name = manager.config.name
        uses_llm = config.llm.provider != "disabled" and config.sparql.mode != "rules_only" and config.manager.policy != "vector_only"
        total_items = sum(1 + (1 if q.parafrasis else 0) for q in questions)
        done = 0
        if verbose:
            print(
                f"\n[EVAL] Iniciando '{config_name}' "
                f"(policy={config.manager.policy}, sparql={config.sparql.mode}, "
                f"vector={config.vector.backend}, llm={config.llm.provider}) "
                f"— {total_items} ejecuciones...",
                flush=True,
            )

        records: list[EvaluationRecord] = []

        for question in questions:
            variants: list[tuple[str, str]] = [("pregunta", question.pregunta)]
            if question.parafrasis:
                variants.append(("parafrasis", question.parafrasis))

            for variante, text in variants:
                done += 1
                result = manager.retrieve(text)
                record = self._score_result(
                    config_name=config_name,
                    question=question,
                    variante=variante,
                    result=result,
                )
                records.append(record)
                if verbose and (uses_llm or done == total_items or done % 20 == 0):
                    ok_str = (
                        "✔"
                        if record.acierto_sparql is True
                        else ("✘" if record.acierto_sparql is False else "—")
                    )
                    llm_info = (
                        f" | llm={record.llm_sparql_ms:.0f}ms ({record.llm_intentos} int)"
                        if record.llm_invocado
                        else ""
                    )
                    print(
                        f"  [{done:3d}/{total_items}] {record.question_id} ({variante[:4]}) "
                        f"| ruta={record.ruta_efectiva:15s} | sparql={ok_str} "
                        f"| motivo={record.motivo_fallo_sparql:20s} "
                        f"| {record.elapsed_ms:7.1f}ms{llm_info}",
                        flush=True,
                    )
        return records

    def evaluate_configs(
        self,
        config_paths: Sequence[str | Path],
        questions: Sequence[EvaluationQuestion],
        verbose: bool = False,
    ) -> pd.DataFrame:
        """Evalúa varias configuraciones JSON y devuelve un ``DataFrame`` unificado.

        Lanza ``ValueError`` si dos ficheros JSON comparten el mismo atributo
        ``name`` para evitar que sus métricas se mezclen silenciosamente.

        Args:
            config_paths: Secuencia de rutas a ficheros JSON de políticas.
            questions: Lista de preguntas de evaluación con su ``respuesta_esperada``.
            verbose: Si es ``True``, muestra progreso en tiempo real.

        Returns:
            ``pandas.DataFrame`` con una fila por ``(config, pregunta, variante)``.
        """
        seen_names: set[str] = set()
        all_records: list[dict[str, Any]] = []
        for idx, cfg_path in enumerate(config_paths, start=1):
            if verbose:
                print(
                    f"\n=== [{idx}/{len(config_paths)}] Config: {cfg_path} ===",
                    flush=True,
                )
            records = self.evaluate_config(cfg_path, questions, verbose=verbose)
            if records:
                cfg_name = records[0].config_name
                if cfg_name in seen_names:
                    raise ValueError(
                        f"Nombre de configuración duplicado en evaluación: {cfg_name!r} "
                        f"({cfg_path}). Asigna un 'name' único a cada JSON."
                    )
                seen_names.add(cfg_name)
                all_records.extend(record.to_dict() for record in records)

        columns = [f.name for f in fields(EvaluationRecord)]
        return pd.DataFrame(all_records, columns=columns)

    @staticmethod
    def save_results(df: pd.DataFrame, output_path: str | Path) -> Path:
        """Guarda los resultados de evaluación en disco en formato CSV.

        Args:
            df: ``DataFrame`` devuelto por ``evaluate_configs``.
            output_path: Ruta destino (p. ej. ``out/evaluacion_resultados.csv``).

        Returns:
            Ruta ``Path`` del fichero generado.
        """
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(path, index=False, encoding="utf-8")
        return path

    @staticmethod
    def load_results(output_path: str | Path) -> pd.DataFrame:
        """Carga un ``DataFrame`` de resultados previamente guardado en ``out/``."""
        return pd.read_csv(Path(output_path), encoding="utf-8")

    @staticmethod
    def _coerce_bool_numeric(series: pd.Series) -> pd.Series:
        """Convierte booleanos (o cadenas ``'True'``/``'False'`` de CSV) a float ``0.0``/``1.0``."""
        mapped = series.map(
            lambda v: 1.0
            if v is True or str(v).strip().lower() == "true"
            else (0.0 if v is False or str(v).strip().lower() == "false" else v)
        )
        return pd.to_numeric(mapped, errors="coerce")

    @classmethod
    def _ensure_ab_columns(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Asegura compatibilidad hacia atrás con CSV antiguos sin columnas A/B."""
        out = df.copy()
        if "ruta_efectiva" not in out.columns:
            out["ruta_efectiva"] = out["strategy_used"].map(cls._normalize_route)
        if "fallback_activado" not in out.columns:
            out["fallback_activado"] = out["strategy_used"].astype(str).str.startswith("hybrid:fallback")
        if "llm_invocado" not in out.columns:
            out["llm_invocado"] = (
                pd.to_numeric(out.get("llm_sparql_ms", 0.0), errors="coerce").fillna(0.0) > 0
            )
        if "llm_intentos" not in out.columns:
            out["llm_intentos"] = out["llm_invocado"].astype(int)
        if "ejecuta_sin_error" not in out.columns:
            out["ejecuta_sin_error"] = cls._coerce_bool_numeric(out["cubre_sparql"]).fillna(0.0) > 0
        if "motivo_fallo_sparql" not in out.columns:
            out["motivo_fallo_sparql"] = "not_applicable"
        return out

    @classmethod
    def summarize_by_config(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Resume métricas medias y de enrutamiento/latencia por configuración."""
        non_global = cls._ensure_ab_columns(df[df["tipo"] != "global"])
        non_global["acierto_sparql"] = cls._coerce_bool_numeric(
            non_global["acierto_sparql"]
        )
        non_global["recall_contexto"] = pd.to_numeric(
            non_global["recall_contexto"], errors="coerce"
        )
        non_global["fallback_activado"] = cls._coerce_bool_numeric(
            non_global["fallback_activado"]
        ).fillna(0.0)
        non_global["llm_invocado"] = cls._coerce_bool_numeric(
            non_global["llm_invocado"]
        ).fillna(0.0)
        non_global["llm_intentos"] = pd.to_numeric(
            non_global["llm_intentos"], errors="coerce"
        ).fillna(0.0)
        if "llm_sparql_ms" not in non_global.columns:
            non_global["llm_sparql_ms"] = 0.0
        non_global["llm_sparql_ms"] = pd.to_numeric(
            non_global["llm_sparql_ms"], errors="coerce"
        ).fillna(0.0)
        summary = (
            non_global.groupby("config_name", sort=False)
            .agg(
                cobertura_respuesta=("has_results", "mean"),
                cubre_sparql=("cubre_sparql", "mean"),
                acierto_sparql=("acierto_sparql", "mean"),
                recall_contexto=("recall_contexto", "mean"),
                tasa_fallback=("fallback_activado", "mean"),
                llm_invocado_pct=("llm_invocado", "mean"),
                llm_intentos_medio=("llm_intentos", "mean"),
                n_contexto_medio=("n_contexto", "mean"),
                ms_medio=("elapsed_ms", "mean"),
                p50_ms=("elapsed_ms", lambda s: float(s.quantile(0.50))),
                p95_ms=("elapsed_ms", lambda s: float(s.quantile(0.95))),
                llm_sparql_ms_medio=("llm_sparql_ms", "mean"),
            )
            .reset_index()
        )
        return summary.round(3)

    @classmethod
    def summarize_by_route(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Desglosa cobertura y acierto SPARQL por configuración y ruta efectiva (Bloque A)."""
        non_global = cls._ensure_ab_columns(df[df["tipo"] != "global"])
        non_global["acierto_sparql"] = cls._coerce_bool_numeric(
            non_global["acierto_sparql"]
        )
        non_global["recall_contexto"] = pd.to_numeric(
            non_global["recall_contexto"], errors="coerce"
        )
        totals = non_global.groupby("config_name")["question_id"].transform("count")
        non_global["_total_cfg"] = totals
        summary = (
            non_global.groupby(["config_name", "ruta_efectiva"], sort=False)
            .agg(
                n_casos=("question_id", "count"),
                pct_casos=("_total_cfg", lambda s: len(s) / float(s.iloc[0])),
                acierto_sparql=("acierto_sparql", "mean"),
                recall_contexto=("recall_contexto", "mean"),
                ms_medio=("elapsed_ms", "mean"),
                llm_sparql_ms_medio=("llm_sparql_ms", "mean"),
            )
            .reset_index()
        )
        return summary.round(3)

    @classmethod
    def summarize_sparql_failures(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Resume la distribución de motivos de acierto/fallo SPARQL por configuración (Bloque B)."""
        non_global = cls._ensure_ab_columns(df[df["tipo"] != "global"])
        non_global = non_global[non_global["motivo_fallo_sparql"] != "not_applicable"].copy()
        if non_global.empty:
            return pd.DataFrame(columns=["config_name", "motivo_fallo_sparql", "n_casos"])
        summary = (
            non_global.groupby(["config_name", "motivo_fallo_sparql"], sort=False)
            .agg(n_casos=("question_id", "count"))
            .reset_index()
        )
        return summary

    @classmethod
    def summarize_by_type(
        cls,
        df: pd.DataFrame,
        config_name: str | None = None,
    ) -> pd.DataFrame:
        """Resume acierto SPARQL y recall de contexto por tipo de pregunta."""
        subset = df[df["tipo"] != "global"].copy()
        if config_name is not None:
            subset = subset[subset["config_name"] == config_name]
        subset["acierto_sparql"] = cls._coerce_bool_numeric(subset["acierto_sparql"])
        subset["recall_contexto"] = pd.to_numeric(
            subset["recall_contexto"], errors="coerce"
        )
        summary = (
            subset.groupby(["config_name", "tipo"], sort=False)
            .agg(
                acierto_sparql=("acierto_sparql", "mean"),
                recall_contexto=("recall_contexto", "mean"),
                n_contexto_medio=("n_contexto", "mean"),
                ms_medio=("elapsed_ms", "mean"),
            )
            .reset_index()
        )
        return summary.round(3)

    @classmethod
    def summarize_by_variant(cls, df: pd.DataFrame) -> pd.DataFrame:
        """Compara el rendimiento entre redacción original (``pregunta``) y ``parafrasis``."""
        non_global = df[df["tipo"] != "global"].copy()
        non_global["acierto_sparql"] = cls._coerce_bool_numeric(
            non_global["acierto_sparql"]
        )
        non_global["recall_contexto"] = pd.to_numeric(
            non_global["recall_contexto"], errors="coerce"
        )
        summary = (
            non_global.groupby(["config_name", "variante"], sort=False)
            .agg(
                cubre_sparql=("cubre_sparql", "mean"),
                acierto_sparql=("acierto_sparql", "mean"),
                recall_contexto=("recall_contexto", "mean"),
                ms_medio=("elapsed_ms", "mean"),
            )
            .reset_index()
        )
        return summary.round(3)

    def _execute_reference_sparql(
        self,
        prefixes: str,
        sparql: str,
    ) -> set[tuple[str, ...]]:
        """Ejecuta una consulta SPARQL de referencia del YAML para obtener la respuesta esperada."""
        full_query = f"{prefixes}\n{sparql}" if prefixes else sparql
        res = self.graph.query(full_query)
        if res.type == "ASK":
            return {("sí",)} if bool(res.askAnswer) else {("no",)}
        return {
            tuple(self.schema.get_label(val) if val is not None else "" for val in row)
            for row in res
        }

    @staticmethod
    def _normalize_route(strategy_used: str) -> str:
        """Normaliza ``strategy_used`` a una categoría de ruta legible (Bloque A)."""
        s = str(strategy_used or "")
        if s.startswith("hybrid:fallback"):
            return "fallback_vector"
        if s.startswith("hybrid:merge"):
            return "parallel_merge"
        if s.startswith("sparql:rules"):
            return "rules"
        if s.startswith("sparql:llm"):
            return "llm"
        if s.startswith("vector:"):
            return "vector_only"
        return "other"

    @staticmethod
    def _classify_sparql_failure(
        result: RetrievalResult,
        cubre_sparql: bool,
        acierto_sparql: bool | None,
    ) -> str:
        """Clasifica el resultado/fallo del pipeline Text2SPARQL (Bloque B)."""
        if str(result.strategy_used or "").startswith("vector:"):
            return "not_applicable"
        if acierto_sparql is True:
            return "ok"
        if cubre_sparql:
            if not result.rows or result.rows == {("",)}:
                return "empty_result"
            return "wrong_result"
        if result.validation is not None and not result.validation.is_valid:
            err_text = " ".join(result.validation.errors).lower()
            if "prohibida" in err_text or "service" in err_text or "bloqueada" in err_text:
                return "forbidden_operation"
            if "sintaxis" in err_text or "syntax" in err_text or "no se detectó" in err_text:
                return "syntax_error"
            if "no existe en la ontología" in err_text or "no pertenece" in err_text:
                return "schema_hallucination"
            if "no aparecen en where" in err_text or "no ligada" in err_text:
                return "unbound_variable"
            return "validation_error"
        if result.sparql_query is None:
            return "no_query"
        return "validation_error"

    def _score_result(
        self,
        config_name: str,
        question: EvaluationQuestion,
        variante: str,
        result: RetrievalResult,
    ) -> EvaluationRecord:
        """Calcula cobertura, acierto SPARQL exacto, recall y métricas A/B."""
        cubre_sparql = result.sparql_query is not None and (
            result.validation is None or result.validation.is_valid
        )
        ejecuta_sin_error = cubre_sparql

        acierto_sparql: bool | None
        if question.respuesta_esperada is None:
            acierto_sparql = None
        elif result.rows is None:
            acierto_sparql = False
        else:
            acierto_sparql = self._normalize_rows(result.rows) == self._normalize_rows(
                question.respuesta_esperada
            )

        recall = (
            self._compute_context_recall(question.respuesta_esperada, result)
            if question.respuesta_esperada is not None
            else None
        )

        llm_attempts = int(result.metadata.get("llm_attempts", 0) or 0)
        llm_ms = float(result.metadata.get("llm_sparql_ms", 0.0) or 0.0)
        llm_invocado = llm_attempts > 0 or llm_ms > 0.0
        ruta_efectiva = self._normalize_route(result.strategy_used)
        fallback_activado = bool(
            result.metadata.get(
                "fallback_triggered",
                str(result.strategy_used).startswith("hybrid:fallback"),
            )
        )
        motivo_fallo = self._classify_sparql_failure(
            result=result,
            cubre_sparql=cubre_sparql,
            acierto_sparql=acierto_sparql,
        )

        return EvaluationRecord(
            config_name=config_name,
            question_id=question.id,
            tipo=question.tipo,
            variante=variante,
            strategy_used=result.strategy_used,
            ruta_efectiva=ruta_efectiva,
            fallback_activado=fallback_activado,
            has_results=result.has_results(),
            cubre_sparql=cubre_sparql,
            ejecuta_sin_error=ejecuta_sin_error,
            acierto_sparql=acierto_sparql,
            motivo_fallo_sparql=motivo_fallo,
            recall_contexto=recall,
            n_contexto=result.context_size(),
            elapsed_ms=round(result.elapsed_ms, 2),
            llm_sparql_ms=round(llm_ms, 2),
            llm_invocado=llm_invocado,
            llm_intentos=llm_attempts,
        )

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normaliza a minúsculas sin tildes y sin puntos finales sueltos."""
        decomposed = unicodedata.normalize("NFD", str(text).lower())
        no_accents = "".join(
            ch for ch in decomposed if unicodedata.category(ch) != "Mn"
        )
        return re.sub(r"\s+", " ", no_accents).strip().rstrip(".")

    def _normalize_rows(
        self,
        rows: set[tuple[str, ...]],
    ) -> set[tuple[str, ...]]:
        """Normaliza filas SPARQL para comparar exactitud sin falsos negativos de formato."""
        return {
            tuple(self._normalize_text(cell) for cell in row)
            for row in rows
        }

    def _piece_variants(self, piece: str) -> list[str]:
        """Genera variantes normalizadas de una pieza de la respuesta esperada para buscarla en texto.

        Contempla el caso de URIs CamelCase de Wikidex (p. ej. ``TipoEléctrico``
        frente a ``Eléctrico`` o ``AnilloÍgneo`` frente a ``Anillo Ígneo`` en el
        texto verbalizado).
        """
        raw = str(piece).strip().rstrip(".")
        camel_split = re.sub(r"(?<=[a-zñáéíóúü])(?=[A-ZÑÁÉÍÓÚÜ])", " ", raw)
        camel_split = re.sub(
            r"(?<=[A-ZÑÁÉÍÓÚÜ])(?=[A-ZÑÁÉÍÓÚÜ][a-zñáéíóúü])", " ", camel_split
        )
        no_tipo = re.sub(r"^tipo\s+", "", camel_split, flags=re.IGNORECASE)
        no_clase = re.sub(r"^clase\s+", "", camel_split, flags=re.IGNORECASE)

        candidates = [raw, camel_split, no_tipo, no_clase]
        normalized: list[str] = []
        for cand in candidates:
            norm_cand = self._normalize_text(cand)
            if norm_cand and norm_cand not in normalized:
                normalized.append(norm_cand)
        return normalized

    def _compute_context_recall(
        self,
        respuesta_esperada: set[tuple[str, ...]],
        result: RetrievalResult,
    ) -> float | None:
        """Calcula la fracción de valores de la respuesta esperada presentes en el contexto recuperado."""
        pieces: set[str] = set()
        for row in respuesta_esperada:
            for value in row:
                if value and value not in ("sí", "no"):
                    pieces.add(value)
        if not pieces:
            return None

        # Reunimos todo el contexto textual devuelto (filas SPARQL + hechos + procedencia).
        context_parts: list[str] = [fact.text for fact in result.facts]
        context_parts.extend(result.provenance)
        if result.rows:
            for row in result.rows:
                context_parts.extend(cell for cell in row if cell)

        normalized_context = self._normalize_text(" ".join(context_parts))
        if not normalized_context:
            return 0.0

        found = 0
        for piece in pieces:
            matched = any(
                re.search(rf"(?<!\w){re.escape(variant)}(?!\w)", normalized_context)
                is not None
                for variant in self._piece_variants(piece)
            )
            if matched:
                found += 1

        return found / len(pieces)
