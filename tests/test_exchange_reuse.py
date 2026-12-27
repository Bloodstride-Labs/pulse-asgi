"""Check the cached write and done callbacks over complete HTTP exchanges."""
import asyncio
import http.client

import pytest

from .test_apps import server
from .test_protocol import dial

APP = "tests.test_exchange_reuse:application"


async def application(scope, receive, send):
    path = scope["path"]
    await asyncio.sleep(0)
    if path == "/duplex":
        await send({"type":"http.response.start","status":200})
        await send({"type":"http.response.body","body":b"first","more_body":True})
        await asyncio.sleep(0)
        await send({"type":"http.response.body","body":b"next","more_body":True})
        # The client waits for both chunks before supplying the request body.
        event = await receive()
        await send({"type":"http.response.body","body":event["body"]})
        return
    await send({"type":"http.response.start","status":200})
    if path == "/empty":
        await send({"type":"http.response.body"})
        return
    if path == "/buffers":
        data = bytearray(b"a\x00%b")
        await send({"type":"http.response.body","body":memoryview(data),"more_body":True})
        data[:] = b"new!"
        await send({"type":"http.response.body","body":data,"more_body":True})
        data[:] = b"lost"
        await send({"type":"http.response.body","body":memoryview(b"end")})
        return
    await send({"type":"http.response.body","body":path.encode()})
    # Hold the exchange open after its last send to exercise task ownership.
    await asyncio.sleep(0)


@pytest.mark.parametrize("options", [(), ("--access-log",)])
def test_async_pipeline_stays_ordered(options, capfd):
    with server(APP,"--no-lifespan",*options) as (port,_):
        with dial(port) as sock:
            paths = [f"/segment-{i:02}" for i in range(12)]
            sock.sendall(b"".join(
                (f"GET {path} HTTP/1.1\r\nHost: x\r\n" +
                 ("Connection: close\r\n" if path == paths[-1] else "") +
                 "\r\n").encode() for path in paths))
            data=sock.makefile("rb").read()
        assert data.count(b"HTTP/1.1 200")==len(paths)
        chunks=data.split(b"HTTP/1.1 200")[1:]
        for path,chunk in zip(paths,chunks,strict=True):
            assert chunk.endswith(path.encode()+b"\r\n0\r\n\r\n")
    logs=capfd.readouterr().err
    assert "callback exception" not in logs
    if options:
        for path in paths:
            assert logs.count(path)==1


def test_nonempty_final_and_buffer_views_do_not_leak_on_reuse():
    with server(APP,"--no-lifespan") as (port,_):
        connection=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
        try:
            connection.connect()
            original=connection.sock
            for path,expected in [("/buffers",b"a\x00%bnew!end"),("/empty",b""),("/later",b"/later")]*8:
                connection.request("GET",path)
                response=connection.getresponse()
                assert response.status==200
                assert response.read()==expected
                assert connection.sock is original
        finally:
            connection.close()


def test_intermediate_chunk_is_not_held_until_end():
    with server(APP,"--no-lifespan") as (port,_):
        with dial(port) as sock:
            sock.sendall(b"POST /duplex HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\nConnection: close\r\n\r\n")
            with sock.makefile("rb") as f:
                assert f.readline().startswith(b"HTTP/1.1 200")
                while True:
                    line=f.readline()
                    assert line
                    if line==b"\r\n":
                        break
                assert f.read(19)==b"5\r\nfirst\r\n4\r\nnext\r\n"
                sock.sendall(b"ok")
                assert f.read()==b"2\r\nok\r\n0\r\n\r\n"
