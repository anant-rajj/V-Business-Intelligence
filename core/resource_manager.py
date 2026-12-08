import os
import threading
import time
from typing import Any, Dict
from urllib.parse import urlparse

import psutil

from core.config import settings


def apply_offline_environment() -> None:
    """Enforce offline environment variables so HuggingFace/Chroma/Transformers never phone home."""
    if settings.OFFLINE_MODE and not settings.ALLOW_EXTERNAL_NETWORK:
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["HF_DATASETS_OFFLINE"] = "1"
        os.environ["ANONYMIZED_TELEMETRY"] = "False"
        os.environ["CHROMA_TELEMETRY"] = "False"


def apply_ollama_environment() -> None:
    """Configure Ollama env defaults for 16 GB Unified RAM safety (Flash Attention + q8_0 KV cache)."""
    os.environ.setdefault("OLLAMA_FLASH_ATTENTION", settings.OLLAMA_FLASH_ATTENTION)
    os.environ.setdefault("OLLAMA_KV_CACHE_TYPE", settings.OLLAMA_KV_CACHE_TYPE)
    os.environ.setdefault("OLLAMA_MAX_LOADED_MODELS", settings.OLLAMA_MAX_LOADED_MODELS)
    os.environ.setdefault("OLLAMA_NUM_PARALLEL", settings.OLLAMA_NUM_PARALLEL)
    os.environ.setdefault("OLLAMA_KEEP_ALIVE", settings.OLLAMA_KEEP_ALIVE)


def is_local_url(url: str) -> bool:
    """Verify that a URL targets localhost/127.0.0.1 only."""
    parsed = urlparse(url)
    return parsed.hostname in ("127.0.0.1", "localhost", "::1")


class ResourceManager:
    """Monitors Apple Silicon unified memory, disk space, and coordinates heavy AI workloads."""

    def __init__(self) -> None:
        self._workload_sem = threading.Semaphore(1)
        self._state_lock = threading.Lock()
        self._owner_tid: int | None = None
        self._lock_depth = 0
        self._active_workload: str | None = None  # e.g., "inference", "council", or "training"

    def get_system_stats(self) -> Dict[str, Any]:
        vm = psutil.virtual_memory()
        disk = psutil.disk_usage(str(settings.BASE_DIR))
        swap = psutil.swap_memory()
        return {
            "ram_total_gb": round(vm.total / (1024 ** 3), 2),
            "ram_used_gb": round(vm.used / (1024 ** 3), 2),
            "ram_available_gb": round(vm.available / (1024 ** 3), 2),
            "ram_percent": round(vm.percent, 1),
            "swap_used_gb": round(swap.used / (1024 ** 3), 2),
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "disk_free_gb": round(disk.free / (1024 ** 3), 2),
            "disk_percent": round(disk.percent, 1),
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "active_workload": self._active_workload,
            "memory_pressure": self._memory_pressure_level(vm.percent),
            "timestamp": time.time(),
        }

    @staticmethod
    def _memory_pressure_level(ram_percent: float) -> str:
        if ram_percent >= settings.RAM_CRITICAL_PERCENT:
            return "critical"
        if ram_percent >= settings.RAM_WARNING_PERCENT:
            return "warning"
        return "normal"

    def check_can_run(self, required_free_gb: float = 1.5) -> tuple[bool, str]:
        stats = self.get_system_stats()
        if stats["disk_free_gb"] < settings.MIN_FREE_DISK_GB:
            return False, f"Low SSD space on 512 GB drive: {stats['disk_free_gb']} GB free (min {settings.MIN_FREE_DISK_GB} GB)."
        # Stale swap (leftover pages after heavy sessions) shouldn't block when
        # RAM itself is healthy — only block when swap is high AND RAM is
        # pressured, which is the actual thrashing scenario the cap protects.
        if stats["swap_used_gb"] >= settings.SWAP_BLOCK_GB and stats["ram_percent"] >= settings.RAM_WARNING_PERCENT:
            return False, f"Critical swap usage: {stats['swap_used_gb']} GB with RAM at {stats['ram_percent']}% (hard cap {settings.SWAP_BLOCK_GB} GB). Unload active models."
        if stats["ram_percent"] >= settings.RAM_CRITICAL_PERCENT:
            return False, f"Critical RAM usage: {stats['ram_percent']}%. Unload active models before continuing."
        if stats["ram_available_gb"] < required_free_gb:
            return False, f"Only {stats['ram_available_gb']} GB RAM available; {required_free_gb} GB needed."
        return True, "OK"

    def check_model_budget(self, estimated_ram_gb: float, already_loaded: bool = False) -> tuple[bool, str]:
        """Enforce the 12 GB model RAM cap for 16 GB Macs and verify available headroom."""
        if not already_loaded and estimated_ram_gb > settings.MODEL_RAM_BUDGET_GB:
            return (
                False,
                f"Model requires ~{estimated_ram_gb} GB RAM, exceeding the {settings.MODEL_RAM_BUDGET_GB} GB safe budget for 16 GB Macs.",
            )
        required_free = 0.5 if already_loaded else max(1.5, round(estimated_ram_gb * 0.2, 2))
        return self.check_can_run(required_free_gb=required_free)

    def acquire_workload(self, name: str) -> tuple[bool, str]:
        tid = threading.get_ident()
        with self._state_lock:
            if self._owner_tid == tid and self._lock_depth > 0:
                self._lock_depth += 1
                return True, "Acquired (reentrant)"
        if not self._workload_sem.acquire(timeout=300.0):
            return False, f"Busy with active workload: {self._active_workload or 'inference'}"
        with self._state_lock:
            self._owner_tid = tid
            self._lock_depth = 1
            self._active_workload = name
        return True, "Acquired"

    def release_workload(self) -> None:
        with self._state_lock:
            if self._lock_depth > 0:
                self._lock_depth -= 1
                if self._lock_depth == 0:
                    self._active_workload = None
                    self._owner_tid = None
                    self._workload_sem.release()


resource_manager = ResourceManager()
