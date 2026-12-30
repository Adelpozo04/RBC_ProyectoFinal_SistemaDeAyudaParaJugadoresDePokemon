"""Configuración raíz del sistema GraphRAG cargable desde ficheros JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from graphrag.config.chat_config import ChatConfig
from graphrag.config.llm_config import LLMConfig
from graphrag.config.manager_config import ManagerConfig
from graphrag.config.sparql_config import SPARQLConfig
from graphrag.config.vector_config import VectorConfig
from graphrag.config.verbalizer_config import VerbalizerConfig


@dataclass
class GraphRAGConfig:
    """Agrupa toda la configuración de un experimento o despliegue GraphRAG.

    Attributes:
        name: Nombre identificador de la configuración/política (útil en evaluación).
        manager: Configuración del orquestador híbrido.
        verbalizer: Configuración del verbalizador de tripletas.
        sparql: Configuración del recuperador SPARQL, validador y prompts.
        vector: Configuración del recuperador vectorial y su embedder.
        chat: Configuración de presentación del chat.
        llm: Configuración del cliente LLM.
    """

    name: str = "default"
    manager: ManagerConfig = field(default_factory=ManagerConfig)
    verbalizer: VerbalizerConfig = field(default_factory=VerbalizerConfig)
    sparql: SPARQLConfig = field(default_factory=SPARQLConfig)
    vector: VectorConfig = field(default_factory=VectorConfig)
    chat: ChatConfig = field(default_factory=ChatConfig)
    llm: LLMConfig = field(default_factory=LLMConfig)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> GraphRAGConfig:
        """Construye un ``GraphRAGConfig`` validado a partir de un diccionario."""
        return cls(
            name=str(data.get("name", "default")),
            manager=ManagerConfig.from_dict(data.get("manager", {})),
            verbalizer=VerbalizerConfig.from_dict(data.get("verbalizer", {})),
            sparql=SPARQLConfig.from_dict(data.get("sparql", {})),
            vector=VectorConfig.from_dict(data.get("vector", {})),
            chat=ChatConfig.from_dict(data.get("chat", {})),
            llm=LLMConfig.from_dict(data.get("llm", {})),
        )

    @classmethod
    def from_json(cls, json_path: str | Path) -> GraphRAGConfig:
        """Carga y valida una configuración completa desde un fichero JSON.

        Args:
            json_path: Ruta al fichero ``.json`` con los parámetros deseados.

        Returns:
            Instancia de ``GraphRAGConfig`` lista para inicializar el sistema.
        """
        path = Path(json_path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError(f"El fichero de configuración debe contener un objeto JSON: {path}")
        return cls.from_dict(payload)
