

import asyncio
import traceback
from collections.abc import AsyncIterator

from app.config import settings
from app.models.schemas import ChatRequest
from app.proxy.upstream import call_with_retry

try:
    from google import genai
    from google.genai.errors import ClientError
except ImportError:  # pragma: no cover
    genai = None
    ClientError = Exception


class GeminiClient:

    def __init__(self):
        if genai is None:
            raise ImportError(
                "google-genai package is required to use GeminiClient"
            )

        self.client = genai.Client(
            api_key=settings.gemini_api_key
        )

        print("=" * 60)
        print("Gemini initialized")
        print(f"Model : {settings.gemini_model}")
        print("=" * 60)

    def _build_prompt(self, request: ChatRequest) -> str:
        return "\n".join(
            f"{msg.role}: {msg.content}"
            for msg in request.messages
        )

    async def chat_complete(self, request: ChatRequest) -> dict:
        """
        Compatible with Ollama's /api/chat response.
        """

        prompt = self._build_prompt(request)

        print("\n" + "=" * 60)
        print("GEMINI REQUEST")
        print("=" * 60)
        print(prompt)
        print("=" * 60)

        response = await call_with_retry(
            lambda: asyncio.to_thread(
                self.client.models.generate_content,
                model=settings.gemini_model,
                contents=prompt,
            ),
            operation="Generation",
            attempts=settings.llm_max_attempts,
            timeout_seconds=settings.request_timeout_seconds,
        )

        return {
            "model": settings.gemini_model,
            "created_at": None,
            "message": {
                "role": "assistant",
                # .text is None when the response is blocked or empty
                "content": response.text or "",
            },
            "done": True,
        }

    async def chat_stream(
        self,
        request: ChatRequest,
    ) -> AsyncIterator[dict]:
        """
        Streaming response compatible with Ollama.
        """

        prompt = self._build_prompt(request)

        try:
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

        except ClientError as e:
            print("\n" + "=" * 60)
            print("GEMINI STREAM ERROR")
            print("=" * 60)
            print(e)
            print("=" * 60)
            raise

        except Exception:
            traceback.print_exc()
            raise


# Keep this name so existing imports continue working.
ollama_client = GeminiClient()