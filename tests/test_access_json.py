import asyncio
import http.client
import json
import time

from .test_apps import server
from .test_protocol import dial


APP = "tests.test_access_json:app"


async def app(scope, receive, send):
    if scope["path"] == "/fail":
        raise RuntimeError("exception-sentinel")
    await send({"type": "http.response.start", "status": 200})
    await send({"type": "http.response.body", "body": b"ab", "more_body": True})
    if scope["path"] == "/drop":
        while (await receive())["type"] != "http.disconnect":
            pass
        return
    await asyncio.sleep(0)
    await send({"type": "http.response.body", "body": b"cde"})


def records(lines):
    return [json.loads(line) for line in lines.splitlines() if line.startswith('{"event":"access"')]


def test_streaming_head_keepalive_and_error(capfd):
    with server(APP, "--no-lifespan", "--access-log-json") as (port, proc):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=4)
        try:
            for method, path, status in [("GET", "/private-sentinel?query-sentinel", 200),
                                         ("HEAD", "/head", 200), ("GET", "/fail", 500)]:
                conn.request(method, path, headers={"Authorization": "Bearer header-sentinel"})
                response = conn.getresponse()
                assert response.status == status
                assert response.read() == (b"abcde" if status == 200 and method == "GET" else b"")
        finally:
            conn.close()
    log = capfd.readouterr().err
    assert "sentinel" not in log
    rows = records(log)
    assert [(r["status"], r["response_bytes"], r["outcome"]) for r in rows] == [
        (200, 5, "complete"), (200, 0, "complete"), (500, 0, "error")]
    for row in rows:
        assert set(row) == {"event", "protocol", "worker_pid", "status", "outcome",
                            "duration_ms", "response_bytes"}
        assert row["duration_ms"] >= 0 and row["worker_pid"] == proc.pid


def test_partial_disconnect_is_logged_once(capfd):
    with server(APP, "--no-lifespan", "--access-log-json") as (port, _):
        with dial(port) as sock:
            sock.sendall(b"GET /drop HTTP/1.1\r\nHost: localhost\r\n\r\n")
            data = b""
            while b"\r\nab\r\n" not in data:
                part = sock.recv(4096)
                assert part
                data += part
        log = ""
        for _ in range(100):
            log += capfd.readouterr().err
            if records(log):
                break
            time.sleep(.02)
    rows = records(log + capfd.readouterr().err)
    assert len(rows) == 1
    assert rows[0]["outcome"] == "disconnect"
    assert rows[0]["response_bytes"] == 2
