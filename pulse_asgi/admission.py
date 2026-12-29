"""Optional worker-local admission control for HTTP applications."""
import asyncio
import json
import math


class _PressureEndpoint:
    def with_pressure(self, path):
        """Wrap the limiter with an explicit HTTP status route outside its admission queue."""
        if (not isinstance(path, str) or not path.startswith("/") or path == "/"
                or any(c in path for c in "?#") or not path.isprintable()):
            raise ValueError("choose a non-root status path")

        async def endpoint(scope, receive, send):
            if scope["type"] != "http" or scope.get("path") != path:
                return await self(scope, receive, send)
            method = scope.get("method")
            headers = [(b"cache-control", b"no-store")]
            if method in ("GET", "HEAD"):
                status = 200
                data = json.dumps(self.snapshot(), separators=(",", ":")).encode("ascii")
                headers.append((b"content-type", b"application/json"))
            else:
                status, data = 405, b""
                headers.append((b"allow", b"GET, HEAD"))
            headers.append((b"content-length", str(len(data)).encode("ascii")))
            await send({"type": "http.response.start", "status": status, "headers": headers})
            await send({"type": "http.response.body", "body": b"" if method == "HEAD" else data})

        return endpoint


class AdmissionLimit(_PressureEndpoint):
    """Bound active calls and optional waiters on a single worker event loop."""

    def __init__(self, app, *, active, waiting=0, timeout=0.25, retry_after=1):
        for n, low in ((active, 1), (waiting, 0), (retry_after, 0)):
            if type(n) is not int or not low <= n <= 2**31-1:
                raise ValueError("invalid admission limit")
        if type(timeout) not in (int, float) or not 0 < timeout <= 3600 or not math.isfinite(timeout):
            raise ValueError("invalid queue timeout")
        self.capacity = active
        self.app = app
        self.slots = asyncio.Semaphore(active)
        self.waiting = waiting
        self.timeout = timeout
        self.retry = str(retry_after).encode("ascii")
        self.queued = self.running = self.rejected = self.expired = 0
        self._drained = None

    @property
    def draining(self):
        return self._drained is not None

    def start_drain(self):
        """Stop admitting HTTP requests. Existing waiters retain their places."""
        if not self.draining:
            self._drained = asyncio.Event()
            self._notify_idle()

    def _notify_idle(self):
        if self._drained is not None and self.running == self.queued == 0:
            self._drained.set()

    async def wait_drained(self):
        """Wait for admitted calls, including queued calls, to leave the pool."""
        if not self.draining:
            raise RuntimeError("Call start_drain() before waiting")
        await self._drained.wait()

    def snapshot(self):
        """Return only aggregate counters for this event loop."""
        return {"active": self.running, "waiting": self.queued,
                "active_limit": self.capacity, "waiting_limit": self.waiting,
                "rejected": self.rejected, "expired": self.expired}

    async def _reject(self, send):
        self.rejected += 1
        await send({"type": "http.response.start", "status": 503, "headers": [
            (b"retry-after", self.retry), (b"content-length", b"0"),
            (b"cache-control", b"no-store")]})
        await send({"type": "http.response.body", "body": b""})

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        if self.draining:
            return await self._reject(send)
        if self.slots.locked():
            if self.queued >= self.waiting:
                return await self._reject(send)
            self.queued += 1
            acquired = False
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
                # A successful waiter moves to running without yielding.
                # Signalling here on success could report a false idle gap.
                if not acquired:
                    self._notify_idle()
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
            self._notify_idle()


class RouteAdmission(_PressureEndpoint):
    """Independent worker-local limits around one ASGI application."""

    def __init__(self, app, *, routes, default):
        if not isinstance(routes, dict) or not isinstance(default, dict):
            raise TypeError("expected route and default limit dictionaries")
        self.app = app
        self._default = AdmissionLimit(app, **default)
        self._routes = {}
        for prefix, limits in routes.items():
            if (not isinstance(prefix, str) or not prefix.startswith("/")
                    or not prefix.isprintable() or any(c in prefix for c in "?#")
                    or any(part in ("", ".", "..") for part in prefix.split("/")[1:])):
                raise ValueError("expected an absolute, non-root route without a trailing slash")
            if not isinstance(limits, dict):
                raise TypeError("expected a limit dictionary per route")
            self._routes[prefix] = AdmissionLimit(app, **limits)
        self._prefixes = sorted(self._routes, key=len, reverse=True)

    @property
    def draining(self):
        return self._default.draining

    def start_drain(self):
        """Close every pool synchronously on the owning event loop."""
        self._default.start_drain()
        for pool in self._routes.values():
            pool.start_drain()

    async def wait_drained(self):
        await self._default.wait_drained()
        for pool in self._routes.values():
            await pool.wait_drained()

    def snapshot(self):
        """No request paths, headers or query strings appear in this report."""
        return {"default": self._default.snapshot(),
                "routes": {key: pool.snapshot() for key, pool in self._routes.items()}}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope["path"]
        for prefix in self._prefixes:
            if path == prefix or path.startswith(prefix + "/"):
                return await self._routes[prefix](scope, receive, send)
        return await self._default(scope, receive, send)
