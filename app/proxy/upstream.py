"""Retry and error handling for calls to the Gemini API.

Gemini's free tier returns 429 (rate limit) and 503 (overloaded) often under load.
Without retries those errors reached FastAPI unhandled and came back as a bare
500, which is what most failures in the old load test were.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential_jitter,
)

T = TypeVar("T")

# HTTP status codes worth retrying: rate limited, or a transient server problem.
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class UpstreamError(Exception):
    """The model provider failed after all retries. Returned to the client as JSON."""

    def __init__(self, status_code: int, message: str, retryable: bool):
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.retryable = retryable


def status_of(exc: BaseException) -> int | None:
    """HTTP status of a google-genai APIError (it stores it as `code`), else None."""
    code = getattr(exc, "code", None)
    return code if isinstance(code, int) else None


def is_retryable(exc: BaseException) -> bool:
    if isinstance(exc, (asyncio.TimeoutError, ConnectionError)):
        return True
    return status_of(exc) in RETRYABLE_STATUS


def to_upstream_error(exc: BaseException, operation: str) -> UpstreamError:
    """Map a provider exception to the status the proxy should return."""
    status = status_of(exc)
    if isinstance(exc, asyncio.TimeoutError):
        return UpstreamError(504, f"{operation} timed out", retryable=True)
    if status == 429:
        return UpstreamError(429, f"{operation} was rate limited by the provider", retryable=True)
    if status is not None and 400 <= status < 500:
        # Bad key, bad model name, blocked prompt: retrying will not help.
        return UpstreamError(502, f"{operation} was rejected by the provider ({status})", retryable=False)
    return UpstreamError(503, f"{operation} failed: provider unavailable", retryable=True)


async def call_with_retry(
    fn: Callable[[], Awaitable[T]],
    *,
    operation: str,
    attempts: int,
    timeout_seconds: float,
    initial_wait: float = 1.0,
    max_wait: float = 20.0,
) -> T:
    """Run `fn` with a per-attempt timeout, retrying transient failures with backoff.

    Raises UpstreamError when every attempt fails or the error is not retryable.
    """
    try:
        async for attempt in AsyncRetrying(
            retry=retry_if_exception(is_retryable),
            stop=stop_after_attempt(attempts),
            wait=wait_exponential_jitter(initial=initial_wait, max=max_wait),
            reraise=True,
        ):
            with attempt:
                return await asyncio.wait_for(fn(), timeout=timeout_seconds)
    except UpstreamError:
        raise
    except RetryError as exc:  # pragma: no cover - reraise=True makes this unusual
        raise to_upstream_error(exc.last_attempt.exception(), operation) from exc
    except Exception as exc:
        raise to_upstream_error(exc, operation) from exc
    raise AssertionError("unreachable")  # pragma: no cover
