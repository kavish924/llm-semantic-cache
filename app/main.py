import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from app.config import settings

# Configure logging before the modules below create their clients and log.
# Set LOG_LEVEL=DEBUG to see per-request lookup details.
_log_level = settings.log_level.strip().upper()
_valid_log_level = _log_level in logging.getLevelNamesMapping()
logging.basicConfig(
    level=_log_level if _valid_log_level else "INFO",
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
if not _valid_log_level:
    # A typo here used to stop the proxy from starting; fall back instead.
    logging.getLogger(__name__).warning(
        "Unknown LOG_LEVEL %r; using INFO. Use DEBUG, INFO, WARNING, ERROR or CRITICAL.",
        settings.log_level,
    )

from app.api import cache_admin  # noqa: E402
from app.api import cache_stats  # noqa: E402
from app.api import chat  # noqa: E402
from app.api import threshold_tuner  # noqa: E402
from app.metrics.prometheus_metrics import UPSTREAM_ERRORS_TOTAL  # noqa: E402
from app.proxy.upstream import UpstreamError  # noqa: E402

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
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not settings.admin_api_key:
    logging.getLogger(__name__).warning(
        "ADMIN_API_KEY is not set: anyone who can reach this proxy can delete the cache. "
        "Set it before exposing the proxy beyond this machine."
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
        # redis_url is no longer returned: it can contain a password.
        "similarity_threshold": settings.similarity_threshold,
    }



@app.get("/metrics")
async def metrics():
    return Response(
        generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )