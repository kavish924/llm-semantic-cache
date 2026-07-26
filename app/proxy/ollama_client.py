"""
Phase 2.1 — Mirror the Ollama API contract.
Phase 2.2 — Provider routing (Gemini).
"""

import asyncio
from collections.abc import AsyncIterator

from app.config import settings
from app.models.schemas import ChatRequest

try:
    from google import genai
except ImportError:  # pragma: no cover - handled at runtime
    genai = None


class GeminiClient:
    """
    Gemini implementation that mimics the Ollama client interface
    so the rest of the semantic cache project does not change.
    """

    def __init__(self):
        if genai is None:
            raise ImportError("google-genai package is required to use GeminiClient")

        self.client = genai.Client(
            api_key=settings.gemini_api_key
        )

        print("=" * 60)
        print("Gemini initialized")
        print("Model :", settings.gemini_model)
        print("=" * 60)

    def _build_prompt(self, request: ChatRequest) -> str:
        return "\n".join(
            f"{msg.role}: {msg.content}"
            for msg in request.messages
        )

    async def chat_complete(self, request: ChatRequest) -> dict:
        prompt = self._build_prompt(request)

        print("\n" + "=" * 60)
        print("GEMINI REQUEST")
        print("=" * 60)
        print(prompt)
        print("=" * 60)

        # Gemini SDK is synchronous, so run it in a thread
        response = await asyncio.to_thread(
            self.client.models.generate_content,
            model=settings.gemini_model,
            contents=prompt,
        )

        return {
            "model": settings.gemini_model,
            "created_at": None,
            "message": {
                "role": "assistant",
                "content": response.text,
            },
            "done": True,
        }

    async def chat_stream(
        self,
        request: ChatRequest,
    ) -> AsyncIterator[dict]:

        prompt = self._build_prompt(request)

        stream = await asyncio.to_thread(
            lambda: self.client.models.generate_content_stream(
                model=settings.gemini_model,
                contents=prompt,
            )
        )

        for chunk in stream:
            if chunk.text:
                yield {
                    "message": {
                        "role": "assistant",
                        "content": chunk.text,
                    },
                    "done": False,
                }

        yield {"done": True}


# Keep this name so existing imports continue working.
ollama_client = GeminiClient()