# cspell:ignore ollama
"""
The core proxy route. Mirrors Ollama's native /api/chat contract so
any application pointed at this proxy instead of Ollama directly works
with zero code changes.

Flow:
1. Build namespace
2. Select adaptive threshold
3. Embed prompt
4. Semantic cache lookup
5. HIT  -> return cached response
6. MISS -> stream or call Ollama, cache response
"""

import time
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse

from app.core.adaptive_threshold import adaptive_threshold
from app.core.cache_key import build_namespace, extract_user_prompt
from app.core.embeddings import embedding_client
from app.core.near_miss import near_miss_logger
from app.core.query_log import query_log
from app.core.similarity import similarity_engine
from app.core.ttl_classifier import classify_ttl
from app.metrics.prometheus_metrics import (
    AVG_MISS_LATENCY_SECONDS,
    CACHE_HITS_TOTAL,
    CACHE_MISSES_TOTAL,
    CACHE_REQUESTS_TOTAL,
    ESTIMATED_TIME_SAVED_SECONDS,
    LATENCY_HIT_SECONDS,
    LATENCY_MISS_SECONDS,
    SIMILARITY_SCORE,
)
from app.models.schemas import ChatRequest, ChatResponse, ChatResponseMessage
from app.proxy.ollama_client import ollama_client
from app.proxy.streaming import stream_and_cache

router = APIRouter()


@router.post("/api/chat")
async def chat(request: ChatRequest):

    start = time.perf_counter()


    CACHE_REQUESTS_TOTAL.labels(
        model=request.model
    ).inc()

  
    namespace = build_namespace(request)
    prompt_text = extract_user_prompt(request)

    print("=" * 60)
    print("PROMPT:", prompt_text)
    print("NAMESPACE:", namespace)
    print("MODEL:", request.model)
    print("=" * 60)
    # Validate prompt
    if not prompt_text.strip():
        raise HTTPException(status_code=400, detail="Prompt cannot be empty.")

    threshold = adaptive_threshold.threshold(prompt_text)


    if threshold is None:

        CACHE_MISSES_TOTAL.labels(
            model=request.model
        ).inc()

        if request.stream:

            return StreamingResponse(
                stream_and_cache(
                    request=request,
                    namespace=namespace,
                    prompt_text=prompt_text,
                    embedding=None,
                    use_cache=False,
                ),
                media_type="application/x-ndjson",
            )
        raw = await ollama_client.chat_complete(request)

        response = ChatResponse(
            model=request.model,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            message=ChatResponseMessage(
                role="assistant",
                content=raw["message"]["content"],
            ),
            done=True,
            total_duration=raw.get("total_duration"),
            prompt_eval_count=raw.get("prompt_eval_count"),
            eval_count=raw.get("eval_count"),
            cache_status="bypass",
        )

        return JSONResponse(
            content=response.model_dump()
        )
    # embedding and cache lookup
    print("STEP 1 - Embedding")
    t = time.perf_counter()
    embedding = await embedding_client.embed(prompt_text)
    print(f"STEP 1 DONE ({time.perf_counter() - t:.2f}s)")

    print("STEP 2 - Cache Lookup")
    t = time.perf_counter()
    lookup = await similarity_engine.lookup(
    namespace=namespace,
    embedding=embedding,
    threshold=threshold,
)
    print(f"STEP 2 DONE ({time.perf_counter() - t:.2f}s)")
   
    query_log.log(
        namespace=namespace,
        best_similarity=lookup["best_similarity"],
        was_hit=lookup["hit"] is not None,
        threshold=threshold,
        prompt=prompt_text,
    )

 
    if lookup["hit"]:

        hit = lookup["hit"]

        CACHE_HITS_TOTAL.labels(
            model=request.model
        ).inc()

        SIMILARITY_SCORE.labels(
            outcome="hit"
        ).observe(
            hit["similarity"]
        )

        elapsed = time.perf_counter() - start

        LATENCY_HIT_SECONDS.labels(
            model=request.model
        ).observe(elapsed)

        avg_miss = (
            AVG_MISS_LATENCY_SECONDS
            .labels(model=request.model)
            ._value.get()
            or 0
        )

        if avg_miss > 0:

            ESTIMATED_TIME_SAVED_SECONDS.labels(
                model=request.model
            ).inc(
                max(avg_miss - elapsed, 0)
            )

        response = ChatResponse(
            model=request.model,
            created_at=datetime.now(
                timezone.utc
            ).isoformat(),
            message=ChatResponseMessage(
                role="assistant",
                content=hit["response_text"],
            ),
            done=True,
            cache_status="hit",
            similarity_score=round(
                hit["similarity"],
                4,
            ),
        )

        return JSONResponse(
            content=response.model_dump()
        )

    
    if lookup["near_miss"]:

        near = lookup["near_miss"]

        SIMILARITY_SCORE.labels(
            outcome="near_miss"
        ).observe(
            near["similarity"]
        )

        near_miss_logger.log(
            prompt=prompt_text,
            similarity=near["similarity"],
            namespace=namespace,
            matched_prompt=near.get(
                "prompt_text",
                "",
            ),
        )

    
    CACHE_MISSES_TOTAL.labels(
        model=request.model
    ).inc()
  

    if request.stream:

        return StreamingResponse(
            stream_and_cache(
                request=request,
                namespace=namespace,
                prompt_text=prompt_text,
                embedding=embedding,
                use_cache=True,
            ),
            media_type="application/x-ndjson",
        )

    print("STEP 3 - Ollama")
    t = time.perf_counter()
    raw = await ollama_client.chat_complete(request)
    print(f"STEP 3 DONE ({time.perf_counter() - t:.2f}s)")

    elapsed = time.perf_counter() - start

   
    LATENCY_MISS_SECONDS.labels(
        model=request.model
    ).observe(elapsed)

    gauge = AVG_MISS_LATENCY_SECONDS.labels(
        model=request.model
    )

    previous = gauge._value.get() or elapsed

    # Exponential Moving Average
    gauge.set(
        previous * 0.9 + elapsed * 0.1
    )

    
    response_text = raw.get(
        "message",
        {},
    ).get(
        "content",
        "",
    )
    ttl_tier, ttl_seconds = classify_ttl(
        prompt_text
    )
    if ttl_tier != "none":
        print("STEP 4 - Cache Store")
    t = time.perf_counter()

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

    print(f"STEP 4 DONE ({time.perf_counter() - t:.2f}s)")
    response = ChatResponse(
        model=request.model,
        created_at=datetime.now(
            timezone.utc
        ).isoformat(),
        message=ChatResponseMessage(
            role="assistant",
            content=response_text,
        ),
        done=True,
        total_duration=raw.get(
            "total_duration"
        ),
        prompt_eval_count=raw.get(
            "prompt_eval_count"
        ),
        eval_count=raw.get(
            "eval_count"
        ),
        cache_status="miss",
    )
    print(f"TOTAL REQUEST TIME: {time.perf_counter() - start:.2f}s")
    return JSONResponse(
        content=response.model_dump()
    )