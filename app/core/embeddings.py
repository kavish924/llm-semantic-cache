import httpx
import numpy as np
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings


class EmbeddingClient:
    def __init__(self, host=None, model=None):
        self.host = (host or settings.ollama_host).rstrip("/")
        self.model = model or settings.ollama_embed_model

        self.client = httpx.AsyncClient(
            timeout=30.0,
            limits=httpx.Limits(
                max_connections=20,
                max_keepalive_connections=10,
            ),
        )

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.5),
    )
    async def embed(self, text: str) -> np.ndarray:

        if not text.strip():
            raise ValueError("Cannot embed an empty string.")

        response = await self.client.post(
            f"{self.host}/api/embed",
            json={
                "model": self.model,
                "input": text,
            },
        )

        if response.status_code == 404:
            response = await self.client.post(
                f"{self.host}/api/embeddings",
                json={
                    "model": self.model,
                    "prompt": text,
                },
            )

        response.raise_for_status()

        data = response.json()

        print({
            "model": data.get("model"),
            "load_duration": data.get("load_duration"),
            "total_duration": data.get("total_duration"),
        })

        if "embeddings" in data:
            vector = data["embeddings"][0]

        elif "embedding" in data:
            vector = data["embedding"]

        else:
            raise RuntimeError(
                f"Unexpected embedding response:\n{data}"
            )

        return np.asarray(vector, dtype=np.float32)

    async def embed_batch(self, texts: list[str]):
        import asyncio
        return await asyncio.gather(
            *(self.embed(text) for text in texts)
        )


embedding_client = EmbeddingClient()