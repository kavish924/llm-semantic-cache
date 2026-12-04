
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # --- Gemini ---
    gemini_api_key: str
    gemini_model: str = "gemini-3.6-flash"
    embedding_model: str = "gemini-embedding-001"

    # --- Redis / vector store ---
    redis_url: str = "redis://redis:6379"
    redis_index_name: str = "llm_cache_idx"
    embedding_dim: int = 3072  # gemini-embedding-001 output; must match redis/redisvl_schema.yaml

    # --- Cache policy (Phase 1 & 3) ---
    similarity_threshold: float = 0.85
    default_ttl_seconds: int = 86400      # 24h — factual/stable queries
    near_miss_margin: float = 0.05        # how far below threshold counts as "near-miss"

    # --- Proxy ---
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # --- Adaptive thresholds (Phase 3.4) ---
    classification_threshold: float = 0.90
    creative_threshold: float = 0.98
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

# Provider retries (Gemini free tier returns 429/503 under load)
    llm_max_attempts: int = 4
    embedding_max_attempts: int = 4

# Security
    # When set, DELETE /api/cache/... requires the header X-Admin-Key with this value.
    admin_api_key: str | None = None
    # Comma-separated browser origins allowed by CORS.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

settings = Settings()
