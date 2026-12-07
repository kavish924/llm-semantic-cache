import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

from app.core.redis_executor import run_redis


def test_redis_calls_do_not_wait_for_a_busy_default_executor():
    """Slow LLM calls fill the default executor; Redis work must still run."""
    release = threading.Event()

    async def scenario():
        loop = asyncio.get_running_loop()
        loop.set_default_executor(ThreadPoolExecutor(max_workers=1))
        # Occupy the only default worker, as a long Gemini call would.
        blocked = loop.run_in_executor(None, release.wait, 5)
        try:
            return await asyncio.wait_for(run_redis(lambda a, b=0: a + b, 40, b=2), timeout=1)
        finally:
            release.set()
            await blocked

    assert asyncio.run(scenario()) == 42
