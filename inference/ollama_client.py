import json
import time
from typing import Any, Dict, Iterator, List, Optional

import httpx

from core.config import settings
from core.resource_manager import is_local_url, resource_manager


class OllamaOfflineError(RuntimeError):
    """Raised when Ollama is unreachable or a non-local URL is configured."""


class OllamaClient:
    """Strictly local Ollama client (no cloud fallback, no API keys)."""

    def __init__(self, base_url: Optional[str] = None) -> None:
        self.base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        if not is_local_url(self.base_url):
            raise OllamaOfflineError(
                f"Blocked non-local inference URL '{self.base_url}'. Offline mode permits localhost only."
            )

    def is_healthy(self) -> bool:
        try:
            with httpx.Client(timeout=3.0, trust_env=False) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                return resp.status_code == 200
        except Exception:
            return False

    def list_models(self) -> List[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=5.0, trust_env=False) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                return resp.json().get("models", [])
        except Exception:
            return []

    def get_running_models(self) -> List[Dict[str, Any]]:
        try:
            with httpx.Client(timeout=5.0, trust_env=False) as client:
                resp = client.get(f"{self.base_url}/api/ps")
                resp.raise_for_status()
                return resp.json().get("models", [])
        except Exception:
            return []

    def unload_model(self, model: str) -> bool:
        """Unload a model from Ollama unified memory immediately."""
        try:
            with httpx.Client(timeout=15.0, trust_env=False) as client:
                resp = client.post(
                    f"{self.base_url}/api/generate",
                    json={"model": model, "prompt": "", "keep_alive": 0},
                )
                return resp.status_code == 200
        except Exception:
            return False

    def unload_all_models(self) -> None:
        for m in self.get_running_models():
            name = m.get("name") or m.get("model")
            if name:
                self.unload_model(name)

    def _ensure_single_model_loaded(self, target_model: str) -> None:
        """Unload any other Ollama model before loading target_model to protect 16 GB unified memory."""
        for m in self.get_running_models():
            name = m.get("name") or m.get("model")
            if name and name != target_model and name != f"{target_model}:latest":
                self.unload_model(name)

    def _is_model_loaded(self, target_model: str) -> bool:
        for m in self.get_running_models():
            name = m.get("name") or m.get("model")
            if name and (name == target_model or name == f"{target_model}:latest"):
                return True
        return False

    def pull_model(self, model: str) -> Dict[str, Any]:
        """Pull an Ollama model via the local Ollama daemon (checks 16GB/512GB disk headroom first)."""
        stats = resource_manager.get_system_stats()
        if stats["disk_free_gb"] < settings.MIN_FREE_DISK_GB:
            raise OllamaOfflineError(
                f"Low SSD space: {stats['disk_free_gb']} GB free (min {settings.MIN_FREE_DISK_GB} GB required)."
            )
        try:
            with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS, trust_env=False) as client:
                resp = client.post(
                    f"{self.base_url}/api/pull",
                    json={"name": model, "stream": False},
                )
                resp.raise_for_status()
                return resp.json()
        except httpx.HTTPError as exc:
            raise OllamaOfflineError(f"Local Ollama pull failed for '{model}': {exc}") from exc

    def _resolve_model(self, requested: Optional[str]) -> str:
        target = requested or settings.DEFAULT_MODEL
        installed = [m.get("name") or m.get("model") for m in self.list_models()]
        installed = [n for n in installed if n]
        if not installed:
            return target
        if any(n == target or n.startswith(f"{target}:") for n in installed):
            return target
        return installed[0]

    def generate(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        json_mode: bool = False,
        think: bool = False,
        max_tokens: Optional[int] = None,
        **_ignored: Any,
    ) -> Dict[str, Any]:
        acq_ok, acq_msg = resource_manager.acquire_workload("inference")
        if not acq_ok:
            raise OllamaOfflineError(acq_msg)
        try:
            target_model = self._resolve_model(model)
            self._ensure_single_model_loaded(target_model)
            already_loaded = self._is_model_loaded(target_model)
            ok, msg = resource_manager.check_can_run(required_free_gb=0.5 if already_loaded else 1.5)
            if not ok:
                raise OllamaOfflineError(f"Resource check failed: {msg}")
            ctx = min(max(num_ctx or settings.DEFAULT_NUM_CTX, 512), settings.MAX_NUM_CTX)

            payload: Dict[str, Any] = {
                "model": target_model,
                "prompt": prompt,
                "stream": False,
                "think": think,
                "keep_alive": settings.OLLAMA_KEEP_ALIVE,
                "options": {
                    "num_ctx": ctx,
                    "temperature": temperature,
                    **({"num_predict": max_tokens} if max_tokens else {}),
                },
            }
            if system:
                payload["system"] = system
            if json_mode:
                payload["format"] = "json"

            try:
                with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS, trust_env=False) as client:
                    resp = client.post(f"{self.base_url}/api/generate", json=payload)
                    if resp.status_code == 500 and json_mode:
                        payload.pop("format", None)
                        resp = client.post(f"{self.base_url}/api/generate", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    eval_count = data.get("eval_count", 0)
                    eval_ns = data.get("eval_duration", 1)
                    tok_per_sec = round(eval_count / (eval_ns / 1e9), 2) if eval_ns else 0.0
                    return {
                        "model": target_model,
                        "response": data.get("response", ""),
                        "eval_count": eval_count,
                        "prompt_eval_count": data.get("prompt_eval_count", 0),
                        "tokens_per_sec": tok_per_sec,
                        "total_duration_sec": round(data.get("total_duration", 0) / 1e9, 2),
                    }
            except httpx.HTTPError as exc:
                raise OllamaOfflineError(f"Local Ollama inference failed for '{target_model}': {exc}") from exc
        finally:
            resource_manager.release_workload()

    def generate_stream(
        self,
        prompt: str,
        model: Optional[str] = None,
        system: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        think: bool = False,
        max_tokens: Optional[int] = None,
    ) -> Iterator[Dict[str, Any]]:
        """Stream NDJSON tokens with live tokens/sec telemetry from local Ollama."""
        acq_ok, acq_msg = resource_manager.acquire_workload("inference")
        if not acq_ok:
            raise OllamaOfflineError(acq_msg)
        try:
            target_model = self._resolve_model(model)
            self._ensure_single_model_loaded(target_model)
            already_loaded = self._is_model_loaded(target_model)
            ok, msg = resource_manager.check_can_run(required_free_gb=0.5 if already_loaded else 1.5)
            if not ok:
                raise OllamaOfflineError(f"Resource check failed: {msg}")
            ctx = min(max(num_ctx or settings.DEFAULT_NUM_CTX, 512), settings.MAX_NUM_CTX)

            payload: Dict[str, Any] = {
                "model": target_model,
                "prompt": prompt,
                "stream": True,
                "think": think,
                "keep_alive": settings.OLLAMA_KEEP_ALIVE,
                "options": {
                    "num_ctx": ctx,
                    "temperature": temperature,
                    **({"num_predict": max_tokens} if max_tokens else {}),
                },
            }
            if system:
                payload["system"] = system

            t0 = time.perf_counter()
            tokens_so_far = 0
            try:
                with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS, trust_env=False) as client:
                    with client.stream("POST", f"{self.base_url}/api/generate", json=payload) as resp:
                        resp.raise_for_status()
                        for line in resp.iter_lines():
                            if not line:
                                continue
                            data = json.loads(line)
                            delta = data.get("response", "")
                            if delta:
                                tokens_so_far += 1
                                elapsed = max(time.perf_counter() - t0, 0.01)
                                yield {
                                    "type": "token",
                                    "model": target_model,
                                    "delta": delta,
                                    "tokens_so_far": tokens_so_far,
                                    "tokens_per_sec": round(tokens_so_far / elapsed, 2),
                                }
                            if data.get("done"):
                                eval_count = data.get("eval_count", tokens_so_far)
                                eval_ns = data.get("eval_duration", 1)
                                exact_tps = round(eval_count / (eval_ns / 1e9), 2) if eval_ns else 0.0
                                yield {
                                    "type": "done",
                                    "model": target_model,
                                    "eval_count": eval_count,
                                    "tokens_per_sec": exact_tps,
                                    "total_duration_sec": round(data.get("total_duration", 0) / 1e9, 2),
                                    "ram_used_gb": resource_manager.get_system_stats()["ram_used_gb"],
                                }
            except httpx.HTTPError as exc:
                raise OllamaOfflineError(f"Local Ollama stream failed for '{target_model}': {exc}") from exc
        finally:
            resource_manager.release_workload()

    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        num_ctx: Optional[int] = None,
        temperature: float = 0.3,
        think: bool = False,
        max_tokens: Optional[int] = None,
        images: Optional[List[str]] = None,
        **_ignored: Any,
    ) -> Dict[str, Any]:
        acq_ok, acq_msg = resource_manager.acquire_workload("inference")
        if not acq_ok:
            raise OllamaOfflineError(acq_msg)
        try:
            target_model = self._resolve_model(model)
            self._ensure_single_model_loaded(target_model)
            already_loaded = self._is_model_loaded(target_model)
            ok, msg = resource_manager.check_can_run(required_free_gb=0.5 if already_loaded else 1.5)
            if not ok:
                raise OllamaOfflineError(f"Resource check failed: {msg}")
            ctx = min(max(num_ctx or settings.DEFAULT_NUM_CTX, 512), settings.MAX_NUM_CTX)

            chat_messages = [dict(m) for m in messages]
            if images and chat_messages:
                chat_messages[-1]["images"] = images
            payload = {
                "model": target_model,
                "messages": chat_messages,
                "stream": False,
                "think": think,
                "keep_alive": settings.OLLAMA_KEEP_ALIVE,
                "options": {
                    "num_ctx": ctx,
                    "temperature": temperature,
                    **({"num_predict": max_tokens} if max_tokens else {}),
                },
            }
            try:
                with httpx.Client(timeout=settings.OLLAMA_TIMEOUT_SECONDS, trust_env=False) as client:
                    resp = client.post(f"{self.base_url}/api/chat", json=payload)
                    resp.raise_for_status()
                    data = resp.json()
                    eval_count = data.get("eval_count", 0)
                    eval_ns = data.get("eval_duration", 1)
                    tok_per_sec = round(eval_count / (eval_ns / 1e9), 2) if eval_ns else 0.0
                    return {
                        "model": target_model,
                        "message": data.get("message", {}).get("content", ""),
                        "eval_count": eval_count,
                        "tokens_per_sec": tok_per_sec,
                        "total_duration_sec": round(data.get("total_duration", 0) / 1e9, 2),
                    }
            except httpx.HTTPError as exc:
                raise OllamaOfflineError(f"Local Ollama chat failed for '{target_model}': {exc}") from exc
        finally:
            resource_manager.release_workload()

    def benchmark_model(self, model: str, num_ctx: int = settings.DEFAULT_NUM_CTX) -> Dict[str, Any]:
        """Run a standardized business-reasoning benchmark on a local Ollama model."""
        prompt = (
            "In 4 concise bullet points, explain how a B2B SaaS startup should calculate "
            "LTV:CAC ratio and payback period, and what healthy benchmarks look like."
        )
        ctx = min(max(num_ctx, 512), settings.MAX_NUM_CTX)
        ram_before = resource_manager.get_system_stats()["ram_used_gb"]
        t0 = time.perf_counter()
        result = self.generate(prompt=prompt, model=model, num_ctx=ctx, temperature=0.2)
        elapsed = round(time.perf_counter() - t0, 2)
        ram_after = resource_manager.get_system_stats()["ram_used_gb"]
        return {
            "model": model,
            "num_ctx": ctx,
            "tokens_generated": result["eval_count"],
            "tokens_per_sec": result["tokens_per_sec"],
            "wall_time_sec": elapsed,
            "ram_before_gb": ram_before,
            "ram_after_gb": ram_after,
            "sample_output_preview": result["response"][:200],
        }


ollama_client = OllamaClient()
