import asyncio
import os
from pathlib import Path

import pytest
from pulse_asgi.admission import AdmissionLimit, RouteAdmission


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

observed = limited.with_pressure("/internal/pressure")


def test_pressure_during_queue_expiry_and_cancellation():
    import json

    async def scenario():
        gate = asyncio.Event()

        async def app(scope, receive, send):
            await gate.wait()

        async def discard(message):
            pass

        limit = AdmissionLimit(app, active=1, waiting=1, timeout=.05)
        probe = limit.with_pressure("/private")
        for path in ("", "/", "a", "/bad?x", "/bad#fragment"):
            with pytest.raises(ValueError):
                limit.with_pressure(path)

        async def read():
            events = []

            async def send(message):
                events.append(message)

            await probe({"type":"http", "path":"/private", "method":"GET",
                         "query_string":b"secret=private-marker", "headers":[(b"x", b"token")]},
                        None, send)
            assert b"private" not in events[1]["body"]
            return json.loads(events[1]["body"])

        first = asyncio.create_task(limit({"type":"http"}, None, discard))
        await asyncio.sleep(0)
        waiter = asyncio.create_task(limit({"type":"http"}, None, discard))
        await asyncio.sleep(0)
        expected = dict(active=1, waiting=1, active_limit=1, waiting_limit=1, rejected=0, expired=0)
        assert all(row == expected for row in await asyncio.gather(*(read() for _ in range(12))))
        await waiter
        assert await read() == dict(expected, waiting=0, rejected=1, expired=1)
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first
        assert await read() == dict(expected, active=0, waiting=0, rejected=1, expired=1)

    asyncio.run(scenario())


def test_live_pressure_under_load(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    from .test_apps import server
    from .test_protocol import wait_for

    gate = tmp_path / "held"
    with server("tests.test_admission:observed", "--no-lifespan", env={"ADMISSION_GATE": str(gate)}) as (port, _):
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client, ThreadPoolExecutor(1) as pool:
            held_request = pool.submit(client.get, "/hold")
            try:
                wait_for(gate.exists)
                assert client.get("/blocked").status_code == 503
                report = client.get("/internal/pressure")
                assert report.json()["active"] == report.json()["rejected"] == 1
                assert report.headers["cache-control"] == "no-store"
                head = client.head("/internal/pressure")
                assert not head.content and head.headers["content-length"] == report.headers["content-length"]
                assert client.post("/internal/pressure").status_code == 405
            finally:
                gate.unlink(missing_ok=True)
            assert held_request.result().content == b"ok"
            assert client.get("/internal/pressure").json()["active"] == 0

def test_route_admission():
    async def scenario():
        release = asyncio.Event()
        started = asyncio.Event()
        messages = []

        async def emit(message):
            messages.append(message)

        async def app(scope, receive, send):
            if scope.get("path") == "/bulk/hold":
                started.set()
                await release.wait()
            return scope["type"]

        limits = {"/bulk": {"active": 1, "waiting": 1, "timeout": 5, "retry_after": 9},
                  "/bulk/health": {"active": 1}}
        pools = RouteAdmission(app, routes=limits, default={"active": 1})
        def request(path):
            return pools({"type": "http", "path": path, "query_string": b"secret"}, None, emit)

        first = asyncio.create_task(request("/bulk/hold"))
        await asyncio.wait_for(started.wait(), timeout=2)
        waiting = asyncio.create_task(request("/bulk"))
        await asyncio.sleep(0)
        assert pools.snapshot()["routes"]["/bulk"]["waiting"] == 1
        await request("/bulk/healthier")
        assert messages[0]["status"] == 503
        assert dict(messages[0]["headers"])[b"retry-after"] == b"9"
        for path in ("/bulk/health", "/bulk/health/live", "/bulky", "/"):
            assert await asyncio.wait_for(request(path), timeout=1) == "http"
        for kind in ("lifespan", "websocket"):
            assert await pools({"type": kind}, None, emit) == kind
        waiting.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiting
        assert pools.snapshot()["routes"]["/bulk"]["waiting"] == 0
        release.set()
        await first
        assert await request("/bulk/again") == "http"
        assert pools.snapshot()["routes"]["/bulk"]["active"] == 0
        assert pools.snapshot()["default"]["rejected"] == 0
        for prefix in ("", "/", "bulk", "/x/", "/x//a", "/./a", "/x/..", "/x?a", "/x#b"):
            with pytest.raises(ValueError):
                RouteAdmission(app, routes={prefix: {"active": 1}}, default={"active": 1})
        with pytest.raises(ValueError):
            RouteAdmission(app, routes={"/bad": {"active": 0}}, default={"active": 1})
    asyncio.run(scenario())


async def routed_app(scope, receive, send):
    if scope["type"] == "lifespan":
        while True:
            event = await receive()
            with Path(os.environ["ROUTE_EVENTS"]).open("a", encoding="utf8") as log:
                log.write(event["type"] + "\n")
            await send({"type": event["type"] + ".complete"})
            if event["type"] == "lifespan.shutdown":
                return
    path = "/hold" if scope["path"] == "/bulk/hold" else "/"
    await held(dict(scope, path=path), receive, send)


routed = RouteAdmission(routed_app, routes={"/bulk": {"active": 1}},
                        default={"active": 2}).with_pressure("/internal/pools")


def test_live_route_isolation_and_lifespan(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    from .test_apps import server
    from .test_protocol import wait_for

    gate, events = tmp_path / "held", tmp_path / "events"
    env = {"ADMISSION_GATE": str(gate), "ROUTE_EVENTS": str(events)}
    with server("tests.test_admission:routed", env=env) as (port, _):
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client, ThreadPoolExecutor(1) as pool:
            pending = pool.submit(client.get, "/bulk/hold")
            try:
                wait_for(gate.exists)
                assert client.get("/bulk?test=1").status_code == 503
                assert client.get("/bulkhead").status_code == 200
                assert client.get("/health").status_code == 200
                pressure = client.get("/internal/pools").json()
                assert pressure["routes"]["/bulk"]["active"] == 1
                assert pressure["default"]["rejected"] == 0
                assert not pending.done()
            finally:
                gate.unlink(missing_ok=True)
            assert pending.result().status_code == 200
            assert client.get("/bulk").status_code == 200
    assert events.read_text().splitlines() == ["lifespan.startup", "lifespan.shutdown"]


def test_custom_pressure_endpoint_with_query_string():
    """A custom pressure path answers the same with a query string, headers
    and a client address present, and none of them leak into the report."""
    import json

    async def scenario():
        async def app(scope, receive, send):
            raise AssertionError("pressure route must not reach the app")

        probe = AdmissionLimit(app, active=2, waiting=1).with_pressure("/ops/pressure")

        async def call(method):
            events = []

            async def send(message):
                events.append(message)

            await probe(
                {"type": "http", "method": method, "path": "/ops/pressure",
                 "query_string": b"verbose=1&token=secret",
                 "headers": [(b"host", b"example.test"),
                             (b"authorization", b"Bearer secret")],
                 "client": ("203.0.113.7", 49152)},
                None, send)
            return events

        get = await call("GET")
        assert get[0]["status"] == 200
        headers = dict(get[0]["headers"])
        assert headers[b"cache-control"] == b"no-store"
        assert headers[b"content-type"] == b"application/json"
        body = get[1]["body"]
        assert int(headers[b"content-length"]) == len(body)
        report = json.loads(body)
        assert report == {"active": 0, "waiting": 0, "active_limit": 2,
                          "waiting_limit": 1, "rejected": 0, "expired": 0}
        assert b"secret" not in body and b"203.0.113.7" not in body

        head = await call("HEAD")
        assert head[0]["status"] == 200
        assert head[1]["body"] == b""
        assert dict(head[0]["headers"])[b"content-length"] == headers[b"content-length"]

        put = await call("PUT")
        assert put[0]["status"] == 405
        assert dict(put[0]["headers"])[b"allow"] == b"GET, HEAD"
        assert put[1]["body"] == b""

    asyncio.run(scenario())
