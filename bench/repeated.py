"""Repeated latency-sensitive cases, using the same client and commands as the sweep."""
import asyncio
import csv
import gzip
import hashlib
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys

import aiohttp
import psutil

from .run import BASE, CLOCK, COMMANDS, JSON, measure

ORDER = ("alpha2", "uvicorn", "pulse", "granian", "hypercorn")
LEVELS = (16, 32, 64)
STREAM_TEST = "--stream-test" in sys.argv
OUT = Path("stream-check" if STREAM_TEST else "repeat")
SECONDS = 3 if STREAM_TEST else 2


def launch_order():
    order = (*ORDER, "original") if STREAM_TEST else ORDER
    for rep in range(5 if STREAM_TEST else 3):
        offset = rep if STREAM_TEST else 2 * rep
        for server in order[offset:]+order[:offset]:
            if STREAM_TEST:
                yield rep, server, "fast"
            else:
                for app in (("star","fast") if rep != 1 else ("fast","star")):
                    yield rep, server, app


async def run():
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < 2:
        raise RuntimeError("one CPU for the server and at least one for the client required")
    if Path("pulse_asgi").exists():
        raise RuntimeError("run outside the source package to avoid shadowing the installed wheels")
    wheels = {}
    for server in (("alpha2","pulse","original") if STREAM_TEST else ("alpha2","pulse")):
        directory = Path(server).resolve()
        dist, = md.distributions(path=[str(directory)])
        native, = (directory/"pulse_asgi").glob("_native*.so")
        wheels[server] = {"version":dist.version,"binary_sha256":hashlib.sha256(native.read_bytes()).hexdigest()}
    if wheels["alpha2"]["version"] != "0.1.0a2" or wheels["pulse"]["version"] == "0.1.0a2":
        raise RuntimeError("wrong control or candidate")
    OUT.mkdir(exist_ok=False)
    meta = dict(platform=platform.platform(),python=sys.version,server_cpu=cpus[0],client_cpus=cpus[1:],
                cpu=next(s.strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                         if s.startswith("model name")),
                commit=os.getenv("GITHUB_SHA"),run=os.getenv("GITHUB_RUN_ID"),
                commands=COMMANDS, versions={k:md.version(k) for k in
                  ("uvicorn","granian","hypercorn","httptools","uvloop","h11","wsproto",
                   "fastapi","starlette","aiohttp","psutil")}, wheels=wheels,
                schedule=list(launch_order()), seconds=SECONDS,levels=LEVELS,warmup_seconds=.75)
    (OUT/"environment.json").write_text(json.dumps(meta,indent=2)+"\n")
    os.sched_setaffinity(0,cpus[1:])
    for rep,server,app in launch_order():
        command = COMMANDS["pulse" if server in wheels else server]
        cmd = [sys.executable,"-m",*command.format(app="bench.apps:"+app).split()]
        env = os.environ.copy()
        env.pop("PYTHONPATH",None)
        if server in wheels:
            env["PYTHONPATH"] = str(Path(server).resolve())
        start = CLOCK()
        p = subprocess.Popen(cmd,env=env,start_new_session=True,
                             preexec_fn=lambda:os.sched_setaffinity(0,{cpus[0]}))
        try:
            proc = psutil.Process(p.pid)
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4),
                                             connector=aiohttp.TCPConnector(limit=0)) as session:
                while True:
                    if p.poll() is not None or CLOCK()-start > 20:
                        raise RuntimeError(f"{server} readiness failed")
                    try:
                        async with session.get(BASE+"/json") as resp:
                            if await resp.read() != JSON:
                                raise RuntimeError("invalid readiness response")
                            startup = 1000*(CLOCK()-start)
                            break
                    except aiohttp.ClientConnectionError:
                        await asyncio.sleep(.01)
                await measure(session,"mixed",8,.75,proc)
                for child in [proc,*proc.children(recursive=True)]:
                    if child.cpu_affinity() != [cpus[0]]:
                        raise RuntimeError("worker left the assigned CPU")
                cases = ("delay","mixed") if app=="fast" else ("delay",)
                for case in (("mixed",) if STREAM_TEST else cases):
                    for n in LEVELS:
                        raw,row = await measure(session,case,n,SECONDS,proc)
                        key = f"r{rep+1}-{server}-{app}-{case}-{n}"
                        row.update(app=app,server=server,round=rep+1,startup_ms=startup,raw=key+".csv.gz")
                        with gzip.open(OUT/row["raw"],"wt",newline="") as f:
                            writer=csv.writer(f)
                            writer.writerow(["start_us","case","duration_us","status"])
                            writer.writerows(raw)
                        with (OUT/"points.jsonl").open("a") as f:
                            print(json.dumps(row),file=f)
                        print(key,round(row["rps"]),row["p99_ms"],row["errors"],flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(12)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid,signal.SIGKILL)
                    p.wait()
                    raise
            if p.returncode not in (0,-15):
                raise RuntimeError(f"{server} exited {p.returncode}")


if __name__=="__main__":
    asyncio.run(run())
