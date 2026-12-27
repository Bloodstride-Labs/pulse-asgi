"""Isolation, deadline and framing regressions over real persistent sockets."""
import asyncio
import contextvars
import http.client
import time
import weakref

from .test_apps import server

token = contextvars.ContextVar("request_marker", default="clean")
registered = weakref.WeakSet()


async def service(scope, receive, send):
    assert token.get() == "clean"
    token.set(scope["path"])
    assert scope["scheme"] == "http"
    assert scope["asgi"]["spec_version"] == "2.5"
    assert "previous" not in scope["state"]
    scope["state"]["previous"] = 1
    scope["asgi"]["spec_version"] = "modified"
    scope["scheme"] = "modified"
    task = asyncio.current_task()
    assert task is not None
    if scope["path"] == "/factory":
        assert task in registered
    if scope["path"] == "/wait":
        await asyncio.sleep(.36)
    if scope["path"] == "/stall":
        await asyncio.sleep(20)
    assert asyncio.current_task() is task
    assert token.get() == scope["path"]
    data = scope["path"].encode()
    headers = [(b"CoNtEnT-LeNgTh", str(len(data)).encode())]
    if scope["path"] == "/close":
        headers += [(b"ConNeCtion", b"close"), (b"TrAnSfEr-EnCoDiNg", b"gzip")]
    await send({"type": "http.response.start", "status": 200, "headers": headers})
    await send({"type": "http.response.body", "body": data})


async def custom(scope, receive, send):
    if scope["type"] != "lifespan":
        return await service(scope, receive, send)

    def factory(loop, coro, **kwargs):
        task = asyncio.Task(coro, loop=loop, **kwargs)
        registered.add(task)
        return task

    loop = asyncio.get_running_loop()
    original = loop.get_task_factory()
    await receive()
    loop.set_task_factory(factory)
    try:
        await send({"type": "lifespan.startup.complete"})
        await receive()
    finally:
        loop.set_task_factory(original)
    await send({"type": "lifespan.shutdown.complete"})


def request(client, path):
    client.request("GET", path)
    response = client.getresponse()
    assert response.status == 200
    assert response.read() == path.encode()
    return response


APP = "tests.test_scheduling:service"


def test_keep_alive_does_not_leak_context_or_scope():
    with server(APP, "--no-lifespan") as (port, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            request(client, "/first")
            original = client.sock
            for path in ("/second", "/wait", "/fourth"):
                request(client, path)
                assert client.sock is original
            last = request(client, "/close")
            assert last.getheader("transfer-encoding") is None
            assert last.will_close
        finally:
            client.close()


def test_lifespan_custom_task_factory_is_respected():
    with server("tests.test_scheduling:custom") as (port, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            for _ in range(3):
                request(client, "/factory")
        finally:
            client.close()


def test_old_idle_wakeup_does_not_cancel_active_task():
    with server(APP, "--no-lifespan", "--keep-alive", ".15") as (port, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            request(client, "/first")
            original = client.sock
            request(client, "/wait")
            assert client.sock is original
            assert original.recv(1) == b""
        finally:
            client.close()


def test_deadline_moves_and_still_expires():
    with server(APP, "--no-lifespan", "--request-timeout", ".60") as (port, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            request(client, "/wait")
            original = client.sock
            # The first deadline falls during the second request.
            request(client, "/wait")
            assert client.sock is original
            client.request("GET", "/stall")
            assert client.getresponse().status == 504
        finally:
            client.close()


def test_idle_deadline_moves_after_immediate_responses():
    with server(APP, "--no-lifespan", "--keep-alive", ".60") as (port, _):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            request(client, "/first")
            original = client.sock
            time.sleep(.36)
            request(client, "/second")
            time.sleep(.36)
            request(client, "/third")
            assert client.sock is original
            assert original.recv(1) == b""
        finally:
            client.close()
