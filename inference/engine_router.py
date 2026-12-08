"""Inference engine router: Ollama & MLX-LM are primary local backends; AirLLM is optional 70B batch fallback."""
import logging
from typing import Any, Dict, List, Optional

from core.config import settings
from inference.airllm_adapter import AirLLMAdapter, AirLLMError, airllm_adapter
from inference.mlx_client import MLXClient, MLXInferenceError, mlx_client
from inference.ollama_client import OllamaClient, ollama_client

logger = logging.getLogger(__name__)


class InferenceRouter:
    """Selects between Ollama (default), native MLX-LM, and optional AirLLM with automatic fallback."""

    def __init__(
        self,
        ollama: Optional[OllamaClient] = None,
        mlx: Optional[MLXClient] = None,
        airllm: Optional[AirLLMAdapter] = None,
    ) -> None:
        self.ollama = ollama or ollama_client
        self.mlx = mlx or mlx_client
        self.airllm = airllm or airllm_adapter

    def list_backends(self) -> Dict[str, Any]:
        return {
            "default": settings.DEFAULT_BACKEND,
            "ollama": {
                "available": self.ollama.is_healthy(),
                "installed_models": [m.get("name") or m.get("model") for m in self.ollama.list_models()],
                "running_models": self.ollama.get_running_models(),
            },
            "mlx": {
                "available": self.mlx.is_available(),
                "local_models": self.mlx.list_local_models(),
            },
            "airllm": {
                "available": self.airllm.is_available(),
                "local_models": self.airllm.list_local_models(),
                "macos_supported_architectures": ["LlamaForCausalLM", "MistralForCausalLM"],
                "optional": True,
            },
        }

    def generate(
        self,
        prompt: str,
        backend: str = settings.DEFAULT_BACKEND,
        model: Optional[str] = None,
        fallback_to_ollama: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if "max_new_tokens" in kwargs and "max_tokens" not in kwargs:
            kwargs["max_tokens"] = kwargs.pop("max_new_tokens")
        if backend == "mlx":
            try:
                self.ollama.unload_all_models()
                res = self.mlx.generate(prompt=prompt, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (MLXInferenceError, Exception) as exc:
                if not fallback_to_ollama:
                    raise
                res = self.ollama.generate(prompt=prompt, model=settings.DEFAULT_MODEL, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        if backend == "airllm":
            try:
                self.mlx.unload()
                self.ollama.unload_all_models()
                res = self.airllm.generate(prompt=prompt, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (AirLLMError, Exception) as exc:
                if not fallback_to_ollama:
                    raise
                res = self.ollama.generate(prompt=prompt, model=settings.DEFAULT_MODEL, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        self.mlx.unload()
        res = self.ollama.generate(prompt=prompt, model=model, **kwargs)
        res["backend"] = "ollama"
        res["fallback_used"] = False
        return res

    def chat(
        self,
        messages: List[Dict[str, str]],
        backend: str = settings.DEFAULT_BACKEND,
        model: Optional[str] = None,
        fallback_to_ollama: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if "max_new_tokens" in kwargs and "max_tokens" not in kwargs:
            kwargs["max_tokens"] = kwargs.pop("max_new_tokens")
        if backend == "mlx":
            try:
                self.ollama.unload_all_models()
                res = self.mlx.chat(messages=messages, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (MLXInferenceError, Exception) as exc:
                logger.warning("MLX backend failed, falling back to Ollama: %s", exc)
                if not fallback_to_ollama:
                    raise
                res = self.ollama.chat(messages=messages, model=settings.DEFAULT_MODEL, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        if backend == "airllm":
            try:
                self.mlx.unload()
                self.ollama.unload_all_models()
                res = self.airllm.chat(messages=messages, model=model, **kwargs)
                res["fallback_used"] = False
                return res
            except (AirLLMError, Exception) as exc:
                if not fallback_to_ollama:
                    raise
                fallback_model = settings.DEFAULT_MODEL
                res = self.ollama.chat(messages=messages, model=fallback_model, **kwargs)
                res["backend"] = "ollama"
                res["fallback_used"] = True
                res["fallback_reason"] = str(exc)
                return res

        self.mlx.unload()
        res = self.ollama.chat(messages=messages, model=model, **kwargs)
        res["backend"] = "ollama"
        res["fallback_used"] = False
        return res


inference_router = InferenceRouter()
