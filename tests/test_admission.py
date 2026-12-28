import asyncio
import os
from pathlib import Path

import pytest
from pulse_asgi.admission import AdmissionLimit


def test_cancellation_timeout_and_overflow():
    async def scenario():
        gate = asyncio.Event()
        sent = []
        async def emit(event):
            sent.append(event)
        async def app(scope, receive, send):
            await gate.wait()
        limiter = AdmissionLimit(app, active=1, waiting=1, timeout=.05, retry_after=7)
        def request():
            return limiter({"type": "http"}, None, emit)
        first = asyncio.create_task(request())
        await asyncio.sleep(0)
        waiting = asyncio.create_task(request())
        await asyncio.sleep(0)
        assert (limiter.running, limiter.queued) == (1, 1)
        await request()
        assert sent[0]["status"] == 503 and dict(sent[0]["headers"])[b"retry-after"] == b"7"
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        await request()
        assert (limiter.rejected, limiter.expired, limiter.queued) == (2, 1, 0)
        next_call = asyncio.create_task(request())
        await asyncio.sleep(0)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        gate.set()
        await next_call
        assert limiter.running == limiter.queued == 0
    asyncio.run(scenario())


def test_non_http_and_application_errors():
    async def fail(scope, receive, send):
        if scope["type"] == "http":
            raise TimeoutError("from app")
        return scope["type"]
    app = AdmissionLimit(fail, active=1)
    for kind in ("websocket", "lifespan"):
        assert asyncio.run(app({"type": kind}, None, None)) == kind
    for _ in range(2):
        with pytest.raises(TimeoutError, match="from app"):
            asyncio.run(app({"type":"http"}, None, None))
    assert app.running == app.rejected == 0
    for invalid in ({"active": 0}, {"active": True}, {"active": 2, "timeout": float("nan")}):
        with pytest.raises(ValueError):
            AdmissionLimit(fail, **invalid)


async def held(scope, receive, send):
    if scope["path"] == "/hold":
        path = Path(os.environ["ADMISSION_GATE"])
        path.touch()
        while path.exists():
            await asyncio.sleep(.01)
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-length", b"2")]})
    await send({"type": "http.response.body", "body": b"ok"})


limited = AdmissionLimit(held, active=1)


def test_live_overload_and_recovery(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    from .test_apps import server
    from .test_protocol import wait_for

    gate = tmp_path / "started"
    with server("tests.test_admission:limited", "--no-lifespan", env={"ADMISSION_GATE": str(gate)}) as (port, _):
        root = f"http://127.0.0.1:{port}"
        with ThreadPoolExecutor(1) as pool:
            ongoing = pool.submit(httpx.get, root + "/hold", timeout=8)
            try:
                wait_for(gate.exists)
                blocked = httpx.get(root + "/")
                assert blocked.status_code == 503 and blocked.headers["retry-after"] == "1"
            finally:
                gate.unlink(missing_ok=True)
            assert ongoing.result().content == b"ok"
        assert httpx.get(root + "/").status_code == 200
