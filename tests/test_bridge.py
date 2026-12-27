import asyncio
import contextvars
import threading
import pytest
from pulse_asgi.runtime import _drive


def test_suspended_callbacks():
    key = contextvars.ContextVar("key")

    async def main():
        loop = asyncio.get_running_loop()
        ident = threading.get_ident()

        async def check(i):
            key.set(i)

            async def app(x):
                await asyncio.sleep(0.001)
                assert asyncio.get_running_loop() is loop
                assert threading.get_ident() == ident and key.get() == i
                return x + i

            assert await _drive(90, app) == 42 + i

        async def fail(x):
            await asyncio.sleep(0)
            raise LookupError(x)

        await asyncio.gather(*(check(i) for i in range(100)))
        with pytest.raises(LookupError, match="42"):
            await _drive(90, fail)
        task = asyncio.create_task(_drive(90, asyncio.sleep))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(main(), debug=True)
