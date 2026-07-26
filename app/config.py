"""
Central configuration for the semantic cache proxy.
All values are overridable via environment variables / .env file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Ollama ---
    ollama_host:str = "http://ollama:11434"
    ollama_embed_model: str = "nomic-embed-text"

    gemini_api_key: str
    gemini_model: str = "gemini-3.6-flash"

    # --- Redis / vector store ---
    redis_url: str = "redis://redis:6379"
    redis_index_name: str = "llm_cache_idx"
    embedding_dim: int = 768  # nomic-embed-text output dimension

    # --- Cache policy (Phase 1 & 3) ---
    similarity_threshold: float = 0.85
    default_ttl_seconds: int = 86400      # 24h — factual/stable queries
    short_ttl_seconds: int = 3600         # 1h — time-sensitive queries
    near_miss_margin: float = 0.05        # how far below threshold counts as "near-miss"

    # --- Proxy ---
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # --- Adaptive thresholds (Phase 3.4) ---
    classification_threshold: float = 0.90
    creative_threshold: float = 0.98
    # OpenAI / Anthropic (future provider support)
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None
    # ---------- TTL Configuration ----------
    long_ttl_seconds: int = 24 * 60 * 60      # 24 hours
    medium_ttl_seconds: int = 6 * 60 * 60     # 6 hours
    short_ttl_seconds: int = 60 * 60          # 1 hour

    # Retrieval
    top_k_candidates: int = 5

# Cache
    max_cache_entries: int = 1_000_000
    cache_namespace: str = "default"

# Observability
    prometheus_enabled: bool = True
    log_level: str = "INFO"

# Embedding
    embedding_batch_size: int = 32

# Request handling
    request_timeout_seconds: int = 60

settings = Settings()
