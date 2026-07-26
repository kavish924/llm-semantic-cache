"""
Phase 4.1 — Cache Statistics API

Provides runtime statistics about the semantic cache and updates
Prometheus gauges.

Used by:
    - Grafana Dashboard
    - Capacity Monitoring
    - Cache Health Checks
"""

from fastapi import APIRouter
import redis

from app.config import settings
from app.metrics.prometheus_metrics import (
    CACHE_SIZE,
    CACHE_MEMORY_BYTES,
)

router = APIRouter(
    prefix="/api/cache",
    tags=["Cache Stats"],
)

client = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
)


@router.get("/stats")
async def cache_stats():
    """
    Return live Redis cache statistics.
    """

    # --------------------------------------------------
    # Count cache entries
    # --------------------------------------------------

    cache_keys = list(
        client.scan_iter(match="cache:*")
    )

    cache_entries = len(cache_keys)

    CACHE_SIZE.set(cache_entries)

    # --------------------------------------------------
    # Redis memory usage
    # --------------------------------------------------

    info = client.info("memory")

    memory_used = info.get(
        "used_memory",
        0,
    )

    CACHE_MEMORY_BYTES.set(memory_used)

    # --------------------------------------------------
    # Redis server information
    # --------------------------------------------------

    server = client.info("server")

    # --------------------------------------------------
    # Keyspace information
    # --------------------------------------------------

    keyspace = client.info("keyspace")

    return {
        "cache_entries": cache_entries,
        "redis_memory_bytes": memory_used,
        "redis_memory_mb": round(
            memory_used / (1024 * 1024),
            2,
        ),
        "redis_version": server.get(
            "redis_version"
        ),
        "uptime_seconds": server.get(
            "uptime_in_seconds"
        ),
        "connected_clients": client.info().get(
            "connected_clients",
            0,
        ),
        "total_keys": sum(
            db.get("keys", 0)
            for db in keyspace.values()
            if isinstance(db, dict)
        ),
    }