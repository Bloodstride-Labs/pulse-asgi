import json
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect
from .test_apps import server

APP = "tests.fixtures:app"


def dial(port):
    return socket.create_connection(("127.0.0.1", port), timeout=4)


def exchange(port, data):
    with dial(port) as c:
        c.sendall(data)
        return c.recv(8192)


def wait_for(fn, limit=5):
    until = time.monotonic()+limit
    while time.monotonic() < until:
        if fn():
            return
        time.sleep(.02)
    assert fn()


@pytest.fixture(scope="module")
def port():
    with server(APP, "--max-body", "50000") as (port, _):
        yield port


def test_scope_and_headers(port):
    with httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        for i in range(3):
            r = client.post("/a%20b?q=%20", headers=[("x-test","one"),("X-Test","two")], content=b"abc")
            assert r.json() == ["/a b", "/a%20b", "q=%20", 1, 3, ["one","two"]]
            assert r.headers.get_list("set-cookie") == ["a=1","b=2"]
        assert client.head("/").content == b""
        assert client.get("/").status_code == 200


def test_pipeline(port):
    with dial(port) as c:
        c.sendall(b"GET /one HTTP/1.1\r\nHost: x\r\n\r\nGET /two HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        data = c.makefile("rb").read()
        assert data.count(b"HTTP/1.1 200") == 2
        assert data.index(b"/one") < data.index(b"/two")


def test_expect_continue_and_chunked(port):
    with dial(port) as c:
        c.sendall(b"POST / HTTP/1.1\r\nHost: x\r\nExpect: 100-continue\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n")
        assert c.recv(2048).startswith(b"HTTP/1.1 100")
        c.sendall(b"1\r\nx\r\n"*100 + b"0\r\n\r\n")
        data = c.makefile("rb").read()
        assert json.loads(data.split(b"\r\n\r\n")[1])[4] == 100


@pytest.mark.parametrize(("bad","code"), [
    (b"GET / HTTP/1.1\r\n\r\n", 400),
    (b"bad line\r\n\r\n", 400),
    (b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 1\r\nTransfer-Encoding: chunked\r\n\r\n", 400),
    (b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 60000\r\n\r\n", 413),
    (b"GET / HTTP/1.1\r\nHost: x\r\nFoo: "+b"x"*17000+b"\r\n\r\n", 431),
    (b"POST / HTTP/1.1\r\nHost: x\r\nTransfer-Encoding: chunked\r\n\r\nc351\r\n"+b"x"*50001+b"\r\n0\r\n\r\n", 413),
])
def test_rejection(port, bad, code):
    assert exchange(port, bad).startswith(f"HTTP/1.1 {code}".encode())


@pytest.mark.parametrize("path", ["raise","return","bad"])
def test_app_error_before_headers(port, path):
    assert httpx.get(f"http://127.0.0.1:{port}/{path}").status_code == 500


def test_denied_websocket(port):
    with pytest.raises(InvalidStatus) as err:
        with connect(f"ws://127.0.0.1:{port}/", open_timeout=3):
            pytest.fail("accepted")
    assert err.value.response.status_code == 403


def test_limits_and_timeouts():
    with server(APP, "--limit", "1", "--read-timeout", ".4", "--request-timeout", ".2", "--keep-alive", ".1") as (port, _):
        time.sleep(.06)
        with dial(port) as c:
            c.sendall(b"GET /")
            assert b"503" in exchange(port, b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            assert b"408" in c.recv(512)
        assert b"504" in exchange(port, b"GET /stall HTTP/1.1\r\nHost: x\r\n\r\n")
        time.sleep(1.2)
        with dial(port) as c:
            c.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
            assert b"200" in c.makefile("rb").read()


def test_disconnect_and_cancellation(tmp_path):
    trace = tmp_path/"trace"
    with server(APP, env={"PULSE_TRACE": str(trace)}) as (port, _):
        with dial(port) as c:
            c.sendall(b"GET /disconnect HTTP/1.1\r\nHost: x\r\n\r\n")
            wait_for(lambda:"started" in trace.read_text())
        wait_for(lambda:"cancelled" in trace.read_text())
    assert trace.read_text().splitlines() == ["startup","started","disconnected","closed","cancelled","shutdown"]


def test_slow_reader(tmp_path):
    trace = tmp_path/"trace"
    with server(APP, "--write-timeout",".2", env={"PULSE_TRACE":str(trace)}) as (port, _):
        with dial(port) as c:
            c.sendall(b"GET /pressure HTTP/1.1\r\nHost: x\r\n\r\n")
            time.sleep(.6)
            assert "unbounded" not in trace.read_text()
            data = c.makefile("rb").read(8*1024*1024)
            assert data.startswith(b"HTTP/1.1 200") and len(data) < 8*1024*1024
        assert httpx.get(f"http://127.0.0.1:{port}/").status_code == 200


def test_graceful_shutdown(tmp_path):
    trace = tmp_path/"trace"
    with server(APP, env={"PULSE_TRACE":str(trace)}) as (port, p):
        with dial(port) as c:
            c.sendall(b"GET /pending HTTP/1.1\r\nHost: x\r\n\r\n")
            wait_for(lambda:"pending" in trace.read_text())
            p.terminate()
            assert b"/pending" in c.makefile("rb").read()
            assert p.wait(5) == 0
    assert trace.read_text().splitlines() == ["startup","pending","shutdown"]


def test_startup_failure():
    result = subprocess.run([sys.executable,"-m","pulse_asgi","tests.fixtures:fail"],
                            capture_output=True, timeout=8)
    assert result.returncode and b"fixture startup failure" in result.stderr


def test_worker_replacement():
    with server(APP, "--workers", "2") as (port, p):
        parent = psutil.Process(p.pid)
        wait_for(lambda:len(parent.children()) == 2)
        old = parent.children()[0]
        old.kill()
        wait_for(lambda:len(parent.children()) == 2 and old not in parent.children())
        assert httpx.get(f"http://127.0.0.1:{port}/").status_code == 200
        time.sleep(.5)

def test_json_framing_and_query_boundaries(port):
    with server("tests.fixtures:json_headers") as (other, _):
        with httpx.Client(base_url=f"http://127.0.0.1:{other}", trust_env=False) as client:
            for path in ("/", "/other", "/"):
                r = client.get(path)
                assert r.content == b"{}"
                assert r.headers["content-type"] == "application/json"
                assert r.headers["content-length"] == "2"
            assert client.head("/").content == b""
            for path in ("/invalid", "/short"):
                assert client.get(path).status_code == 500
    for path, decoded in (("/plain", "/plain"), ("/%C3%A9", "/é"), ("/a%3Fb", "/a?b")):
        r = httpx.get(f"http://127.0.0.1:{port}{path}?x=%20?b", trust_env=False)
        assert r.json()[:3] == [decoded, path, "x=%20?b"]

def test_http_slots_queue_disconnect_and_failure(tmp_path):
    trace = tmp_path / "trace"
    env = {"PULSE_CONTROL": str(tmp_path), "PULSE_TRACE": str(trace)}
    with server("tests.fixtures:gated", "--http-slots", "1", env=env) as (p, _):
        def request(sock, path):
            sock.sendall(f"GET /{path} HTTP/1.1\r\nHost: test\r\nConnection: close\r\n\r\n".encode())

        with dial(p) as first, dial(p) as waiting:
            request(first, "hold")
            wait_for(lambda: "hold" in trace.read_text().splitlines())
            with dial(p) as dropped:
                request(dropped, "abandoned")
                time.sleep(.05)
            request(waiting, "second")
            time.sleep(.15)
            assert "second" not in trace.read_text().splitlines()
            (tmp_path / "release").touch()
            assert first.recv(512).startswith(b"HTTP/1.1 200")
            assert waiting.recv(512).startswith(b"HTTP/1.1 200")
        assert "abandoned" not in trace.read_text().splitlines()
        base = f"http://127.0.0.1:{p}"
        assert httpx.get(base+"/raise", trust_env=False).status_code == 500
        assert httpx.get(base+"/after", trust_env=False).status_code == 200


def test_http_slots_release_after_request_timeout():
    with server(APP, "--http-slots", "1", "--request-timeout", ".15") as (p, _):
        base = f"http://127.0.0.1:{p}"
        assert httpx.get(base+"/stall", trust_env=False).status_code == 504
        assert httpx.get(base+"/", trust_env=False).status_code == 200

def test_waiters_keep_order_after_disconnect(tmp_path):
    trace = tmp_path / "trace"
    env = {"PULSE_CONTROL": str(tmp_path), "PULSE_TRACE": str(trace)}
    with server("tests.fixtures:gated", "--http-slots", "1", env=env) as (p, _):
        def send(sock, name):
            sock.sendall(f"GET /{name} HTTP/1.1\r\nHost: test\r\nConnection: close\r\n\r\n".encode())
        with dial(p) as active, dial(p) as a, dial(p) as b:
            send(active, "hold")
            wait_for(lambda: "hold" in trace.read_text().splitlines())
            send(a, "oldest")
            time.sleep(.08)
            with dial(p) as dropped:
                send(dropped, "dropped")
                time.sleep(.08)
            send(b, "newest")
            time.sleep(.08)
            (tmp_path / "release").touch()
            for sock in (active, a, b):
                assert sock.recv(512).startswith(b"HTTP/1.1 200")
            assert trace.read_text().splitlines()[-3:] == ["hold", "oldest", "newest"]
        assert httpx.get(f"http://127.0.0.1:{p}/next", trust_env=False).status_code == 200

def test_abandoned_waiter_releases_hard_limit_without_disconnect_grace(tmp_path):
    trace = tmp_path / "trace"
    env = {"PULSE_CONTROL": str(tmp_path), "PULSE_TRACE": str(trace)}
    with server("tests.fixtures:gated", "--http-slots", "1", "--limit", "2", env=env) as (p, _):
        with dial(p) as active:
            active.sendall(b"GET /hold HTTP/1.1\r\nHost: test\r\nConnection: close\r\n\r\n")
            wait_for(lambda: trace.exists() and "hold" in trace.read_text().splitlines())
            with dial(p) as abandoned:
                abandoned.sendall(b"GET /abandoned HTTP/1.1\r\nHost: test\r\n\r\n")
                time.sleep(.08)
            # While the handler remains occupied, accept another connection.
            # The old one-second cancellation delay would exhaust --limit.
            time.sleep(.15)
            with dial(p) as replacement:
                replacement.sendall(b"GET /replacement HTTP/1.1\r\nHost: test\r\nConnection: close\r\n\r\n")
                time.sleep(.08)
                (tmp_path / "release").touch()
                assert active.recv(512).startswith(b"HTTP/1.1 200")
                assert replacement.recv(512).startswith(b"HTTP/1.1 200")
            assert trace.read_text().splitlines()[-2:] == ["hold", "replacement"]
