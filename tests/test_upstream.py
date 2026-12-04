import asyncio

import pytest

from app.proxy.upstream import UpstreamError, call_with_retry, is_retryable


class FakeAPIError(Exception):
    """Stands in for google.genai.errors.APIError, which stores the HTTP status as `code`."""

    def __init__(self, code):
        super().__init__(f"HTTP {code}")
        self.code = code


def run(fn, attempts=4, timeout=5):
    return asyncio.run(
        call_with_retry(fn, operation="Generation", attempts=attempts,
                        timeout_seconds=timeout, initial_wait=0.001, max_wait=0.002)
    )


def flaky(failures):
    calls = {"n": 0}

    async def fn():
        calls["n"] += 1
        if failures:
            raise failures.pop(0)
        return "ok"

    return fn, calls


def test_retries_rate_limit_then_succeeds():
    fn, calls = flaky([FakeAPIError(429), FakeAPIError(503)])
    assert run(fn) == "ok"
    assert calls["n"] == 3


def test_rate_limit_after_all_attempts_returns_429():
    fn, calls = flaky([FakeAPIError(429)] * 4)
    with pytest.raises(UpstreamError) as err:
        run(fn)
    assert err.value.status_code == 429 and err.value.retryable
    assert calls["n"] == 4


def test_client_error_is_not_retried():
    fn, calls = flaky([FakeAPIError(400)])
    with pytest.raises(UpstreamError) as err:
        run(fn)
    assert err.value.status_code == 502 and not err.value.retryable
    assert calls["n"] == 1


def test_server_error_after_retries_returns_503():
    fn, _ = flaky([FakeAPIError(500)] * 4)
    with pytest.raises(UpstreamError) as err:
        run(fn)
    assert err.value.status_code == 503


def test_timeout_returns_504():
    async def slow():
        await asyncio.sleep(1)

    with pytest.raises(UpstreamError) as err:
        run(slow, attempts=2, timeout=0.01)
    assert err.value.status_code == 504


def test_retryable_classification():
    assert is_retryable(FakeAPIError(429))
    assert is_retryable(asyncio.TimeoutError())
    assert not is_retryable(FakeAPIError(401))
    assert not is_retryable(ValueError("bad input"))
