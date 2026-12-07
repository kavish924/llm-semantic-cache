import asyncio

import pytest

from app.core.inflight import InFlight


def test_identical_requests_share_one_run():
    async def scenario():
        flight, calls = InFlight(), {"n": 0}

        async def work():
            calls["n"] += 1
            await asyncio.sleep(0.05)
            return "answer"

        results = await asyncio.gather(*(flight.run("k", work) for _ in range(5)))
        return results, calls["n"], len(flight)

    results, calls, remaining = asyncio.run(scenario())
    assert calls == 1
    assert [r for r, _ in results] == ["answer"] * 5
    assert sum(leader for _, leader in results) == 1
    assert remaining == 0  # cleaned up once done


def test_different_keys_run_separately():
    async def scenario():
        flight = InFlight()

        async def work(v):
            await asyncio.sleep(0.01)
            return v

        return await asyncio.gather(flight.run("a", lambda: work(1)), flight.run("b", lambda: work(2)))

    assert asyncio.run(scenario()) == [(1, True), (2, True)]


def test_failure_reaches_every_waiter_and_next_call_retries():
    async def scenario():
        flight, calls = InFlight(), {"n": 0}

        async def failing():
            calls["n"] += 1
            await asyncio.sleep(0.01)
            raise RuntimeError("provider down")

        results = await asyncio.gather(*(flight.run("k", failing) for _ in range(3)), return_exceptions=True)

        async def ok():
            return "ok"

        retry = await flight.run("k", ok)
        return results, calls["n"], retry

    results, calls, retry = asyncio.run(scenario())
    assert calls == 1 and all(isinstance(r, RuntimeError) for r in results)
    assert retry == ("ok", True)


def test_one_waiter_cancelling_does_not_cancel_the_others():
    async def scenario():
        flight = InFlight()

        async def work():
            await asyncio.sleep(0.05)
            return "answer"

        first = asyncio.ensure_future(flight.run("k", work))
        second = asyncio.ensure_future(flight.run("k", work))
        await asyncio.sleep(0.01)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        return await second

    assert asyncio.run(scenario()) == ("answer", False)


def test_failure_with_no_waiters_left_is_not_reported_as_unretrieved():
    import gc

    reported = []

    async def scenario():
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _loop, context: reported.append(context))
        flight = InFlight()

        async def failing():
            await asyncio.sleep(0.02)
            raise RuntimeError("provider down")

        waiter = asyncio.ensure_future(flight.run("k", failing))
        await asyncio.sleep(0.005)
        waiter.cancel()  # the only client disconnects
        await asyncio.sleep(0.05)  # the shared work fails afterwards
        gc.collect()

    asyncio.run(scenario())
    gc.collect()
    assert not [c for c in reported if "never retrieved" in c.get("message", "")]
