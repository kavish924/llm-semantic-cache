

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.api import cache_admin
from app.api import cache_stats
from app.api import chat
from app.api import threshold_tuner
from app.config import settings
from app.metrics.prometheus_metrics import UPSTREAM_ERRORS_TOTAL
from app.proxy.upstream import UpstreamError

app = FastAPI(
    title="LLM Semantic Cache Proxy",
    description=(
        "Semantic cache proxy for LLM applications using "
        "Gemini Embeddings, Redis Vector Search, and Gemini Generation."
    ),
    version="2.0.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(UpstreamError)
async def upstream_error_handler(request: Request, exc: UpstreamError):
    """Provider failures become a clear JSON error instead of a bare 500."""
    UPSTREAM_ERRORS_TOTAL.labels(status=str(exc.status_code)).inc()
    headers = {"Retry-After": "10"} if exc.retryable else None
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": exc.message, "retryable": exc.retryable},
        headers=headers,
    )


app.include_router(
    chat.router,
    tags=["Chat"],
)

app.include_router(
    cache_admin.router,
    tags=["Cache Admin"],
)

app.include_router(
    threshold_tuner.router,
    tags=["Threshold Tuner"],
)

app.include_router(
    cache_stats.router,
    tags=["Cache Stats"],
)

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "provider": "Google Gemini",
        "generation_model": settings.gemini_model,
        "embedding_model": settings.embedding_model,
        "redis_url": settings.redis_url,
        "similarity_threshold": settings.similarity_threshold,
    }



@app.get("/metrics")
async def metrics():
    return Response(
        generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )