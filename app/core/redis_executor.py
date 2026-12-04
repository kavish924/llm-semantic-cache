"""Thread pool reserved for blocking Redis calls.

asyncio.to_thread uses the default executor, which also runs every blocking Gemini
call for its full duration (often 10-30s). With a few misses in flight that pool
fills up, and Redis lookups for cache hits queue behind them. Redis calls are short,
so a separate pool keeps hits fast no matter how many LLM calls are running.
"""

import asyncio
import functools
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable

REDIS_EXECUTOR = ThreadPoolExecutor(max_workers=16, thread_name_prefix="redis")


async def run_redis(fn: Callable[..., Any], *args, **kwargs) -> Any:
    """Run a blocking Redis call on the Redis pool without blocking the event loop."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(REDIS_EXECUTOR, functools.partial(fn, *args, **kwargs))
