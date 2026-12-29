"""Small ASGI applications for exercising individual protocol transitions."""
import asyncio
import json
import os
from pathlib import Path


def record(value):
    if "PULSE_TRACE" in os.environ:
        with Path(os.environ["PULSE_TRACE"]).open("a") as file:
            print(value, file=file, flush=True)


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        assert (await receive())["type"] == "lifespan.startup"
        record("startup")
        scope["state"].update(loop=asyncio.get_running_loop(), count=0)
        await send({"type": "lifespan.startup.complete"})
        assert (await receive())["type"] == "lifespan.shutdown"
        record("shutdown")
        await send({"type": "lifespan.shutdown.complete"})
        return
    if scope["type"] == "websocket":
        assert (await receive())["type"] == "websocket.connect"
        await send({"type": "websocket.close"})
        return

    assert scope["state"]["loop"] is asyncio.get_running_loop()
    scope["state"]["count"] += 1
    path = scope["path"]
    if path == "/raise":
        raise ValueError("test")
    if path == "/bad":
        await send({"type": "http.response.body"})
    if path == "/return":
        return
    if path == "/pending":
        record("pending")
        await asyncio.sleep(0.3)
    if path in ("/stall", "/disconnect"):
        record("started")
        try:
            if path == "/disconnect":
                while (await receive())["type"] != "http.disconnect":
                    pass
                record("disconnected")
                try:
                    await send({"type": "http.response.start", "status": 200})
                except OSError:
                    record("closed")
            await asyncio.sleep(30)
        finally:
            record("cancelled")
    if path == "/pressure":
        await send({"type":"http.response.start", "status":200})
        for _ in range(2048):
            await send({"type":"http.response.body", "body":b"x"*65536, "more_body":True})
        record("unbounded")
        return
    size = 0
    while True:
        msg = await receive()
        assert msg["type"] == "http.request"
        size += len(msg["body"])
        if not msg["more_body"]:
            break
    payload = json.dumps([path, scope["raw_path"].decode(), scope["query_string"].decode(),
                          scope["state"]["count"], size, [v.decode() for k,v in scope["headers"] if k == b"x-test"]]).encode()
    await send({"type":"http.response.start", "status":200, "headers":[
        (b"content-length", str(len(payload)).encode()), (b"set-cookie", b"a=1"), (b"set-cookie", b"b=2")]})
    await send({"type":"http.response.body", "body":payload})
    assert (await receive())["type"] == "http.disconnect"


async def fail(scope, receive, send):
    await receive()
    await send({"type":"lifespan.startup.failed", "message":"fixture startup failure"})

async def reload_app(scope, receive, send):
    if scope["type"] != "lifespan":
        return await app(scope, receive, send)
    control = Path(os.environ["PULSE_CONTROL"])
    if (control / "fail").exists():
        await receive()
        (control / "rejected").touch()
        await send({"type": "lifespan.startup.failed", "message": "test rejection"})
        return
    if (control / "hold").exists():
        (control / "waiting").touch()
        while (control / "hold").exists():
            await asyncio.sleep(.02)
    await app(scope, receive, send)

async def json_headers(scope, receive, send):
    if scope["type"] == "lifespan":
        return await app(scope, receive, send)
    size = {"/invalid": b"2x", "/short": b"3"}.get(scope["path"], b"2")
    headers = [(b"content-length", size), (b"content-type", b"application/json")]
    if scope["path"] == "/other":
        headers.reverse()
    await send({"type": "http.response.start", "status": 200, "headers": headers})
    await send({"type": "http.response.body", "body": b"{}"})

async def gated(scope, receive, send):
    if scope["type"] != "http":
        return await app(scope, receive, send)
    control = Path(os.environ["PULSE_CONTROL"])
    path = scope["path"].strip("/")
    record(path)
    if path == "raise":
        raise ValueError("test")
    if path == "hold":
        while not (control / "release").exists():
            await asyncio.sleep(.01)
    await send({"type": "http.response.start", "status": 200})
    await send({"type": "http.response.body", "body": b"ok"})
