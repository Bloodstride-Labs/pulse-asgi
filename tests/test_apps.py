import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
import pytest
from websockets.sync.client import connect


@contextmanager
def server(app="bench.apps:star", *options, env=None):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "-m", "pulse_asgi", app, "--port", str(port), *options],
                            env={**os.environ, **(env or {})})
    try:
        for _ in range(500):
            assert proc.poll() is None, "server exited before readiness"
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.02)
        else:
            pytest.fail("startup timeout")
        yield port, proc
    finally:
        if proc.poll() is None:
            proc.terminate()
        try:
            assert proc.wait(8) == 0
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            raise


@pytest.mark.parametrize("app", ["bench.apps:fast", "bench.apps:star"])
def test_frameworks(app):
    with server(app) as (port, _):
        with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
            first = client.get("/json")
            assert first.json() == {"service":"pulse", "ok":True}
            second = client.post("/upload", content=(b"abc" * 10000 for _ in range(25)))
            assert second.json() == {"bytes":750000}
            assert first.extensions["network_stream"] is second.extensions["network_stream"]
            assert client.get("/stream").content == b"x"*8192
            assert client.get("/delay").json() == first.json()
            assert client.get("/missing").status_code == 404
        with connect(f"ws://127.0.0.1:{port}/echo", subprotocols=["pulse"], open_timeout=3) as ws:
            assert ws.subprotocol == "pulse"
            ws.send(["hé", "llo"])
            assert ws.recv(3) == "héllo"
            ws.send(b"\x00\xff")
            assert ws.recv(3) == b"\x00\xff"
            assert ws.ping().wait(2)
