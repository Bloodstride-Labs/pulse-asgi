"""Loopback integration tests for the opt-in rolling supervisor."""
import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager

import httpx
import psutil

from pulse_asgi.readiness import ready
from .test_protocol import wait_for


@contextmanager
def pool(folder):
    folder.chmod(0o700)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        sock.listen(128)
        fd = sock.fileno()
        proc = subprocess.Popen([
            sys.executable, "-m", "pulse_asgi", "tests.fixtures:reload_app",
            "--fd", str(fd), "--workers", "2", "--ready-dir", str(folder),
            "--reload-on-hup", "--max-restarts", "1", "--lifespan-timeout", "4",
            "--grace", "1",
        ], pass_fds=(fd,), env={**os.environ, "PULSE_CONTROL": str(folder)})
        parent = psutil.Process(proc.pid)

        def children():
            return {child.pid for child in parent.children()}

        def live():
            return {pid for pid in children() if ready(folder, pid)}

        try:
            wait_for(lambda: len(live()) == 2, limit=12)
            yield proc, children, live, f"http://127.0.0.1:{sock.getsockname()[1]}/"
        finally:
            if proc.poll() is None:
                outstanding = parent.children()
                proc.terminate()
                try:
                    assert proc.wait(10) == 0
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
                assert all(not child.is_running() for child in outstanding)


def test_failed_start_then_rolling_handoff(tmp_path):
    with pool(tmp_path) as (proc, children, live, url):
        old = live()
        failure = tmp_path / "fail"
        failure.touch()
        proc.send_signal(signal.SIGHUP)
        wait_for((tmp_path / "rejected").exists, limit=8)
        wait_for(lambda: children() == old)
        assert live() == old
        failure.unlink()

        # An unready candidate must never displace a serving worker.
        hold = tmp_path / "hold"
        hold.touch()
        proc.send_signal(signal.SIGHUP)
        wait_for((tmp_path / "waiting").exists, limit=8)
        assert len(children()) == 3 and live() == old
        proc.send_signal(signal.SIGHUP)
        with httpx.Client(trust_env=False, timeout=3, headers={"Connection": "close"}) as client:
            assert client.get(url).status_code == 200
            hold.unlink()
            deadline = time.monotonic() + 12
            while True:
                assert proc.poll() is None
                current = children()
                assert 2 <= len(current) <= 3
                assert live()
                assert client.get(url).status_code == 200
                if len(current) == 2 and old.isdisjoint(current) and live() == current:
                    break
                assert time.monotonic() < deadline
                time.sleep(.025)
        # The second HUP was coalesced, and neither planned exit counted
        # against the restart budget of one.
        time.sleep(.4)
        assert live() == current == children()


def test_shutdown_includes_pending_worker(tmp_path):
    with pool(tmp_path) as (proc, children, live, _):
        (tmp_path / "hold").touch()
        proc.send_signal(signal.SIGHUP)
        wait_for((tmp_path / "waiting").exists, limit=8)
        assert len(children()) == 3 and len(live()) == 2
        # Exit the context with a pending start. The parent must reap all three.
