"""
Embedding client using Google's Gemini Embedding API.

Replaces the previous Ollama-based implementation while keeping the
same interface so the rest of the semantic cache project does not
need to change.
"""

import asyncio

import numpy as np
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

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

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5),
    )
    async def embed(self, text: str) -> np.ndarray:

        if not text.strip():
            raise ValueError("Cannot embed an empty string.")

        try:

            response = await asyncio.to_thread(
                self.client.models.embed_content,
                model=self.model,
                contents=text,
            )

        except ClientError as e:
            print("\n" + "=" * 60)
            print("GEMINI EMBEDDING ERROR")
            print("=" * 60)
            print(e)
            print("=" * 60)
            raise

        except Exception as e:
            print("\n" + "=" * 60)
            print("UNEXPECTED EMBEDDING ERROR")
            print("=" * 60)
            print(e)
            print("=" * 60)
            raise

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