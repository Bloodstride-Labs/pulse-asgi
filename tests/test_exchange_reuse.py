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
    if path.startswith("/interleave/"):
        key = path.rsplit("/",1)[1].encode()
        await send({"type":"http.response.start","status":200})
        for block in (key,b"second-"+key):
            await send({"type":"http.response.body","body":block,"more_body":True})
        event = await receive()
        await send({"type":"http.response.body","body":event["body"]+key})
        return
    if path == "/burst":
        await send({"type":"http.response.start","status":200})
        for i in range(90):
            data = bytes([i]) * (1, 4096, 4097, 0, 1300)[i%5]
            await send({"type":"http.response.body","body":data,"more_body":True})
        await send({"type":"http.response.body"})
        return
    if path in ("/duplex", "/joined"):
        await send({"type":"http.response.start","status":200})
        await send({"type":"http.response.body","body":b"first","more_body":True})
        if path == "/duplex":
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


@pytest.mark.parametrize("options", [(), ("--unbuffered",)])
def test_intermediate_chunk_is_not_held_until_end(options):
    with server(APP,"--no-lifespan",*options) as (port,_):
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


def test_concurrent_connections_never_mix_stream_bytes():
    from contextlib import ExitStack
    with server(APP,"--no-lifespan") as (port,_), ExitStack() as stack:
        clients = []
        for i in range(8):
            key = f"{i:02d}".encode()
            sock = stack.enter_context(dial(port))
            sock.sendall(b"POST /interleave/"+key+b" HTTP/1.1\r\nHost: x\r\n"
                         b"Content-Length: 1\r\nConnection: close\r\n\r\n")
            clients.append((sock,key))
        for sock,key in reversed(clients):
            f=stack.enter_context(sock.makefile("rb"))
            assert f.readline().startswith(b"HTTP/1.1 200")
            while True:
                line=f.readline()
                assert line
                if line==b"\r\n":
                    break
            assert f.read(7)==b"2\r\n"+key+b"\r\n"
            assert f.read(14)==b"9\r\nsecond-"+key+b"\r\n"
            sock.sendall(b"!")
            assert f.read()==b"3\r\n!"+key+b"\r\n0\r\n\r\n"


@pytest.mark.parametrize("options", [(), ("--unbuffered",), ("--coalesce-streams", "--precise-timers")])
def test_fragment_order_around_small_and_large_sends(options):
    with server(APP,"--no-lifespan",*options) as (port,_):
        client=http.client.HTTPConnection("127.0.0.1",port,timeout=5)
        try:
            client.request("GET","/burst")
            first=client.getresponse()
            assert first.read()==b"".join(bytes([i])*(1,4096,4097,0,1300)[i%5] for i in range(90))
            client.request("GET","/after")
            assert client.getresponse().read()==b"/after"
        finally:
            client.close()

def test_coalesced_stream_progress_and_framing():
    with server(APP, "--no-lifespan", "--precise-timers", "--coalesce-streams", "--starts-per-turn", "2") as (port, _):
        with dial(port) as sock:
            sock.sendall(b"POST /joined HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\nConnection: close\r\n\r\n")
            with sock.makefile("rb") as stream:
                assert stream.readline().startswith(b"HTTP/1.1 200")
                while True:
                    line = stream.readline()
                    assert line
                    if line == b"\r\n":
                        break
                # Both application sends happen without suspending. A timer
                # must deliver them before the request body is available.
                assert stream.read(14) == b"9\r\nfirstnext\r\n"
                sock.sendall(b"ok")
                assert stream.read() == b"2\r\nok\r\n0\r\n\r\n"
