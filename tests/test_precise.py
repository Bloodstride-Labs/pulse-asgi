import asyncio
import contextvars
import time

import pytest
from pulse_asgi.precise import PreciseLoop


def test_deadlines_context_and_cancellation():
    async def exercise():
        loop = asyncio.get_running_loop()
        assert isinstance(loop, PreciseLoop)
        tag = contextvars.ContextVar("tag", default="default")
        seen = []
        tag.set("first")
        handle = loop.call_later(.008, lambda: seen.append(tag.get()))
        tag.set("changed")
        early = loop.call_later(.001, seen.append, "cancelled")
        early.cancel()
        early.cancel()
        assert early.cancelled() and not handle.cancelled()
        clock = time.monotonic_ns()
        await asyncio.sleep(.015)
        assert time.monotonic_ns() - clock >= 15_000_000
        assert seen == ["first"]
        assert not loop._deadlines
        for _ in range(1024):
            loop.call_later(.01, seen.append, "stale").cancel()
        await asyncio.sleep(.025)
        assert seen == ["first"] and not loop._deadlines
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(.005):
                await asyncio.sleep(.2)
    asyncio.run(exercise(), loop_factory=PreciseLoop)


def test_close_pending_timers():
    loop = PreciseLoop()
    handle = loop.call_later(.2, lambda: None)
    loop.close()
    loop.close()
    assert handle.cancelled() and loop._timer_fd == -1


def test_live_timer_mode():
    import httpx
    from .test_apps import server
    with server("bench.apps:fast", "--precise-timers", "--coalesce-streams", "--starts-per-turn", "2") as (port, _):
        with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            for _ in range(4):
                start = time.perf_counter()
                response = client.get("/delay")
                assert response.status_code == 200 and response.json()["ok"]
                assert time.perf_counter()-start >= .010
                assert client.get("/stream").content == b"x"*8192
                assert client.post("/upload", content=b"x"*65536).json() == {"bytes":65536}

def test_fair_start_waiter_cancellation():
    from pulse_asgi.runtime import FairStarts

    async def exercise():
        gate = FairStarts(asyncio.get_running_loop(), 2)
        invoked = []

        async def app(scope, receive, send):
            invoked.append(scope["index"])
            await asyncio.sleep(0)

        def create(index):
            return asyncio.create_task(gate(app, {"type":"http", "index":index}, None, None))

        tasks = [create(i) for i in range(12)]
        await asyncio.sleep(0)
        assert invoked == [0, 1]
        tasks[5].cancel()
        results = await asyncio.gather(*tasks, return_exceptions=True)
        assert isinstance(results[5], asyncio.CancelledError)
        assert invoked == [i for i in range(12) if i != 5]
        await create(12)
        assert invoked[-1] == 12

    asyncio.run(exercise(), loop_factory=PreciseLoop)
