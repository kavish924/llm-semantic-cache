

import json
import logging
import time
from typing import AsyncIterator

from app.core.embeddings import embedding_client
from app.core.similarity import similarity_engine
from app.core.ttl_classifier import classify_ttl
from app.metrics.prometheus_metrics import (
    LATENCY_MISS_SECONDS,
    AVG_MISS_LATENCY_SECONDS,
)
from app.models.schemas import ChatRequest
from app.proxy.ollama_client import ollama_client

logger = logging.getLogger(__name__)


async def stream_and_cache(
    request: ChatRequest,
    namespace: str,
    prompt_text: str,
    embedding,
    use_cache: bool = True,

) -> AsyncIterator[bytes]:
    start = time.perf_counter()

    

    buffer_parts: list[str] = []

    finish_reason = "stop"
    prompt_tokens = 0
    completion_tokens = 0
    success = False

    try:
        async for chunk in ollama_client.chat_stream(request):


            content = chunk.get("message", {}).get("content")

            if content:
                buffer_parts.append(content)


            if chunk.get("done", False):
                finish_reason = chunk.get("done_reason", "stop")
                prompt_tokens = chunk.get("prompt_eval_count", 0)
                completion_tokens = chunk.get("eval_count", 0)
                success = True

            yield (json.dumps(chunk) + "\n").encode("utf-8")

    except Exception:
        logger.exception("Streaming interrupted")

        error_chunk = {
            "error": "Streaming interrupted",
            "done": True,
        }

        yield (json.dumps(error_chunk) + "\n").encode("utf-8")
        return

    full_response = "".join(buffer_parts).strip()

    if success and full_response:

        elapsed = time.perf_counter() - start

        LATENCY_MISS_SECONDS.labels(
            model=request.model
        ).observe(elapsed)

        gauge = AVG_MISS_LATENCY_SECONDS.labels(
            model=request.model
        )

        previous = gauge._value.get() or elapsed
        gauge.set(previous * 0.9 + elapsed * 0.1)

        # Store only a complete stream, only when the cache is in use, and only
        # for prompts whose TTL tier allows caching. (Before, this block sat
        # outside both checks and raised NameError on bypassed or failed streams.)
        if use_cache and embedding is not None:

            ttl_tier, ttl_seconds = classify_ttl(prompt_text)

            if ttl_tier != "none":

                await similarity_engine.store(
                    embedding=embedding,
                    namespace=namespace,
                    prompt_text=prompt_text,
                    response_text=full_response,
                    model=request.model,
                    ttl_tier=ttl_tier,
                    ttl_seconds=ttl_seconds,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens,
                    finish_reason=finish_reason,
                )