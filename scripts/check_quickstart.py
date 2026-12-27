"""Run the documented FastAPI example outside the source tree, using the installed wheel."""
import json
from pathlib import Path
import signal
import subprocess
import tempfile
import time
import urllib.request

readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf8")
source = readme.split("```python\nfrom fastapi import FastAPI", 1)[1].split("```", 1)[0]
command = "pulse-asgi main:app --host 127.0.0.1 --port 8000"
assert command in readme
with tempfile.TemporaryDirectory() as folder:
    Path(folder, "main.py").write_text("from fastapi import FastAPI" + source, encoding="utf8")
    server = subprocess.Popen(command.split(), cwd=folder)
    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Example exited before readiness")
            try:
                with urllib.request.urlopen("http://127.0.0.1:8000/hello/world", timeout=2) as response:
                    assert response.status == 200 and json.load(response) == {"hello": "world"}
                print("README FastAPI example returned the expected JSON")
                break
            except ConnectionError:
                time.sleep(0.1)
            except urllib.error.URLError as exc:
                if not isinstance(exc.reason, ConnectionRefusedError):
                    raise
                time.sleep(0.1)
        else:
            raise TimeoutError("Example did not become ready")
    finally:
        if server.poll() is None:
            server.send_signal(signal.SIGINT)
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
                raise
