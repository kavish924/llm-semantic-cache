import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from app.core.adaptive_threshold import adaptive_threshold
from app.core.cache_key import build_namespace, extract_user_prompt
from app.core.embeddings import embedding_client
from app.core.near_miss import near_miss_logger
from app.core.query_log import query_log
from app.core.redis_executor import run_redis
from app.core.similarity import similarity_engine
from app.core.ttl_classifier import classify_ttl
from app.metrics.prometheus_metrics import (
    CACHE_BYPASS_TOTAL,
    CACHE_HITS_TOTAL,
    CACHE_MISSES_TOTAL,
    CACHE_REQUESTS_TOTAL,
    ESTIMATED_TIME_SAVED_SECONDS,
    LATENCY_HIT_SECONDS,
    NEAR_MISS_TOTAL,
    SIMILARITY_SCORE,
    STREAM_REQUESTS_TOTAL,
    THRESHOLD_SELECTED,
    avg_miss_latency,
    record_miss_latency,
)
from app.models.schemas import ChatRequest, ChatResponse, ChatResponseMessage
from app.proxy.ollama_client import ollama_client
from app.proxy.streaming import stream_and_cache

logger = logging.getLogger(__name__)

router = APIRouter()


def _response(request: ChatRequest, namespace: str, content: str, cache_status: str,
              raw: dict | None = None, similarity: float | None = None) -> JSONResponse:
    raw = raw or {}
    response = ChatResponse(
        model=request.model,
        namespace=namespace,
        created_at=datetime.now(timezone.utc).isoformat(),
        message=ChatResponseMessage(role="assistant", content=content),
        done=True,
        total_duration=raw.get("total_duration"),
        prompt_eval_count=raw.get("prompt_eval_count"),
        eval_count=raw.get("eval_count"),
        cache_status=cache_status,
        similarity_score=round(similarity, 4) if similarity is not None else None,
    )
    return JSONResponse(content=response.model_dump())


def _stream(request: ChatRequest, namespace: str, prompt_text: str, embedding, use_cache: bool):
    return StreamingResponse(
        stream_and_cache(
            request=request,
            namespace=namespace,
            prompt_text=prompt_text,
            embedding=embedding,
            use_cache=use_cache,
        ),
        media_type="application/x-ndjson",
    )


@router.post("/api/chat")
async def chat(request: ChatRequest):
    start = time.perf_counter()

    CACHE_REQUESTS_TOTAL.labels(model=request.model).inc()
    if request.stream:
        STREAM_REQUESTS_TOTAL.inc()

    namespace = build_namespace(request)
    prompt_text = extract_user_prompt(request)

    if not prompt_text.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    threshold = adaptive_threshold.threshold(prompt_text)
    THRESHOLD_SELECTED.labels(threshold="bypass" if threshold is None else str(threshold)).inc()
    logger.debug("Request: model=%s namespace=%s threshold=%s", request.model, namespace, threshold)

    # ---------- creative prompts skip the cache entirely ----------
    if threshold is None:
        # Counted as bypasses, not misses.
        CACHE_BYPASS_TOTAL.inc()
        if request.stream:
            return _stream(request, namespace, prompt_text, embedding=None, use_cache=False)
        raw = await ollama_client.chat_complete(request)
        return _response(request, namespace, raw["message"]["content"], "bypass", raw)

    # ---------- embedding and cache lookup ----------
    embedding = await embedding_client.embed(prompt_text)
    lookup = await similarity_engine.lookup(
        namespace=namespace,
        embedding=embedding,
        threshold=threshold,
    )

    await run_redis(
        query_log.log,
        namespace=namespace,
        best_similarity=lookup["best_similarity"],
        was_hit=lookup["hit"] is not None,
        threshold=threshold,
        prompt=prompt_text,
    )

    # ---------- hit ----------
    if lookup["hit"]:
        hit = lookup["hit"]

        CACHE_HITS_TOTAL.labels(model=request.model).inc()
        SIMILARITY_SCORE.labels(outcome="hit").observe(hit["similarity"])
        if hit.get("id"):
            await similarity_engine.increment_hit_count(hit["id"])

        elapsed = time.perf_counter() - start
        LATENCY_HIT_SECONDS.labels(model=request.model).observe(elapsed)

        avg_miss = avg_miss_latency(request.model)
        if avg_miss > 0:
            ESTIMATED_TIME_SAVED_SECONDS.labels(model=request.model).inc(max(avg_miss - elapsed, 0))

        return _response(request, namespace, hit["response_text"], "hit", similarity=hit["similarity"])

    # ---------- near miss (still a miss, but logged for threshold tuning) ----------
    if lookup["near_miss"]:
        near = lookup["near_miss"]
        NEAR_MISS_TOTAL.inc()
        SIMILARITY_SCORE.labels(outcome="near_miss").observe(near["similarity"])
        await run_redis(
            near_miss_logger.log,
            prompt=prompt_text,
            similarity=near["similarity"],
            namespace=namespace,
            matched_prompt=near.get("prompt_text", ""),
        )

    # ---------- miss ----------
    CACHE_MISSES_TOTAL.labels(model=request.model).inc()

    if request.stream:
        return _stream(request, namespace, prompt_text, embedding=embedding, use_cache=True)

    raw = await ollama_client.chat_complete(request)
    record_miss_latency(request.model, time.perf_counter() - start)

    response_text = raw.get("message", {}).get("content", "")
    ttl_tier, ttl_seconds = classify_ttl(prompt_text)

    # Never cache an empty answer (e.g. a blocked response), or a prompt whose
    # TTL tier says not to cache.
    if ttl_tier != "none" and response_text.strip():
        await similarity_engine.store(
            embedding=embedding,
            namespace=namespace,
            prompt_text=prompt_text,
            response_text=response_text,
            model=request.model,
            ttl_tier=ttl_tier,
            ttl_seconds=ttl_seconds,
            prompt_tokens=raw.get("prompt_eval_count", 0),
            completion_tokens=raw.get("eval_count", 0),
            finish_reason=raw.get("done_reason", "stop"),
        )

    logger.debug("Request finished in %.2fs", time.perf_counter() - start)
    return _response(request, namespace, response_text, "miss", raw)
