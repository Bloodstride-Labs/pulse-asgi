"""Optional worker-local admission control for HTTP applications."""
import asyncio
import math


class AdmissionLimit:
    """Bound active calls and optional waiters on a single worker event loop."""

    def __init__(self, app, *, active, waiting=0, timeout=0.25, retry_after=1):
        for n, low in ((active, 1), (waiting, 0), (retry_after, 0)):
            if type(n) is not int or not low <= n <= 2**31-1:
                raise ValueError("invalid admission limit")
        if type(timeout) not in (int, float) or not 0 < timeout <= 3600 or not math.isfinite(timeout):
            raise ValueError("invalid queue timeout")
        self.app = app
        self.slots = asyncio.Semaphore(active)
        self.waiting = waiting
        self.timeout = timeout
        self.retry = str(retry_after).encode("ascii")
        self.queued = self.running = self.rejected = self.expired = 0

    async def _reject(self, send):
        self.rejected += 1
        await send({"type": "http.response.start", "status": 503, "headers": [
            (b"retry-after", self.retry), (b"content-length", b"0"),
            (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": b""})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if self.slots.locked():
            if self.queued >= self.waiting:
                return await self._reject(send)
            self.queued += 1
            try:
                async with asyncio.timeout(self.timeout):
                    await self.slots.acquire()
            except TimeoutError:
                acquired = False
                self.expired += 1
            else:
                acquired = True
            finally:
                self.queued -= 1
            if not acquired:
                return await self._reject(send)
        else:
            await self.slots.acquire()
        return await self._serve(scope, receive, send)

    async def _serve(self, scope, receive, send):
        self.running += 1
        try:
            return await self.app(scope, receive, send)
        finally:
            self.running -= 1
            self.slots.release()
