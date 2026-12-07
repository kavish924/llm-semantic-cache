

import asyncio
import logging
from collections.abc import AsyncIterator

from app.config import settings
from app.models.schemas import ChatRequest
from app.proxy.upstream import UpstreamError, call_with_retry

try:
    from google import genai
    from google.genai.errors import ClientError
except ImportError:  # pragma: no cover
    genai = None
    ClientError = Exception

logger = logging.getLogger(__name__)


class GeminiClient:

    def __init__(self):
        if genai is None:
            raise ImportError(
                "google-genai package is required to use GeminiClient"
            )

        self.client = genai.Client(
            api_key=settings.gemini_api_key
        )

        logger.info("Gemini generation client ready (model=%s)", settings.gemini_model)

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

        logger.debug("Gemini request (%d chars)", len(prompt))

        # Async client: a slow generation holds no thread, so concurrent misses are
        # not capped by the size of the default thread pool.
        response = await call_with_retry(
            lambda: self.client.aio.models.generate_content(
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
            # The async client streams without blocking the event loop. (Iterating the
            # sync stream here blocked every other request until the answer finished.)
            # Opening the stream is retried like other calls; a failure mid-stream is not,
            # since part of the answer has already been sent.
            stream = await call_with_retry(
                lambda: self.client.aio.models.generate_content_stream(
                    model=settings.gemini_model,
                    contents=prompt,
                ),
                operation="Generation",
                attempts=settings.llm_max_attempts,
                timeout_seconds=settings.request_timeout_seconds,
            )

            iterator = stream.__aiter__()
            while True:
                # Idle timeout per chunk: a stream that stalls without closing would
                # otherwise hold the request open forever.
                try:
                    chunk = await asyncio.wait_for(
                        iterator.__anext__(), timeout=settings.request_timeout_seconds
                    )
                except StopAsyncIteration:
                    break
                except asyncio.TimeoutError:
                    raise UpstreamError(
                        504,
                        f"Generation stream stalled for {settings.request_timeout_seconds}s",
                        retryable=True,
                    ) from None
                if chunk.text:
                    yield {
                        "message": {
                            "role": "assistant",
                            "content": chunk.text,
                        },
                        "done": False,
                    }

            yield {"done": True}

        except Exception:
            logger.exception("Gemini stream error")
            raise


# Keep this name so existing imports continue working.
ollama_client = GeminiClient()