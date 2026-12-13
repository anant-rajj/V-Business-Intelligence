from pathlib import Path
from pydantic import ConfigDict
from pydantic_settings import BaseSettings


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    APP_NAME: str = "V Business Intelligence"
    APP_VERSION: str = "1.1.0"

    # Paths
    BASE_DIR: Path = BASE_DIR
    MODELS_DIR: Path = BASE_DIR / "models"
    EMBEDDINGS_DIR: Path = BASE_DIR / "models" / "embeddings"
    MLX_MODELS_DIR: Path = BASE_DIR / "models" / "mlx"
    KNOWLEDGE_LIBRARY_DIR: Path = BASE_DIR / "knowledge_library"
    DATASETS_DIR: Path = BASE_DIR / "datasets"
    OUTPUTS_DIR: Path = BASE_DIR / "outputs"
    # User-facing deck output: ~/Documents/VBI/Presentations (override via env)
    PRESENTATIONS_DIR: Path = Path.home() / "Documents" / "VBI" / "Presentations"
    DATABASE_DIR: Path = BASE_DIR / "database"
    CHROMA_DIR: Path = BASE_DIR / "database" / "chroma"
    SQLITE_PATH: Path = BASE_DIR / "database" / "vbi.db"
    BACKUPS_DIR: Path = BASE_DIR / "backups"
    LOGS_DIR: Path = BASE_DIR / "logs"

    # Offline & Security
    OFFLINE_MODE: bool = True
    ALLOW_EXTERNAL_NETWORK: bool = False

    # Local Ollama Inference (tuned for 16 GB Unified RAM, 10-12 GB model budget)
    OLLAMA_BASE_URL: str = "http://127.0.0.1:11434"
    DEFAULT_BACKEND: str = "ollama"
    DEFAULT_MODEL: str = "huihui_ai/qwen3-abliterated:14b"
    FAST_MODEL: str = "huihui_ai/qwen3-abliterated:14b"
    QA_MODEL: str = "huihui_ai/qwen3-abliterated:14b"
    MODEL_RAM_BUDGET_GB: float = 12.0
    DEFAULT_NUM_CTX: int = 4096
    MAX_NUM_CTX: int = 32768
    OLLAMA_TIMEOUT_SECONDS: float = 360.0
    OLLAMA_KEEP_ALIVE: str = "10m"
    OLLAMA_FLASH_ATTENTION: str = "1"
    OLLAMA_KV_CACHE_TYPE: str = "q8_0"
    OLLAMA_MAX_LOADED_MODELS: str = "1"
    OLLAMA_NUM_PARALLEL: str = "1"

    # Local Embeddings
    EMBEDDING_MODEL_NAME: str = "BAAI/bge-small-en-v1.5"
    EMBEDDING_LOCAL_PATH: Path = BASE_DIR / "models" / "embeddings" / "bge-small-en-v1.5"

    # Resource Management (24 GB Unified RAM + 926 GB SSD MacBook Air M5)
    TOTAL_RAM_GB: float = 24.0
    TOTAL_SSD_GB: float = 926.0
    RAM_WARNING_PERCENT: float = 88.0
    RAM_CRITICAL_PERCENT: float = 94.0
    MAX_SWAP_GB: float = 6.0
    SWAP_BLOCK_GB: float = 20.0  # 24 GB M5: stale swap residue is common; RAM checks below still guard real pressure
    MIN_FREE_DISK_GB: float = 50.0

    # Chunking
    CHUNK_SIZE_CHARS: int = 1200
    CHUNK_OVERLAP_CHARS: int = 200

    model_config = ConfigDict(env_prefix="VBI_")


settings = Settings()
