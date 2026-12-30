"""Cliente LLM desacoplado con soporte local para HuggingFace y métricas de tiempo."""

from __future__ import annotations

import time
from typing import Any, ClassVar, Literal

from graphrag.config.llm_config import LLMConfig

LLMCallType = Literal["sparql_generation", "response_generation", "other"]


class LLMClient:
    """Contrato común para invocar un LLM desde Text2SPARQL y el Chat.

    Soporta ejecución local con modelos de HuggingFace (p. ej.
    ``Qwen/Qwen2.5-0.5B-Instruct``) con carga perezosa y caché en memoria por
    modelo, y registra automáticamente los tiempos de cada llamada clasificados
    por ``call_type`` (``sparql_generation`` o ``response_generation``).

    Attributes:
        config: Parámetros de proveedor, modelo, dispositivo, temperatura y tokens.
        call_timings: Diccionario ``call_type -> lista de tiempos en ms``.
        last_call_ms: Duración en milisegundos de la última llamada a ``generate``.
    """

    # Caché compartida (model_name, device) -> (tokenizer, model) para no recargar
    # el mismo modelo al instanciar varios managers durante la evaluación.
    _hf_cache: ClassVar[dict[tuple[str, str], tuple[Any, Any]]] = {}

    config: LLMConfig
    call_timings: dict[str, list[float]]
    last_call_ms: float

    def __init__(self, config: LLMConfig | None = None) -> None:
        """Inicializa el cliente con la configuración indicada.

        Args:
            config: Configuración LLM. Si se omite, se crea en modo ``disabled``.
        """
        self.config = config if config is not None else LLMConfig()
        self.call_timings = {}
        self.last_call_ms = 0.0

    def is_available(self) -> bool:
        """Indica si el proveedor LLM configurado está activo y listo para responder.

        Returns:
            ``True`` si el proveedor es ``huggingface``; ``False`` en modo
            ``disabled`` o mientras ``gemini`` permanezca comentado.
        """
        if self.config.provider == "huggingface":
            return True

        # TODO (Fase Gemini API): comprobar os.environ.get(self.config.api_key_env)
        # if self.config.provider == "gemini":
        #     return bool(os.environ.get(self.config.api_key_env))
        return False

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        call_type: LLMCallType = "other",
    ) -> str | None:
        """Envía un prompt al LLM, devuelve el texto generado y mide la latencia.

        Args:
            prompt: Instrucción principal para el modelo.
            system_prompt: Instrucción opcional de sistema/rol.
            call_type: Categoría de la llamada para el desglose de tiempos
                (``"sparql_generation"``, ``"response_generation"`` u ``"other"``).

        Returns:
            Texto generado por el LLM, o ``None`` si el cliente no está activo.
        """
        self.last_call_ms = 0.0
        if not self.is_available():
            return None

        t0 = time.perf_counter()
        output: str | None = None

        if self.config.provider == "huggingface":
            output = self._generate_huggingface(prompt, system_prompt)
        # --- INTEGRACIÓN FUTURA CON GEMINI API (descomentar al activar Gemini) ---
        # elif self.config.provider == "gemini":
        #     output = self._generate_gemini(prompt, system_prompt)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.last_call_ms = elapsed_ms
        self.call_timings.setdefault(call_type, []).append(elapsed_ms)
        return output

    def get_timing_summary(self) -> dict[str, dict[str, float | int]]:
        """Devuelve el desglose de llamadas, tiempo total y medio por ``call_type``.

        Returns:
            Diccionario ``{call_type: {"calls": n, "total_ms": ..., "avg_ms": ...}}``.
        """
        summary: dict[str, dict[str, float | int]] = {}
        for call_type, times in self.call_timings.items():
            total = sum(times)
            summary[call_type] = {
                "calls": len(times),
                "total_ms": round(total, 2),
                "avg_ms": round(total / len(times), 2) if times else 0.0,
            }
        return summary

    def reset_timings(self) -> None:
        """Reinicia los contadores de tiempo acumulados."""
        self.call_timings.clear()
        self.last_call_ms = 0.0

    def _load_huggingface_model(self) -> tuple[Any, Any, str]:
        """Carga de forma perezosa (y cachea) el tokenizer y modelo de HuggingFace."""
        try:
            import torch
            from transformers import AutoModelForCausalLM, AutoTokenizer
        except ImportError as exc:
            raise ImportError(
                "Para usar provider='huggingface' instala las dependencias locales con: "
                "uv sync --extra local-llm"
            ) from exc

        device = (
            ("cuda" if torch.cuda.is_available() else "cpu")
            if self.config.device == "auto"
            else self.config.device
        )
        cache_key = (self.config.model, device)
        if cache_key not in self._hf_cache:
            tokenizer = AutoTokenizer.from_pretrained(self.config.model)
            dtype = torch.float16 if device == "cuda" else torch.float32
            model = AutoModelForCausalLM.from_pretrained(
                self.config.model,
                torch_dtype=dtype,
            )
            model.to(device)
            model.eval()
            self._hf_cache[cache_key] = (tokenizer, model)

        tokenizer, model = self._hf_cache[cache_key]
        return tokenizer, model, device

    def _generate_huggingface(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        """Ejecuta inferencia local sobre un modelo causal Instruct de HuggingFace."""
        import torch

        tokenizer, model, device = self._load_huggingface_model()

        # Construimos la conversación en formato chat compatible con Qwen 2.5 Instruct.
        messages: list[dict[str, str]] = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        formatted_input = tokenizer.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True,
        )
        inputs = tokenizer(formatted_input, return_tensors="pt").to(device)

        gen_kwargs: dict[str, Any] = {
            "max_new_tokens": self.config.max_output_tokens,
            "do_sample": self.config.temperature > 0.0,
            "pad_token_id": tokenizer.eos_token_id,
        }
        if self.config.temperature > 0.0:
            gen_kwargs["temperature"] = self.config.temperature

        with torch.no_grad():
            output_ids = model.generate(**inputs, **gen_kwargs)

        # Decodificamos únicamente los tokens nuevos generados tras el prompt.
        prompt_len = inputs["input_ids"].shape[-1]
        generated_ids = output_ids[0][prompt_len:]
        return str(tokenizer.decode(generated_ids, skip_special_tokens=True)).strip()
