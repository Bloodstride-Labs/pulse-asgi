"""Local-only tests for process-manager listener handoff on Linux."""
import os
import socket
import subprocess
import sys

import httpx
import psutil
import pytest

from pulse_asgi.readiness import ready
from .test_protocol import wait_for


def command(sock, *options):
    return [sys.executable, "-m", "pulse_asgi", "tests.fixtures:app",
            "--fd", str(sock.fileno()), *options]


@pytest.mark.parametrize("kind", [socket.SOCK_STREAM, socket.SOCK_DGRAM])
def test_reject_non_listeners_before_import(kind):
    with socket.socket(type=kind) as sock:
        sock.bind(("127.0.0.1", 0))
        args = command(sock)
        args[3] = "unavailable_app:app"
        result = subprocess.run(args, pass_fds=(sock.fileno(),), capture_output=True, timeout=8)
        assert result.returncode == 2 and b"invalid --fd" in result.stderr
        assert sock.getsockname()[1] > 0


def test_manager_keeps_port_across_shutdown_and_replacement(tmp_path):
    tmp_path.chmod(0o700)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(128)
        url = f"http://127.0.0.1:{listener.getsockname()[1]}/"
        for count in (1, 2):
            proc = subprocess.Popen(
                command(listener, "--workers", str(count), "--ready-dir", str(tmp_path)),
                pass_fds=(listener.fileno(),))
            parent = psutil.Process(proc.pid)
            try:
                def live():
                    children = parent.children() if count > 1 else [parent]
                    return {child.pid for child in children if ready(tmp_path, child.pid)}

                wait_for(lambda: len(live()) == count, limit=10)
                assert httpx.get(url, timeout=5, trust_env=False).status_code == 200
                if count == 2:
                    old = parent.children()[0]
                    old.kill()
                    wait_for(lambda: len(live()) == 2 and old.pid not in live(), limit=10)
                    assert httpx.get(url, timeout=5, trust_env=False).status_code == 200
            finally:
                if proc.poll() is None:
                    proc.terminate()
                try:
                    assert proc.wait(10) == 0
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                    raise
            assert listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN)
