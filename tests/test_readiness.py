import asyncio
import os
import socket
from pathlib import Path

import psutil
import pytest
from pulse_asgi.readiness import WorkerReadiness, ready
from .test_apps import server
from .test_protocol import dial, wait_for

APP = "tests.test_readiness:stream"


async def stream(scope, receive, send):
    gate = Path(os.environ["TEST_GATE"])
    await send({"type": "http.response.start", "status": 200})
    await send({"type": "http.response.body", "body": b"first", "more_body": True})
    try:
        while not gate.exists():
            await asyncio.sleep(.01)
        await send({"type": "http.response.body", "body": b"last"})
    except asyncio.CancelledError:
        gate.with_suffix(".cancelled").touch()
        raise


def test_probe_rejects_stale_and_unsafe_markers(tmp_path):
    tmp_path.chmod(0o700)
    marker = tmp_path / f"{os.getpid()}.ready"
    marker.touch()
    assert not ready(tmp_path, os.getpid())
    lease = WorkerReadiness(tmp_path)
    lease.publish()
    assert ready(tmp_path, os.getpid())
    lease.withdraw()
    lease.withdraw()
    assert not marker.exists()
    tmp_path.chmod(0o755)
    with pytest.raises(PermissionError):
        lease.publish()
    assert not marker.exists()


@pytest.mark.parametrize("finish", [True, False])
def test_stream_drain_and_timeout(tmp_path, finish):
    tmp_path.chmod(0o700)
    gate = tmp_path / "finish"
    with server(APP, "--no-lifespan", "--ready-dir", str(tmp_path),
                "--grace", "5" if finish else ".35", env={"TEST_GATE": str(gate)}) as (port, proc):
        wait_for(lambda: ready(tmp_path, proc.pid))
        with dial(port) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            data = b""
            while b"first" not in data:
                part = client.recv(4096)
                assert part
                data += part
            proc.terminate()
            wait_for(lambda: not ready(tmp_path, proc.pid))
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=1) as second:
                    second.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
                    reply = second.recv(256)
                    assert not reply or reply.startswith(b"HTTP/1.1 503")
            except (ConnectionRefusedError, ConnectionResetError, BrokenPipeError):
                pass
            if finish:
                gate.touch()
            assert proc.wait(6) == 0
            remaining = client.makefile("rb").read()
            assert (b"last" in remaining) == finish
            assert gate.with_suffix(".cancelled").exists() != finish
        assert not list(tmp_path.glob("*.ready"))


def test_worker_restart_excludes_dead_pid(tmp_path):
    tmp_path.chmod(0o700)
    with server(APP, "--workers", "2", "--no-lifespan", "--ready-dir", str(tmp_path)) as (_, proc):
        parent = psutil.Process(proc.pid)
        def live():
            return {p.pid for p in parent.children() if ready(tmp_path, p.pid)}
        wait_for(lambda: len(live()) == 2)
        assert not ready(tmp_path, proc.pid)
        dead = parent.children()[0]
        dead.kill()
        wait_for(lambda: not ready(tmp_path, dead.pid) and len(live()) == 2)
    assert all(not ready(tmp_path, int(p.stem)) for p in tmp_path.glob("*.ready"))

def test_pool_probe_live_processes_and_cli(tmp_path):
    import json
    import subprocess
    import sys
    from pulse_asgi.readiness import pool_status

    tmp_path.chmod(0o700)
    with server(APP, "--workers", "2", "--no-lifespan", "--ready-dir", str(tmp_path)) as (_, proc):
        parent = psutil.Process(proc.pid)
        wait_for(lambda: len(parent.children()) == 2)
        pids = [p.pid for p in parent.children()]
        result = pool_status(tmp_path, pids, wait=4)
        assert result["ready"] and result["ready_pids"] == pids
        command = [sys.executable, "-m", "pulse_asgi.readiness", str(tmp_path), *map(str, pids), str(proc.pid)]
        check = subprocess.run([*command, "--minimum", "2", "--json"], capture_output=True, timeout=5)
        assert check.returncode == 0
        assert json.loads(check.stdout)["unready_pids"] == [proc.pid]
        assert subprocess.run(command, timeout=5).returncode == 1
        assert subprocess.run([*command, "--minimum", "4"], timeout=5).returncode == 2
    assert not pool_status(tmp_path, pids, minimum=1, wait=.01)["ready"]


def test_pool_wait_uses_monotonic_deadline(monkeypatch):
    from pulse_asgi import readiness
    from types import SimpleNamespace

    now = [0.]
    def sleep(delay):
        now[0] += delay
    monkeypatch.setattr(readiness, "time", SimpleNamespace(monotonic=lambda: now[0], sleep=sleep))
    monkeypatch.setattr(readiness, "ready", lambda path, pid: pid == 1 or now[0] >= .1)
    assert not readiness.pool_status(".", [1, 2], wait=.04)["ready"]
    assert readiness.pool_status(".", [1, 2], wait=.2)["ready"]
    for pids, minimum, wait in [([], None, 0), ([1, 1], 1, 0), ([1], 0, 0),
                                ([0], 1, 0), ([1], 1, float("nan")), ([1], 1, -1)]:
        with pytest.raises(ValueError):
            readiness.pool_status(".", pids, minimum=minimum, wait=wait)

def test_stability_is_per_worker(monkeypatch):
    from types import SimpleNamespace
    from pulse_asgi import readiness

    clock = [0.0]
    def sleep(t):
        clock[0] += t
    monkeypatch.setattr(readiness, "time", SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep))
    monkeypatch.setattr(readiness, "ready", lambda _, pid: pid == (1 if clock[0] < .1 else 2))
    result = readiness.pool_status(".", [1, 2], minimum=1, wait=.2, stable_for=.15)
    assert result["ready_pids"] == [2] and not result["ready"] and result["stable_pids"] == []
    assert readiness.pool_status(".", [1, 2], minimum=1, wait=.3, stable_for=.15)["stable_pids"] == [2]
    for value in [-1, True, 3, float("nan")]:
        with pytest.raises(ValueError):
            readiness.pool_status(".", [1], wait=1, stable_for=value)


def test_stable_live_pool_after_restart(tmp_path):
    from pulse_asgi.readiness import pool_status

    tmp_path.chmod(0o700)
    with server(APP, "--workers", "2", "--no-lifespan", "--ready-dir", str(tmp_path)) as (_, proc):
        parent = psutil.Process(proc.pid)
        wait_for(lambda: len(parent.children()) == 2)
        pids = [p.pid for p in parent.children()]
        assert pool_status(tmp_path, pids, wait=5, stable_for=.15)["ready"]
        psutil.Process(pids[0]).kill()
        wait_for(lambda: not ready(tmp_path, pids[0]))
        assert not pool_status(tmp_path, pids, wait=.2, stable_for=.1)["ready"]
        wait_for(lambda: len(parent.children()) == 2 and all(c.pid != pids[0] for c in parent.children()))
        new = [p.pid for p in parent.children()]
        assert pool_status(tmp_path, new, wait=5, stable_for=.15)["ready"]
