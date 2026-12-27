"""Exercise the native response framer and asynchronous parser boundary."""
import httpx
import pytest
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from .test_apps import server
from .test_protocol import dial, exchange


async def framing(scope, receive, send):
    path = scope["path"]
    if path == "/first":
        first = await receive()
        assert first["more_body"]
        await send({"type":"http.response.start","status":200})
        await send({"type":"http.response.body","body":first["body"],"more_body":True})
        last = await receive()
        while last["more_body"]:
            last = await receive()
        await send({"type":"http.response.body","body":b"end"})
        return
    if path == "/boom":
        await send({"type":"http.response.start","status":200})
        raise ValueError("after start")
    if path == "/partial":
        await send({"type":"http.response.start","status":200,"headers":[(b"content-length",b"3")]})
        await send({"type":"http.response.body","body":b"a","more_body":True})
        raise ValueError("after partial body")
    cases = {
        "/newline": [(b"bad",b"x\r\ny: 1")],
        "/bad-name": [(b"bad name",b"x")],
        "/negative": [(b"content-length",b"-1")],
        "/overflow": [(b"content-length",b"10000000000000000000000000")],
        "/repeat": [(b"content-length",b"3"),(b"Content-Length",b"3")],
        "/short": [(b"content-length",b"2")],
        "/long": [(b"content-length",b"4")],
        "/ignored": [(b"transfer-encoding",b"bogus")],
        "/close": [(b"connection",b"close")],
        "/empty": [],
        "/not-modified": [(b"content-length",b"34")],
    }
    status = {"/empty":204,"/not-modified":304}.get(path,200)
    await send({"type":"http.response.start","status":status,"headers":cases.get(path,[])})
    await send({"type":"http.response.body","body":b"" if status!=200 else b"abc"})


@pytest.fixture(scope="module")
def port():
    with server("tests.test_framing:framing","--no-lifespan") as (port, _):
        yield port


@pytest.mark.parametrize("path",["newline","bad-name","negative","overflow","repeat","short","long","boom"])
def test_invalid_response_fails_closed(port,path):
    r = exchange(port,f"GET /{path} HTTP/1.1\r\nHost: local\r\n\r\n".encode())
    assert r.startswith(b"HTTP/1.1 500 ") and b"\r\ny:" not in r


def test_error_after_first_chunk_never_sends_second_response(port):
    with dial(port) as sock:
        sock.sendall(b"GET /partial HTTP/1.1\r\nHost: local\r\n\r\n")
        data = sock.makefile("rb").read()
        assert data.count(b"HTTP/1.1")==1 and data.endswith(b"\r\n\r\na")


def test_bodyless_and_server_selected_framing(port):
    with httpx.Client(base_url=f"http://127.0.0.1:{port}") as c:
        first = c.get("/empty")
        assert first.status_code == 204 and not first.content
        second = c.get("/not-modified")
        assert second.status_code == 304 and not second.content
        assert second.headers["content-length"] == "34"
        third = c.get("/ignored")
        assert third.content == b"abc" and third.headers["transfer-encoding"] == "chunked"
        assert first.extensions["network_stream"] is third.extensions["network_stream"]
        assert c.get("/close").headers["connection"] == "close"


def test_full_duplex_stream(port):
    with dial(port) as sock:
        sock.sendall(b"POST /first HTTP/1.1\r\nHost: x\r\nContent-Length: 6\r\nConnection: close\r\n\r\nabc")
        f = sock.makefile("rb")
        assert f.readline().startswith(b"HTTP/1.1 200")
        while True:
            line=f.readline()
            assert line
            if line==b"\r\n":
                break
        assert f.read(8)==b"3\r\nabc\r\n"
        sock.sendall(b"def")
        assert f.read()==b"3\r\nend\r\n0\r\n\r\n"


def test_http10_close_delimited(port):
    with dial(port) as sock:
        sock.sendall(b"GET / HTTP/1.0\r\n\r\n")
        data=sock.makefile("rb").read()
        assert b"transfer-encoding" not in data.lower()
        assert data.endswith(b"\r\n\r\nabc")


def test_malformed_host_and_version(port):
    for bad in (b"GET / HTTP/1.1\r\nHost: x\r\nHost: y\r\n\r\n",b"GET / HTTP/1.2\r\nHost: x\r\n\r\n"):
        assert exchange(port,bad).startswith(b"HTTP/1.1 400")


def test_fragmented_request_and_pipeline():
    with server("tests.fixtures:app") as (port,_):
        with dial(port) as sock:
            for part in [b"GE", b"T /a%", b"20b?q=1 HTTP/1.1\r\nHo", b"st: x\r\n", b"X-Test: one\r\n\r\n",
                         b"POST /upload HTTP/1.1\r\nHost: x\r\nContent-Length: 5\r\n\r\nhello",
                         b"GET /end HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"]:
                sock.sendall(part)
            data = sock.makefile("rb").read()
            assert data.count(b"HTTP/1.1 200")==3
            assert data.index(b"/a b") < data.index(b"/upload") < data.index(b"/end")
            assert b', 5, []]' in data


def test_websocket_size_limit():
    with server("bench.apps:star","--max-message","16") as (port,_):
        with connect(f"ws://127.0.0.1:{port}/echo",open_timeout=4) as ws:
            ws.send(["x"*8,"y"*9])
            with pytest.raises(ConnectionClosed) as error:
                ws.recv(4)
            assert error.value.rcvd.code == 1009
