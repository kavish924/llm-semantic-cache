import asyncio

import redis
from fastapi import APIRouter

from app.config import settings
from app.core.redis_executor import run_redis
from app.core.similarity import similarity_engine
from app.metrics.prometheus_metrics import (
    CACHE_BYPASS_TOTAL,
    CACHE_HITS_TOTAL,
    CACHE_MEMORY_BYTES,
    CACHE_MISSES_TOTAL,
    CACHE_REQUESTS_TOTAL,
    counter_total,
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
    # Indexed documents only: the query log and near-miss lists are not cache entries.
    cache_entries = await similarity_engine.refresh_size()

    memory, server, clients, keyspace = await asyncio.gather(
        run_redis(client.info, "memory"),
        run_redis(client.info, "server"),
        run_redis(client.info, "clients"),
        run_redis(client.info, "keyspace"),
    )

    memory_used = memory.get("used_memory", 0)
    CACHE_MEMORY_BYTES.set(memory_used)

    hits = int(counter_total(CACHE_HITS_TOTAL))
    misses = int(counter_total(CACHE_MISSES_TOTAL))

    return {
        # Request counts since the proxy process started.
        "requests": int(counter_total(CACHE_REQUESTS_TOTAL)),
        "hits": hits,
        "misses": misses,
        "bypasses": int(counter_total(CACHE_BYPASS_TOTAL)),
        # Over requests that went through the cache (bypasses excluded).
        "hit_rate_pct": round(hits * 100 / (hits + misses), 1) if hits + misses else None,
        "cache_entries": cache_entries,
        "redis_memory_bytes": memory_used,
        "redis_memory_mb": round(memory_used / (1024 * 1024), 2),
        "redis_version": server.get("redis_version"),
        "uptime_seconds": server.get("uptime_in_seconds"),
        "connected_clients": clients.get("connected_clients", 0),
        "total_keys": sum(
            db.get("keys", 0)
            for db in keyspace.values()
            if isinstance(db, dict)
        ),
    }
