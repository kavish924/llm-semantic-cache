

import asyncio
import logging

import numpy as np
from app.config import settings
from app.proxy.upstream import call_with_retry

try:
    from google import genai
    from google.genai.errors import ClientError
except ImportError:  # pragma: no cover
    genai = None
    ClientError = Exception

logger = logging.getLogger(__name__)

class EmbeddingClient:
    def __init__(self):

        if genai is None:
            raise ImportError(
                "google-genai package is required."
            )

        self.client = genai.Client(
            api_key=settings.gemini_api_key
        )

        self.model = settings.embedding_model

        logger.info("Gemini embedding client ready (model=%s)", self.model)

    async def embed(self, text: str) -> np.ndarray:

        if not text.strip():
            raise ValueError("Cannot embed an empty string.")

        # The async client needs no thread, so concurrent embeddings are not capped
        # by the size of the default thread pool.
        response = await call_with_retry(
            lambda: self.client.aio.models.embed_content(
                model=self.model,
                contents=text,
            ),
            operation="Embedding",
            attempts=settings.embedding_max_attempts,
            timeout_seconds=settings.request_timeout_seconds,
        )

        vector = response.embeddings[0].values

        logger.debug("Embedded with %s (dimension=%d)", self.model, len(vector))

        return np.asarray(vector, dtype=np.float32)

    async def embed_batch(self, texts: list[str]):

        return await asyncio.gather(
            *(self.embed(text) for text in texts)
        )


embedding_client = EmbeddingClient()