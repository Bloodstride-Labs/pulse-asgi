"""Exercise real connections while other responses are in progress."""
from contextlib import contextmanager
import http.client
import socket
import time

import pytest

from .test_apps import server

APP = "tests.mixed_fixture:app"


def get(port, path="/mode"):
    conn = http.client.HTTPConnection("127.0.0.1",port,timeout=4)
    try:
        conn.request("GET",path)
        response = conn.getresponse()
        assert response.status == 200
        return response.read()
    finally:
        conn.close()


def await_inline(port):
    end = time.monotonic()+4
    while time.monotonic()<end:
        if get(port) == b"inline":
            return
        time.sleep(.05)
    pytest.fail("an ended stream still suppresses eager task creation")


@contextmanager
def wire(port, path):
    with socket.create_connection(("127.0.0.1",port), timeout=4) as sock:
        sock.sendall(f"GET {path} HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n".encode())
        with sock.makefile("rb") as stream:
            assert stream.readline().startswith(b"HTTP/1.1 200")
            while True:
                line=stream.readline()
                assert line
                if line==b"\r\n":
                    break
            yield stream


def test_streams_share_worker_until_last_finishes():
    with server(APP, "--no-lifespan") as (port,_):
        assert get(port)==b"inline"
        with wire(port,"/hold/a") as first, wire(port,"/hold/b") as second:
            for stream in (first,second):
                assert stream.read(8)==b"3\r\none\r\n"
            assert get(port)==b"queued"
            for key,stream in (("a",first),("b",second)):
                assert get(port)==b"queued"
                assert get(port,"/release/"+key)==b"released"
                assert stream.read()==b"3\r\ntwo\r\n0\r\n\r\n"
            await_inline(port)


@pytest.mark.parametrize("key",["error","cancel"])
def test_stream_failure_releases_worker(key):
    with server(APP,"--no-lifespan") as (port,_):
        with wire(port,"/hold/"+key) as stream:
            assert stream.read(8)==b"3\r\none\r\n"
            assert get(port)==b"queued"
            if key=="error":
                assert get(port,"/release/error")==b"released"
                assert stream.read()==b""
            # The cancel case disconnects while the app is waiting on its gate.
        await_inline(port)


def test_chunk_lengths_and_payloads_across_boundaries():
    with server(APP,"--no-lifespan") as (port,_):
        with wire(port,"/chunks") as stream:
            expected = (b"abc", b"%\x00?", b"a"*15, b"x"*16, b"d"*16,
                        b"b"*255, b"z"*256, b"c"*255, b"end")
            for part in expected:
                assert stream.readline() == b"%x\r\n" % len(part)
                assert stream.read(len(part)+2) == part+b"\r\n"
            assert stream.read()==b"0\r\n\r\n"
        await_inline(port)
