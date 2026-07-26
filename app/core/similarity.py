"""
Phase 1.2 — Build the similarity lookup.
Phase 1.3 — Implement cache storage.

On every request: embed the prompt, query RedisVL for the nearest
neighbor *within the same namespace* (Phase 1.4 scoping). If cosine
similarity clears the threshold, it's a hit -> return the stored
response. Otherwise it's a miss -> caller forwards to Ollama and then
calls `store()` to write the new entry.
"""
import time
from pathlib import Path
from typing import Optional

import numpy as np
from redisvl.index import SearchIndex
from redisvl.query import VectorQuery
from redisvl.query.filter import Tag

from app.config import settings

from app.metrics.prometheus_metrics import (
    CACHE_LOOKUPS_TOTAL,
    CACHE_STORES_TOTAL,
    CACHE_SIZE,
)

SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent / "redis" / "redisvl_schema.yaml"


class SimilarityEngine:
    def __init__(self):
        self.index = SearchIndex.from_yaml(str(SCHEMA_PATH))
        self.index.connect(settings.redis_url)
        self.index.create(overwrite=False)  # no-op if index already exists

    def _vector_bytes(self, vector: np.ndarray) -> bytes:
        return vector.astype(np.float32).tobytes()
    
    async def lookup(
        self,
        embedding: np.ndarray,
        namespace: str,
        threshold: float | None = None,
        ) -> dict:

        threshold = (
        threshold
        if threshold is not None
        else settings.similarity_threshold
    )

        return await self.lookup_with_near_miss(embedding,namespace,threshold,)

    async def lookup_with_near_miss(
        self, embedding: np.ndarray, namespace: str, threshold: float
    ) -> dict:
        
        CACHE_LOOKUPS_TOTAL.inc()
        print("Namespace:", namespace)
        print("Threshold:", threshold)
        query = VectorQuery(
            vector=self._vector_bytes(embedding),
            vector_field_name="embedding",
            return_fields=[
                "prompt_text", "response_text", "model", "ttl_tier",
                "created_at", "expires_at", "hit_count",
                "prompt_tokens", "completion_tokens", "finish_reason",
            ],
            num_results=settings.top_k_candidates,
            filter_expression=(Tag("namespace") == namespace),
        )
        results = self.index.query(query)
        print("\n========== VECTOR SEARCH ==========")
        print(f"Namespace: {namespace}")
        print(f"Threshold: {threshold}")
        print(f"Candidates returned: {len(results)}")

        if not results:
            print("No candidates found.")
        else:
                for i, top in enumerate(results):
                    print(f"\nCandidate {i+1}")
                    print(top)

                    distance = float(top.get("vector_distance", 1.0))
                    similarity = 1.0 - distance

                    print(f"Distance   : {distance}")
                    print(f"Similarity : {similarity}")

        print("===================================\n")

        if not results:
            return {"hit": None, "near_miss": None, "best_similarity": None}

        top = results[0]
        # RedisVL returns cosine distance; similarity = 1 - distance
        distance = float(top.get("vector_distance", 1.0))
        similarity = 1.0 - distance
        now = time.time()

        expired = float(top.get("expires_at", 0)) < now
        if similarity >= threshold and not expired:
            return {"hit": {**top, "similarity": similarity}, "near_miss": None, "best_similarity": similarity}

        if (threshold - settings.near_miss_margin) <= similarity < threshold:
            return {"hit": None, "near_miss": {**top, "similarity": similarity}, "best_similarity": similarity}

        return {"hit": None, "near_miss": None, "best_similarity": similarity}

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
        """Phase 1.3 — write a full cache entry with metadata."""
        now = time.time()
        key_id = f"{namespace}:{int(now * 1000)}"

        data = {
            "namespace": namespace,
            "prompt_text": prompt_text,
            "response_text": response_text,
            "model": model,
            "ttl_tier": ttl_tier,
            "created_at": now,
            "expires_at": now + ttl_seconds,
            "hit_count": 0,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "finish_reason": finish_reason,
            "embedding": self._vector_bytes(embedding),
        }
        self.index.load([data], id_field=None, keys=[f"cache:{key_id}"],)
        CACHE_STORES_TOTAL.inc()
        return key_id

    async def increment_hit_count(self, key: str):
        client = self.index.client
        client.hincrby(key, "hit_count", 1)

    async def invalidate_by_prefix(self, prefix: str) -> int:
        client = self.index.client
        keys = list(client.scan_iter(match=f"cache:{prefix}*"))
        if keys:
            client.delete(*keys)
        CACHE_SIZE.set(
    sum(
        1
        for _ in client.scan_iter(match="cache:*")
    )
)

        return len(keys)

    async def invalidate_by_namespace(self, namespace: str) -> int:
        return await self.invalidate_by_prefix(namespace)
    

    async def invalidate_by_model(self, model: str) -> int:
        client = self.index.client
        deleted = 0
        for key in client.scan_iter(match="cache:*"):
            if client.hget(key, "model") == model.encode() or client.hget(key, "model") == model:
                client.delete(key)
                deleted += 1
                CACHE_SIZE.set(
    sum(
        1
        for _ in client.scan_iter(match="cache:*")
    )
)

        return deleted
    async def invalidate_all(self) -> int:
 
        client = self.index.client

        keys = list(client.scan_iter(match="cache:*"))

        if keys:
            client.delete(*keys)
        CACHE_SIZE.set(0)

        return len(keys)


similarity_engine = SimilarityEngine()
