import json
import logging
import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from app.core.adaptive_threshold import adaptive_threshold
from app.core.cache_key import build_namespace, extract_user_prompt, normalize_prompt
from app.core.embeddings import embedding_client
from app.core.inflight import inflight
from app.core.near_miss import near_miss_logger
from app.core.query_log import query_log
from app.core.redis_executor import run_redis
from app.core.similarity import similarity_engine
from app.core.ttl_classifier import classify_ttl
from app.metrics.prometheus_metrics import (
    CACHE_BYPASS_TOTAL,
    COALESCED_REQUESTS_TOTAL,
    EXACT_HITS_TOTAL,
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


def _hit_response(request: ChatRequest, namespace: str, content: str, similarity: float):
    """A cached answer, in the format the client asked for.

    Streaming clients read NDJSON line by line, so for stream=true the answer is sent
    as a stream too: one message chunk, then a final done line, like a short miss.
    """
    if not request.stream:
        return _response(request, namespace, content, "hit", similarity=similarity)

    meta = {"model": request.model, "namespace": namespace, "cache_status": "hit",
            "similarity_score": round(similarity, 4)}
    created_at = datetime.now(timezone.utc).isoformat()

    async def lines():
        yield (json.dumps({**meta, "created_at": created_at,
                           "message": {"role": "assistant", "content": content},
                           "done": False}) + "\n").encode("utf-8")
        yield (json.dumps({**meta, "created_at": created_at, "done": True}) + "\n").encode("utf-8")

    return StreamingResponse(lines(), media_type="application/x-ndjson")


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


async def _record_hit(request: ChatRequest, entry_id: str | None, similarity: float, start: float) -> None:
    CACHE_HITS_TOTAL.labels(model=request.model).inc()
    SIMILARITY_SCORE.labels(outcome="hit").observe(similarity)
    if entry_id:
        await similarity_engine.increment_hit_count(entry_id)

    elapsed = time.perf_counter() - start
    LATENCY_HIT_SECONDS.labels(model=request.model).observe(elapsed)

    avg_miss = avg_miss_latency(request.model)
    if avg_miss > 0:
        ESTIMATED_TIME_SAVED_SECONDS.labels(model=request.model).inc(max(avg_miss - elapsed, 0))


async def _semantic_lookup(namespace: str, prompt_text: str, threshold: float):
    """Embed the prompt, search the vector index, and log the result. Returns (embedding, lookup)."""
    embedding = await embedding_client.embed(prompt_text)
    lookup = await similarity_engine.lookup(namespace=namespace, embedding=embedding, threshold=threshold)

    await run_redis(
        query_log.log,
        namespace=namespace,
        best_similarity=lookup["best_similarity"],
        was_hit=lookup["hit"] is not None,
        threshold=threshold,
        prompt=prompt_text,
    )

    # A near miss is still a miss, but it is logged for threshold tuning.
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
    return embedding, lookup


async def _answer(request: ChatRequest, namespace: str, prompt_text: str, threshold: float, start: float) -> dict:
    """Semantic lookup, then Gemini on a miss. Shared by identical requests in flight."""
    embedding, lookup = await _semantic_lookup(namespace, prompt_text, threshold)

    if lookup["hit"]:
        hit = lookup["hit"]
        await _record_hit(request, hit.get("id"), hit["similarity"], start)
        return {"status": "hit", "content": hit["response_text"], "similarity": hit["similarity"],
                "entry_id": hit.get("id"), "raw": None}

    CACHE_MISSES_TOTAL.labels(model=request.model).inc()
    raw = await ollama_client.chat_complete(request)
    record_miss_latency(request.model, time.perf_counter() - start)

    response_text = raw.get("message", {}).get("content", "")
    ttl_tier, ttl_seconds = classify_ttl(prompt_text)

    entry_id = None
    # Never cache an empty answer (e.g. a blocked response), or a prompt whose
    # TTL tier says not to cache.
    if ttl_tier != "none" and response_text.strip():
        entry_id = await similarity_engine.store(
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

    return {"status": "miss", "content": response_text, "similarity": None, "entry_id": entry_id, "raw": raw}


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

    # ---------- exact match: a repeated question needs no embedding call ----------
    exact = await similarity_engine.exact_lookup(namespace, prompt_text)
    if exact:
        EXACT_HITS_TOTAL.inc()
        await run_redis(
            query_log.log, namespace=namespace, best_similarity=1.0, was_hit=True,
            threshold=threshold, prompt=prompt_text, match="exact",
        )
        await _record_hit(request, exact["id"], 1.0, start)
        return _hit_response(request, namespace, exact["response_text"], 1.0)

    # ---------- streaming: semantic lookup, then stream a miss ----------
    if request.stream:
        embedding, lookup = await _semantic_lookup(namespace, prompt_text, threshold)
        if lookup["hit"]:
            hit = lookup["hit"]
            await _record_hit(request, hit.get("id"), hit["similarity"], start)
            return _hit_response(request, namespace, hit["response_text"], hit["similarity"])
        CACHE_MISSES_TOTAL.labels(model=request.model).inc()
        return _stream(request, namespace, prompt_text, embedding=embedding, use_cache=True)

    # ---------- semantic lookup and generation, shared by identical requests in flight ----------
    outcome, leader = await inflight.run(
        (namespace, normalize_prompt(prompt_text)),
        lambda: _answer(request, namespace, prompt_text, threshold, start),
    )

    if leader:
        logger.debug("Request finished in %.2fs", time.perf_counter() - start)
        return _response(request, namespace, outcome["content"], outcome["status"], outcome["raw"],
                         similarity=outcome["similarity"])

    # Another request with the same prompt did the work and this one shares its answer.
    COALESCED_REQUESTS_TOTAL.inc()
    if outcome["entry_id"] is None:
        # Nothing was cached (e.g. an empty or blocked answer), so this is not a cache
        # hit: report it as the miss it shared, without hit metrics.
        CACHE_MISSES_TOTAL.labels(model=request.model).inc()
        return _response(request, namespace, outcome["content"], "miss", outcome["raw"])
    # The answer is in the cache for this exact prompt, so it counts as a hit.
    await _record_hit(request, outcome["entry_id"], 1.0, start)
    return _response(request, namespace, outcome["content"], "hit", similarity=1.0)
