"""Run from the isolated trial directory prepared by postgres.yml."""
import asyncio
import hashlib
import importlib.metadata as md
import json
import math
import os
import platform
import secrets
import signal
import subprocess
import sys
from pathlib import Path

import aiohttp
import psutil
import uvloop

from .catalog import DATA, cases
from .pg_service import POOL, setup, token
from .mixed64 import topology
from .run import BASE, CLOCK, COMMANDS, usage

CASES = cases()
LEVELS = (128, 256, 512)
CONTROL_SLOTS = 48
CANDIDATE_SLOTS = 32
SERVERS = ("before", "pulse", "granian", "uvicorn")


async def measure(session, clients, seconds, process):
    times = []
    failed = 0
    counts = [0, 0, 0, 0]
    cpu, rss = usage(process)
    start = CLOCK()
    end = start + seconds

    async def lane(i):
        nonlocal failed
        while CLOCK() < end:
            method, path, data, expected = CASES[i % len(CASES)]
            t = CLOCK()
            try:
                async with session.request(method, BASE + path, data=data,
                        headers={"Content-Type": "application/json"} if data else None) as res:
                    body = await res.read()
                    if res.status == 200 and body == expected:
                        times.append((CLOCK() - t) * 1000)
                        counts[i % 4] += 1
                    else:
                        failed += 1
            except (aiohttp.ClientError, TimeoutError):
                failed += 1
            i += 1

    await asyncio.gather(*(lane(i) for i in range(clients)))
    duration = CLOCK() - start
    cpu2, rss2 = usage(process)
    if failed or not all(counts):
        raise RuntimeError(f"invalid responses: {failed}, route counts: {counts}")
    times.sort()
    return dict(clients=clients, seconds=duration, valid=len(times), errors=failed, routes=counts,
                rps=len(times)/duration, p50_ms=times[(len(times)-1)//2],
                p95_ms=times[math.ceil(.95*len(times))-1], p99_ms=times[math.ceil(.99*len(times))-1],
                cpu_pct=100*(cpu2-cpu)/duration, rss_endpoints=max(rss, rss2))


async def trial(name, cpu, index, output, slots, measured):
    build = "pulse" if name.startswith("slots-") else name
    key = "pulse" if build == "before" else build
    cmd = [sys.executable, "-m", *COMMANDS[key].format(app="bench.pg_service:app").split()]
    if key == "pulse":
        cmd.extend(["--limit", "1024"])
        width = CONTROL_SLOTS if build == "before" else slots
        if name.startswith("slots-"):
            width = int(name.split("-")[1])
        cmd.extend(["--http-slots", str(width)])
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    if key == "pulse":
        env["PYTHONPATH"] = str(Path(build).resolve(strict=True))
    p = subprocess.Popen(cmd, env=env, start_new_session=True,
                         preexec_fn=lambda: os.sched_setaffinity(0, {cpu}))
    try:
        proc = psutil.Process(p.pid)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15),
                                         connector=aiohttp.TCPConnector(limit=0)) as client:
            deadline = CLOCK() + 20
            while True:
                if p.poll() is not None or CLOCK() > deadline:
                    raise RuntimeError(f"{name} failed startup")
                try:
                    async with client.get(BASE + CASES[0][1]) as r:
                        if r.status != 401:
                            raise RuntimeError("missing authentication was accepted")
                    client.headers["Authorization"] = "Bearer " + token("events:other")
                    async with client.get(BASE + CASES[0][1]) as r:
                        if r.status != 403:
                            raise RuntimeError("wrong scope was accepted")
                    client.headers["Authorization"] = "Bearer " + token("events:read")
                    async with client.get(BASE + CASES[0][1]) as r:
                        assert r.status == 200 and await r.read() == CASES[0][3]
                        break
                except aiohttp.ClientConnectionError:
                    await asyncio.sleep(.05)
            for i in range(3):
                clients = LEVELS[(index+i) % 3]
                await measure(client, clients, 1, proc)
                row = await measure(client, clients, measured, proc)
                row.update(server=name, round=index)
                print(name, clients, round(row["rps"]), row["errors"], flush=True)
                print(json.dumps(row), file=output, flush=True)
    finally:
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
                p.wait()
                raise
        if p.returncode not in (0, -15):
            raise RuntimeError(f"{name} exited {p.returncode}")


async def run():
    if Path("pulse_asgi").exists():
        raise RuntimeError("Run outside the source tree")
    os.environ["CATALOG_SIGNING_KEY"] = secrets.token_urlsafe(48)
    version = await setup()
    cpu, clients, siblings = topology()
    os.sched_setaffinity(0, clients)
    order = [[SERVERS[(i+j) % 4] for j in (0, 1, 3, 2)] for i in range(4)]
    slots = int(os.environ.get("PULSE_SLOTS") or CANDIDATE_SLOTS)
    if not 1 <= slots <= 1024:
        raise ValueError("invalid candidate HTTP slot count")
    measured = 4
    if os.environ.get("PULSE_STUDY") == "sweep":
        builds = ["before", "slots-8", "slots-16", "slots-24", "granian",
                  "slots-32", "slots-48", "slots-64", "slots-96", "uvicorn"]
        order = [builds, builds[::-1]]
        measured = 2
    meta = dict(order=order, cpu=cpu, clients=clients, siblings=siblings, postgres=version, pool=POOL,
                versions={k: md.version(k) for k in ("fastapi", "uvicorn", "granian", "uvloop", "aiohttp", "asyncpg", "PyJWT")},
                python=sys.version, system=platform.platform(), commands={k: COMMANDS[k].format(app="bench.pg_service:app") + (" --limit 1024" if k=="pulse" else "") for k in SERVERS[1:]},
                model=next(s for s in Path("/proc/cpuinfo").read_text().splitlines() if "model name" in s),
                data=hashlib.sha256(DATA.read_bytes()).hexdigest(),
                binary={k: hashlib.sha256(next(Path(k,"pulse_asgi").glob("_native*.so")).read_bytes()).hexdigest()
                        for k in ("pulse","before")})
    meta.update(warmup_seconds=1, measured_seconds=measured, concurrency=LEVELS, http_slots=slots,
                control_slots=CONTROL_SLOTS,
                workflow_sha=os.environ.get("GITHUB_SHA"), run_id=os.environ.get("GITHUB_RUN_ID"))
    for name in set(order[0]):
        if name in ("granian", "uvicorn"):
            continue
        width = CONTROL_SLOTS if name == "before" else slots
        if name.startswith("slots-"):
            width = int(name.split("-")[1])
        meta["commands"][name] = COMMANDS["pulse"].format(app="bench.pg_service:app") + f" --limit 1024 --http-slots {width}"
    Path("result").mkdir()
    Path("result/environment.json").write_text(json.dumps(meta, indent=2)+"\n")
    with open("result/samples.jsonl","x") as output:
        for index, group in enumerate(order):
            for name in group:
                await trial(name, cpu, index, output, slots, measured)


if __name__ == "__main__":
    uvloop.run(run())
