import asyncio
import logging
import time
import uuid
from pathlib import Path

import numpy as np
from redisvl.index import SearchIndex
from redisvl.query import VectorQuery
from redisvl.query.filter import Num, Tag

from app.config import settings
from app.core.near_miss import NEAR_MISS_LIST_KEY
from app.core.query_log import QUERY_LOG_KEY
from app.metrics.prometheus_metrics import (
    CACHE_EVICTIONS_TOTAL,
    CACHE_LOOKUPS_TOTAL,
    CACHE_SIZE,
    CACHE_STORES_TOTAL,
)

logger = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent / "redis" / "redisvl_schema.yaml"

# These lists share the "cache:" prefix but are not cache entries.
LOG_KEYS = {NEAR_MISS_LIST_KEY, QUERY_LOG_KEY}

RETURN_FIELDS = [
    "prompt_text", "response_text", "model", "ttl_tier",
    "created_at", "expires_at", "hit_count",
    "prompt_tokens", "completion_tokens", "finish_reason",
]


def _text(value) -> str:
    return value.decode() if isinstance(value, bytes) else value


class SimilarityEngine:
    def __init__(self):
        self.index = SearchIndex.from_yaml(str(SCHEMA_PATH))
        self.index.connect(settings.redis_url)
        # Creates the index only if it does not exist yet. (overwrite=True dropped
        # and rebuilt it on every start.) After changing the schema, recreate it
        # by hand: see "Recreating the Redis Vector Index" in the README.
        self.index.create(overwrite=False)

    @property
    def client(self):
        return self.index.client

    def _vector_bytes(self, vector: np.ndarray) -> bytes:
        return vector.astype(np.float32).tobytes()

    # ---------- lookup ----------

    async def lookup(
        self,
        embedding: np.ndarray,
        namespace: str,
        threshold: float | None = None,
    ) -> dict:
        threshold = threshold if threshold is not None else settings.similarity_threshold
        return await self.lookup_with_near_miss(embedding, namespace, threshold)

    def _search(self, embedding: np.ndarray, namespace: str, now: float) -> list[dict]:
        query = VectorQuery(
            vector=self._vector_bytes(embedding),
            vector_field_name="embedding",
            return_fields=RETURN_FIELDS,
            num_results=settings.top_k_candidates,
            # Expired entries are filtered out in the search itself, so a stale
            # entry can never take the top spot from a valid one.
            filter_expression=(Tag("namespace") == namespace) & (Num("expires_at") > now),
        )
        return self.index.query(query)

    async def lookup_with_near_miss(
        self, embedding: np.ndarray, namespace: str, threshold: float
    ) -> dict:
        CACHE_LOOKUPS_TOTAL.inc()
        now = time.time()
        results = await asyncio.to_thread(self._search, embedding, namespace, now)

        logger.debug(
            "Vector search: namespace=%s threshold=%s candidates=%d",
            namespace, threshold, len(results),
        )

        if not results:
            return {"hit": None, "near_miss": None, "best_similarity": None}

        top = results[0]
        # RedisVL returns cosine distance; similarity = 1 - distance
        similarity = 1.0 - float(top.get("vector_distance", 1.0))
        logger.debug("Best candidate %s similarity=%.4f", top.get("id"), similarity)

        if similarity >= threshold:
            return {"hit": {**top, "similarity": similarity}, "near_miss": None, "best_similarity": similarity}

        if (threshold - settings.near_miss_margin) <= similarity < threshold:
            return {"hit": None, "near_miss": {**top, "similarity": similarity}, "best_similarity": similarity}

        return {"hit": None, "near_miss": None, "best_similarity": similarity}

    # ---------- store ----------

    def _store(self, data: dict, key: str, ttl_seconds: int) -> None:
        # ttl sets a Redis EXPIRE on the key, so expired entries free their memory.
        self.index.load([data], keys=[key], ttl=ttl_seconds)

    async def store(
        self,
        embedding: np.ndarray,
        namespace: str,
        prompt_text: str,
        response_text: str,
        model: str,
        ttl_tier: str,
        ttl_seconds: int,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        finish_reason: str = "stop",
    ) -> str:
        """Write a full cache entry with metadata. Returns the Redis key."""
        now = time.time()
        # The random suffix keeps two stores in the same millisecond from colliding.
        key = f"cache:{namespace}:{int(now * 1000)}:{uuid.uuid4().hex[:8]}"

        data = {
            "namespace": namespace,
            "prompt_text": prompt_text,
            "response_text": response_text,
            "model": model,
            "ttl_tier": ttl_tier,
            "created_at": now,
            "expires_at": now + ttl_seconds,
            "hit_count": 0,
            "prompt_tokens": prompt_tokens or 0,
            "completion_tokens": completion_tokens or 0,
            "finish_reason": finish_reason or "stop",
            "embedding": self._vector_bytes(embedding),
        }
        await asyncio.to_thread(self._store, data, key, ttl_seconds)
        CACHE_STORES_TOTAL.inc()
        await self.refresh_size()
        return key

    async def increment_hit_count(self, key: str) -> None:
        await asyncio.to_thread(self.client.hincrby, key, "hit_count", 1)

    # ---------- size ----------

    def _count(self) -> int:
        return int(self.index.info().get("num_docs", 0))

    async def count_entries(self) -> int:
        return await asyncio.to_thread(self._count)

    async def refresh_size(self) -> int:
        count = await self.count_entries()
        CACHE_SIZE.set(count)
        return count

    # ---------- invalidation ----------

    def _entry_keys(self, pattern: str = "cache:*") -> list:
        return [k for k in self.client.scan_iter(match=pattern) if _text(k) not in LOG_KEYS]

    def _delete(self, keys: list) -> int:
        if not keys:
            return 0
        # Delete in batches so a very large cache does not build one huge command.
        deleted = 0
        for i in range(0, len(keys), 1000):
            deleted += self.client.delete(*keys[i:i + 1000])
        return deleted

    async def _finish_invalidation(self, deleted: int) -> int:
        if deleted:
            CACHE_EVICTIONS_TOTAL.inc(deleted)
        await self.refresh_size()
        return deleted

    async def invalidate_by_prefix(self, prefix: str) -> int:
        def run():
            return self._delete(self._entry_keys(f"cache:{prefix}*"))
        return await self._finish_invalidation(await asyncio.to_thread(run))

    async def invalidate_by_namespace(self, namespace: str) -> int:
        # The trailing colon stops "abc" from also matching namespace "abcd...".
        return await self.invalidate_by_prefix(f"{namespace}:")

    async def invalidate_by_model(self, model: str) -> int:
        def run():
            keys = self._entry_keys()
            pipe = self.client.pipeline(transaction=False)
            for key in keys:
                pipe.hget(key, "model")
            models = pipe.execute()
            matching = [k for k, m in zip(keys, models) if m is not None and _text(m) == model]
            return self._delete(matching)
        return await self._finish_invalidation(await asyncio.to_thread(run))

    async def invalidate_all(self) -> int:
        def run():
            return self._delete(self._entry_keys())
        return await self._finish_invalidation(await asyncio.to_thread(run))


similarity_engine = SimilarityEngine()
