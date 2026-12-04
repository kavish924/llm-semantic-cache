import logging
import time
import uuid
from pathlib import Path

import numpy as np
from redisvl.index import SearchIndex
from redisvl.query import VectorQuery
from redisvl.query.filter import Num, Tag

from app.config import settings
from app.core.cache_key import exact_key
from app.core.near_miss import NEAR_MISS_LIST_KEY
from app.core.query_log import QUERY_LOG_KEY
from app.core.redis_executor import run_redis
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


# Increment hit_count only if the entry still exists. A plain HINCRBY on a key that
# expired since the search would recreate it as a hash holding only hit_count, with
# no TTL, which the index would then count forever.
_INCREMENT_IF_EXISTS = """
if redis.call('EXISTS', KEYS[1]) == 1 then
    return redis.call('HINCRBY', KEYS[1], ARGV[1], 1)
end
return nil
"""

BATCH_SIZE = 1000


def _text(value) -> str:
    return value.decode() if isinstance(value, bytes) else value


def index_vector_dim(info: dict, field: str = "embedding") -> int | None:
    """The vector dimension of `field` from FT.INFO output, or None if it can't be read."""
    for attribute in info.get("attributes", []):
        items = [_text(x) if isinstance(x, bytes) else x for x in attribute]
        pairs = dict(zip(items[::2], items[1::2]))
        if pairs.get("identifier") == field or pairs.get("attribute") == field:
            for key, value in pairs.items():
                if isinstance(key, str) and key.lower() == "dim":
                    try:
                        return int(value)
                    except (TypeError, ValueError):
                        return None
    return None


class SimilarityEngine:
    def __init__(self):
        self.index = SearchIndex.from_yaml(str(SCHEMA_PATH))
        self.index.connect(settings.redis_url)
        # Creates the index only if it does not exist yet; an existing index (and
        # its data) is kept across restarts. After changing the schema, recreate it
        # by hand: see "Recreating the Redis Vector Index" in the README.
        self.index.create(overwrite=False)
        self._check_vector_dim()
        self._increment_if_exists = self.client.register_script(_INCREMENT_IF_EXISTS)

    def _check_vector_dim(self) -> None:
        """Fail at startup, with instructions, if the live index has other vector dims than the schema."""
        expected = self.index.schema.fields["embedding"].attrs.dims
        if settings.embedding_dim != expected:
            logger.warning(
                "EMBEDDING_DIM=%s but redis/redisvl_schema.yaml uses dims=%s; the schema file wins.",
                settings.embedding_dim, expected,
            )
        try:
            actual = index_vector_dim(self.index.info())
        except Exception:
            logger.warning("Could not read the vector dimension of index %s", self.index.name, exc_info=True)
            return
        if actual is None:
            logger.warning("Could not find the vector dimension of index %s", self.index.name)
        elif actual != expected:
            raise RuntimeError(
                f"Redis index '{self.index.name}' stores {actual}-dimension vectors, but "
                f"redis/redisvl_schema.yaml expects {expected}. Recreate the index (see "
                "'Recreating the Redis Vector Index' in the README) or restore the old schema."
            )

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
        results = await run_redis(self._search, embedding, namespace, now)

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

    def _store(self, data: dict, key: str, ttl_seconds: int, pointer: str) -> None:
        # ttl sets a Redis EXPIRE on the key, so expired entries free their memory.
        self.index.load([data], keys=[key], ttl=ttl_seconds)
        # Exact-match pointer with the same lifetime, so a repeat of the same prompt
        # can be answered without an embedding call.
        self.client.set(pointer, key, ex=ttl_seconds)

    # ---------- exact match ----------

    def _exact_lookup(self, pointer: str, now: float) -> dict | None:
        entry_key = self.client.get(pointer)
        if entry_key is None:
            return None
        entry_key = _text(entry_key)
        response_text, expires_at = self.client.hmget(entry_key, ["response_text", "expires_at"])
        if response_text is None:
            # The entry was invalidated; drop the pointer that led to it.
            self.client.delete(pointer)
            return None
        if expires_at is not None and float(_text(expires_at)) <= now:
            return None
        return {"id": entry_key, "response_text": _text(response_text), "similarity": 1.0}

    async def exact_lookup(self, namespace: str, prompt_text: str) -> dict | None:
        """The cached entry for this exact prompt (after normalising case and spacing), or None.

        Needs no embedding, so a repeated question skips the Gemini embedding call.
        """
        return await run_redis(self._exact_lookup, exact_key(namespace, prompt_text), time.time())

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
        await run_redis(self._store, data, key, ttl_seconds, exact_key(namespace, prompt_text))
        CACHE_STORES_TOTAL.inc()
        await self.refresh_size()
        return key

    async def increment_hit_count(self, key: str) -> int | None:
        """Bump hit_count; returns the new count, or None if the entry has expired meanwhile."""
        return await run_redis(self._increment_if_exists, keys=[key], args=["hit_count"])

    # ---------- size ----------

    def _count(self) -> int:
        return int(self.index.info().get("num_docs", 0))

    async def count_entries(self) -> int:
        return await run_redis(self._count)

    async def refresh_size(self) -> int:
        count = await self.count_entries()
        CACHE_SIZE.set(count)
        return count

    # ---------- invalidation ----------

    def _entry_key_batches(self, pattern: str = "cache:*"):
        """Yield cache-entry keys matching `pattern` in batches, never holding them all in memory."""
        batch = []
        for key in self.client.scan_iter(match=pattern, count=BATCH_SIZE):
            if _text(key) in LOG_KEYS:
                continue
            batch.append(key)
            if len(batch) >= BATCH_SIZE:
                yield batch
                batch = []
        if batch:
            yield batch

    def _entry_keys(self, pattern: str = "cache:*") -> list:
        return [k for batch in self._entry_key_batches(pattern) for k in batch]

    def _delete_matching(self, pattern: str = "cache:*", model: str | None = None) -> int:
        # Deleting keys while SCAN runs is safe: SCAN still returns every key that
        # exists for the whole scan, and a deleted key is never returned twice.
        deleted = 0
        for batch in self._entry_key_batches(pattern):
            if model is not None:
                pipe = self.client.pipeline(transaction=False)
                for key in batch:
                    pipe.hget(key, "model")
                models = pipe.execute()
                batch = [k for k, m in zip(batch, models) if m is not None and _text(m) == model]
            if batch:
                deleted += self.client.delete(*batch)
        return deleted

    async def _finish_invalidation(self, deleted: int) -> int:
        if deleted:
            CACHE_EVICTIONS_TOTAL.inc(deleted)
        await self.refresh_size()
        return deleted

    async def invalidate_by_prefix(self, prefix: str) -> int:
        return await self._finish_invalidation(await run_redis(self._delete_matching, f"cache:{prefix}*"))

    def _delete_pointers(self, pattern: str) -> None:
        # Exact-match pointers. Not counted as entries: a pointer to a deleted entry is
        # harmless (exact_lookup drops it), this only frees the memory sooner.
        for batch in self._entry_key_batches(pattern):
            self.client.delete(*batch)

    async def invalidate_by_namespace(self, namespace: str) -> int:
        # The trailing colon stops "abc" from also matching namespace "abcd...".
        deleted = await self.invalidate_by_prefix(f"{namespace}:")
        await run_redis(self._delete_pointers, f"exact:{namespace}:*")
        return deleted

    async def invalidate_by_model(self, model: str) -> int:
        # Pointers to the deleted entries are dropped lazily by exact_lookup.
        return await self._finish_invalidation(await run_redis(self._delete_matching, model=model))

    async def invalidate_all(self) -> int:
        deleted = await self._finish_invalidation(await run_redis(self._delete_matching))
        await run_redis(self._delete_pointers, "exact:*")
        return deleted


similarity_engine = SimilarityEngine()
