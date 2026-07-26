"""
Phase 4.3 — Near-miss analyzer.

Queries that fell just below the similarity threshold are potential
cache hits if the threshold were slightly lower. We log these to a
capped Redis list so they can be inspected later to tune the threshold
and spot query-normalization opportunities (e.g. stripping filler
words like "please", "can you", "I want to know" before embedding).
"""
import json
import time

import redis

from app.config import settings

NEAR_MISS_LIST_KEY = "cache:near_misses"
MAX_LOGGED = 5000

FILLER_WORDS = [
    "please", "can you", "could you", "i want to know", "i'd like to know",
    "tell me", "explain to me", "help me understand",
]


class NearMissLogger:
    def __init__(self):
        self.client = redis.Redis.from_url(settings.redis_url)

    def log(self, prompt: str, similarity: float, namespace: str, matched_prompt: str):
        entry = {
            "prompt": prompt,
            "matched_prompt": matched_prompt,
            "similarity": similarity,
            "namespace": namespace,
            "timestamp": time.time(),
            "has_filler_words": self._has_filler(prompt),
        }
        self.client.lpush(NEAR_MISS_LIST_KEY, json.dumps(entry))
        self.client.ltrim(NEAR_MISS_LIST_KEY, 0, MAX_LOGGED - 1)

    def _has_filler(self, prompt: str) -> bool:
        lowered = prompt.lower()
        return any(f in lowered for f in FILLER_WORDS)

    def recent(self, limit: int = 100) -> list[dict]:
        raw = self.client.lrange(NEAR_MISS_LIST_KEY, 0, limit - 1)
        return [json.loads(r) for r in raw]

    def stats(self) -> dict:
        entries = self.recent(limit=MAX_LOGGED)
        if not entries:
            return {"count": 0}
        sims = [e["similarity"] for e in entries]
        filler_count = sum(1 for e in entries if e["has_filler_words"])
        return {
            "count": len(entries),
            "avg_similarity": sum(sims) / len(sims),
            "min_similarity": min(sims),
            "max_similarity": max(sims),
            "pct_with_filler_words": round(100 * filler_count / len(entries), 1),
        }


near_miss_logger = NearMissLogger()
