"""Follow-up trial with an installed wheel and adaptive concurrency near 20 ms."""
import asyncio
import csv
import gzip
import importlib.metadata as md
import json
import os
from pathlib import Path
import random
import subprocess
import sys

import aiohttp
import psutil

from .run import BASE, CASES, CLOCK, COMMANDS, JSON, measure

TARGET = 20.0
OUT = Path("bench/matched")


async def run_trial():
    OUT.mkdir(exist_ok=False)
    cpus = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0, cpus[1:])
    schedule = [(a,b) for a in ["star","fast"] for b in COMMANDS]
    random.Random(31416).shuffle(schedule)
    info = dict(server_cpu=cpus[0], client_cpus=cpus[1:], target_ms=TARGET,
                python=sys.version, commands=COMMANDS, versions={k:md.version(k) for k in
                    ["pulse-asgi","uvicorn","granian","hypercorn","aiohttp","starlette","fastapi","wsproto","h11"]})
    (OUT/"environment.json").write_text(json.dumps(info,indent=2)+"\n")
    for app, server in schedule:
        cmd = [sys.executable, "-m", *COMMANDS[server].format(app="bench.apps:"+app).split()]
        start = CLOCK()
        p = subprocess.Popen(cmd, start_new_session=True, preexec_fn=lambda: os.sched_setaffinity(0,{cpus[0]}))
        try:
            proc = psutil.Process(p.pid)
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4),
                                             connector=aiohttp.TCPConnector(limit=0)) as session:
                while True:
                    if p.poll() is not None or CLOCK()-start > 20:
                        raise RuntimeError("startup failed")
                    try:
                        async with session.get(BASE+"/json") as resp:
                            assert await resp.read() == JSON
                            startup = (CLOCK()-start)*1000
                            break
                    except aiohttp.ClientConnectionError:
                        await asyncio.sleep(.01)
                await measure(session,"mixed",8,.75,proc)
                for case in [*CASES,"mixed"]:
                    n, low, high = 16, 1, 128
                    for i in range(7):
                        samples,row = await measure(session,case,n,1.25,proc)
                        key = f"{app}-{server}-{case}-{i}-{n}"
                        row.update(app=app,server=server,startup_ms=startup,raw=key+".csv.gz")
                        with gzip.open(OUT/row["raw"],"wt",newline="") as f:
                            writer = csv.writer(f)
                            writer.writerow(["start_us","case","duration_us","status"])
                            writer.writerows(samples)
                        with (OUT/"points.jsonl").open("a") as f:
                            print(json.dumps(row),file=f)
                        print(key, round(row["rps"]), row["p99_ms"], row["errors"], flush=True)
                        if abs(row["p99_ms"]-TARGET)<=1:
                            break
                        if row["p99_ms"]<TARGET:
                            low=n+1
                        else:
                            high=n-1
                        if low>high:
                            break
                        n=min(high,max(low,round(n*TARGET/row["p99_ms"])))
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(12)
            if p.returncode not in (0,-15):
                raise RuntimeError(f"failed shutdown for {server}")


if __name__=="__main__":
    asyncio.run(run_trial())
