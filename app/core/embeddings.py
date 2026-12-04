

import asyncio

import numpy as np
from app.config import settings
from app.proxy.upstream import call_with_retry

try:
    from google import genai
    from google.genai.errors import ClientError
except ImportError:  # pragma: no cover
    genai = None
    ClientError = Exception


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

        print("=" * 60)
        print("Gemini Embedding Client Initialized")
        print(f"Embedding Model : {self.model}")
        print("=" * 60)

    async def embed(self, text: str) -> np.ndarray:

        if not text.strip():
            raise ValueError("Cannot embed an empty string.")

        response = await call_with_retry(
            lambda: asyncio.to_thread(
                self.client.models.embed_content,
                model=self.model,
                contents=text,
            ),
            operation="Embedding",
            attempts=settings.embedding_max_attempts,
            timeout_seconds=settings.request_timeout_seconds,
        )

        vector = response.embeddings[0].values

        print(
            {
                "provider": "Gemini",
                "model": self.model,
                "dimension": len(vector),
            }
        )

        return np.asarray(vector, dtype=np.float32)

    async def embed_batch(self, texts: list[str]):

        return await asyncio.gather(
            *(self.embed(text) for text in texts)
        )


embedding_client = EmbeddingClient()