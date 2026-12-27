"""ASGI fixture imported only inside the worker spawned by the mixed-load tests."""
import asyncio
from contextvars import ContextVar

# Observe task selection without changing the loop's task factory. The CLI
# imports this module before creating the worker. Only this subprocess sees it.
eager = ContextVar("eager", default=False)
original = asyncio.eager_task_factory
waiting = {}


def marked_factory(loop, coro, **kwargs):
    token = eager.set(True)
    try:
        return original(loop, coro, **kwargs)
    finally:
        eager.reset(token)


asyncio.eager_task_factory = marked_factory


async def app(scope, receive, send):
    path = scope["path"]
    await send({"type": "http.response.start", "status": 200})

    async def part(body, more=True):
        await send({"type": "http.response.body", "body": body, "more_body": more})

    if path == "/chunks":
        for data in (b"abc", b"%\x00?", b"a"*15, b"x"*16, b"", b"d"*16,
                     b"b"*255, b"z"*256, b"c"*255):
            await part(data)
            await asyncio.sleep(0)
        await part(b"end", False)
    elif path.startswith("/hold/"):
        key = path.rsplit("/", 1)[-1]
        gate = waiting[key] = asyncio.Event()
        try:
            await part(b"one")
            await gate.wait()
            if key == "error":
                raise ValueError("expected stream failure")
            await part(b"two", False)
        finally:
            waiting.pop(key, None)
    elif path.startswith("/release/"):
        waiting[path.rsplit("/", 1)[-1]].set()
        await part(b"released", False)
    else:
        await part(b"inline" if eager.get() else b"queued", False)
