import json
import logging
import time
from typing import AsyncIterator

from app.core.similarity import similarity_engine
from app.core.ttl_classifier import classify_ttl
from app.metrics.prometheus_metrics import STREAM_CACHE_STORES_TOTAL, record_miss_latency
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
        yield (json.dumps({"error": "Streaming interrupted", "done": True}) + "\n").encode("utf-8")
        return

    full_response = "".join(buffer_parts).strip()
    if not (success and full_response):
        return

    # Bypassed (creative) prompts are not misses, so only cached paths feed the miss latency.
    if not use_cache or embedding is None:
        return

    record_miss_latency(request.model, time.perf_counter() - start)

    # Store only a complete stream, and only for prompts whose TTL tier allows caching.
    ttl_tier, ttl_seconds = classify_ttl(prompt_text)
    if ttl_tier == "none":
        return

    try:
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
        STREAM_CACHE_STORES_TOTAL.inc()
    except Exception:
        # The client already has the full answer; a failed store must not break the stream.
        logger.exception("Could not cache streamed response")
