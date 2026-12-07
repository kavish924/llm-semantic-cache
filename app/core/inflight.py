"""Group identical requests that arrive while the first one is still being answered.

Without this, 20 users asking the same new question at once all miss the cache and
make 20 Gemini calls. With it, the first request does the work and the others wait
for its result.

Scope: one process. With several workers, each groups its own requests.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Hashable
from typing import Any

logger = logging.getLogger(__name__)


class InFlight:
    def __init__(self):
        self._tasks: dict[Hashable, asyncio.Task] = {}

    def __len__(self) -> int:
        return len(self._tasks)

    async def run(self, key: Hashable, work: Callable[[], Awaitable[Any]]) -> tuple[Any, bool]:
        """Return (result, is_leader).

        The first caller for `key` starts `work`; callers that arrive before it finishes
        get the same result (or exception) with is_leader=False. The work runs as its own
        task, so one caller disconnecting does not cancel it for the others.
        """
        task = self._tasks.get(key)
        leader = task is None
        if leader:
            task = asyncio.ensure_future(work())
            self._tasks[key] = task
            task.add_done_callback(lambda t, k=key: self._finished(k, t))
        return await asyncio.shield(task), leader

    def _finished(self, key: Hashable, task: asyncio.Task) -> None:
        self._tasks.pop(key, None)
        if not task.cancelled() and task.exception() is not None:
            # Reading the exception marks it as retrieved, so asyncio doesn't print
            # "Task exception was never retrieved" when every waiter has gone away.
            # Waiters still awaiting the task receive it as usual.
            logger.debug("Shared request %r failed: %r", key, task.exception())


inflight = InFlight()
