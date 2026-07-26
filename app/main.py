"""
Application entry point.

Routes
------
/api/chat                     -> Semantic cache proxy
/api/cache/invalidate         -> Manual cache invalidation
/api/cache/near-misses        -> Near-miss analyzer
/api/cache/stats              -> Cache statistics
/api/cache/threshold-test     -> Threshold tuner
/metrics                      -> Prometheus metrics
/health                       -> Health check
"""

from fastapi import FastAPI
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from fastapi.middleware.cors import CORSMiddleware
from app.api import cache_admin
from app.api import chat
from app.api import threshold_tuner
from app.api import cache_stats
from app.config import settings

app = FastAPI(
    title="LLM Semantic Cache Proxy",
    description=(
        "Drop-in Ollama proxy that caches semantically similar requests. "
        "Point your application's base URL here instead of Ollama."
    ),
    version="1.0.0",
)
# ---------------------------------------------------------
# CORS
# ---------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ---------------------------------------------------------
# Routers
# ---------------------------------------------------------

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

# ---------------------------------------------------------
# Health Check
# ---------------------------------------------------------

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "provider": "Gemini",
        "gemini_model": settings.gemini_model,
        "ollama_host": settings.ollama_host,
        "embedding_model": settings.ollama_embed_model,
    }

# ---------------------------------------------------------
# Prometheus Metrics
# ---------------------------------------------------------

@app.get("/metrics")
async def metrics():
    return Response(
        generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )