"""Closed-loop localhost comparison. All durations use a monotonic clock."""
import argparse
import asyncio
import csv
import gzip
import hashlib
import importlib.metadata as md
import json
import math
import os
from pathlib import Path
import platform
import random
import signal
import subprocess
import sys
import time

import aiohttp
import psutil

CLOCK = time.perf_counter
PORT = 18571
BASE = f"http://127.0.0.1:{PORT}"
BODY = b"z" * 65536
JSON = b'{"service":"pulse","ok":true}'
CASES = {"json": JSON, "upload": b'{"bytes":65536}', "stream": b"x"*8192, "delay": JSON}
COMMANDS = {
    "pulse": "pulse_asgi {app} --port 18571 --workers 1 --log-level warning --keep-alive 5",
    "uvicorn": "uvicorn {app} --port 18571 --workers 1 --log-level warning --no-access-log --timeout-keep-alive 5",
    "granian": "granian --interface asgi --http 1 --http1-keep-alive --workers 1 --log-level warning --port 18571 {app}",
    "hypercorn": "hypercorn --bind 127.0.0.1:18571 --workers 1 --log-level warning --keep-alive 5 {app}",
}


def usage(proc):
    group = [proc] + proc.children(recursive=True)
    cpu, rss = 0, 0
    for p in group:
        with p.oneshot():
            t = p.cpu_times()
            cpu += t.user + t.system
            rss += p.memory_info().rss
    return cpu, rss


async def measure(session, case, concurrency, seconds, proc):
    samples = []
    cpu, rss = usage(proc)
    start = CLOCK()
    stop = start + seconds

    async def lane(i):
        while CLOCK() < stop:
            k = case if case != "mixed" else tuple(CASES)[i % 4]
            i += 1
            t = CLOCK()
            status = 0
            try:
                async with session.request("POST" if k == "upload" else "GET", BASE+"/"+k,
                                           data=BODY if k == "upload" else None) as r:
                    body = await r.read()
                    status = r.status if body == CASES[k] else -r.status
            except (aiohttp.ClientError, TimeoutError):
                pass
            samples.append((round((t-start)*1e6), k, round((CLOCK()-t)*1e6), status))

    async def monitor():
        nonlocal rss
        while CLOCK() < stop:
            rss = max(rss, usage(proc)[1])
            await asyncio.sleep(min(0.1, max(0, stop-CLOCK())))

    await asyncio.gather(*(lane(i) for i in range(concurrency)), monitor())
    elapsed = CLOCK() - start
    cpu2, rss2 = usage(proc)
    lat = sorted(t for _, _, t, status in samples if status == 200)
    if not lat:
        raise RuntimeError(f"no valid responses: {samples[:3]}")
    return samples, dict(case=case, concurrency=concurrency, seconds=elapsed,
                         success=len(lat), errors=len(samples)-len(lat), rps=len(lat)/elapsed,
                         p99_ms=lat[math.ceil(len(lat)*.99)-1]/1000,
                         cpu_pct=100*(cpu2-cpu)/elapsed, rss_mib=max(rss,rss2)/2**20)


async def compare(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=False)
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < 2:
        raise SystemExit("need two logical CPUs")
    os.sched_setaffinity(0, cpus[1:])
    versions = {d.metadata["Name"]: d.version for d in md.distributions() if d.metadata["Name"]}
    meta = dict(platform=platform.platform(), python=sys.version, versions=versions, server_cpu=cpus[0],
                client_cpus=cpus[1:], args=vars(args), commands=COMMANDS,
                cpu=next((l.strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                          if l.startswith("model name")), "unknown"),
                source={str(p): hashlib.sha256(p.read_bytes()).hexdigest()
                        for p in [*Path("native").glob("*.blood"), *Path("pulse_asgi").glob("*.py"),
                                  Path("bridge.c"), Path("bench/apps.py"), Path("bench/run.py")]})
    (out/"environment.json").write_text(json.dumps(meta, indent=2, sort_keys=True)+"\n")
    schedule = [(a, b) for a in args.apps for b in args.servers]
    random.Random(31415).shuffle(schedule)
    for framework, name in schedule:
        cmd = [sys.executable, "-m", *COMMANDS[name].format(app="bench.apps:"+framework).split()]
        print("starting", framework, name, flush=True)
        start = CLOCK()
        p = subprocess.Popen(cmd, start_new_session=True,
                             preexec_fn=lambda: os.sched_setaffinity(0, {cpus[0]}))
        try:
            proc = psutil.Process(p.pid)
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4),
                                             connector=aiohttp.TCPConnector(limit=0)) as client:
                while True:
                    if p.poll() is not None or CLOCK()-start > 20:
                        raise RuntimeError(f"{name} failed readiness")
                    try:
                        async with client.get(BASE+"/json") as r:
                            assert await r.read() == JSON
                            startup = 1000*(CLOCK()-start)
                            break
                    except aiohttp.ClientConnectionError:
                        await asyncio.sleep(.01)
                await measure(client, "mixed", 8, 0.75, proc)
                for case in args.cases:
                    for n in args.levels:
                        raw, row = await measure(client, case, n, args.seconds, proc)
                        key = f"{framework}-{name}-{case}-{n}"
                        row.update(app=framework, server=name, startup_ms=startup, raw=key+".csv.gz")
                        with gzip.open(out/row["raw"], "wt", newline="") as f:
                            writer = csv.writer(f)
                            writer.writerow(["start_us","case","duration_us","status"])
                            writer.writerows(raw)
                        with (out/"points.jsonl").open("a") as f:
                            print(json.dumps(row), file=f)
                        print(key, round(row["rps"]), row["p99_ms"], row["errors"], flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                try:
                    p.wait(12)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
                    raise
            if p.returncode not in (0, -15):
                raise RuntimeError(f"{name} exited {p.returncode}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apps", nargs="+", default=["star","fast"])
    parser.add_argument("--servers", nargs="+", default=list(COMMANDS))
    parser.add_argument("--cases", nargs="+", default=[*CASES, "mixed"])
    parser.add_argument("--levels", type=int, nargs="+", default=[1,4,16,32,64])
    parser.add_argument("--seconds", type=float, default=2)
    parser.add_argument("--out", default="bench/results")
    asyncio.run(compare(parser.parse_args()))
