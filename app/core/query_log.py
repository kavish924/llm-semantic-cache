

import json
import time

import redis

from app.config import settings

QUERY_LOG_KEY = "cache:query_log"
MAX_LOGGED = 20000


class QueryLog:

    def __init__(self):
        self.client = redis.Redis.from_url(
            settings.redis_url,
            decode_responses=True,
        )

    def log(
        self,
        namespace: str,
        best_similarity: float | None,
        was_hit: bool,
        threshold: float | None = None,
        prompt: str | None = None,
        match: str = "semantic",
    ):
        """
        Record one semantic lookup.

        Args:
            namespace:
                Cache namespace.

            best_similarity:
                Highest similarity found.

            was_hit:
                True if cache hit.

            threshold:
                Threshold used for lookup.

            prompt:
                Optional prompt text (useful for analytics).

            match:
                "semantic" for a vector search, "exact" for an exact-prompt hit.
                Exact hits involve no similarity score, so threshold replay
                leaves them out.
        """

        entry = {
            "namespace": namespace,
            "best_similarity": best_similarity,
            "was_hit": was_hit,
            "threshold": threshold,
            "prompt": prompt,
            "match": match,
            "timestamp": time.time(),
        }

        self.client.lpush(
            QUERY_LOG_KEY,
            json.dumps(entry),
        )

        self.client.ltrim(
            QUERY_LOG_KEY,
            0,
            MAX_LOGGED - 1,
        )

    def all(self) -> list[dict]:
        raw = self.client.lrange(
            QUERY_LOG_KEY,
            0,
            MAX_LOGGED - 1,
        )

        return [json.loads(item) for item in raw]

    def clear(self):
        """
        Clear historical query log.
        """
        self.client.delete(QUERY_LOG_KEY)

    def size(self) -> int:
        """
        Number of logged requests.
        """
        return self.client.llen(QUERY_LOG_KEY)


query_log = QueryLog()