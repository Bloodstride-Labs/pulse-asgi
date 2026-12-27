"""Retry only missed latency bands, retaining the first pass and all retries."""
import asyncio
import csv
import gzip
import json
import os
import subprocess
import sys

import aiohttp
import psutil

from .run import BASE, CLOCK, COMMANDS, JSON, measure
from .match import OUT, TARGET


async def refine():
    rows = [json.loads(line) for line in (OUT/"points.jsonl").read_text().splitlines()]
    assert not any("retry" in r["raw"] for r in rows)
    cpus = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0,cpus[1:])
    for app,server in sorted(set((r["app"],r["server"]) for r in rows)):
        group = [r for r in rows if (r["app"],r["server"]) == (app,server)]
        misses = {case for case in {r["case"] for r in group}
                  if min(abs(r["p99_ms"]-TARGET) for r in group if r["case"]==case)>2}
        if not misses:
            continue
        cmd = [sys.executable,"-m",*COMMANDS[server].format(app="bench.apps:"+app).split()]
        start=CLOCK()
        p=subprocess.Popen(cmd,start_new_session=True,preexec_fn=lambda:os.sched_setaffinity(0,{cpus[0]}))
        try:
            proc=psutil.Process(p.pid)
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4),
                                             connector=aiohttp.TCPConnector(limit=0)) as client:
                while True:
                    if p.poll() is not None or CLOCK()-start>20:
                        raise RuntimeError("readiness failed")
                    try:
                        async with client.get(BASE+"/json") as r:
                            assert await r.read()==JSON
                            startup=(CLOCK()-start)*1000
                            break
                    except aiohttp.ClientConnectionError:
                        await asyncio.sleep(.01)
                await measure(client,"mixed",8,.75,proc)
                for case in sorted(misses):
                    points=[r for r in group if r["case"]==case]
                    n=min(points,key=lambda r:abs(r["p99_ms"]-TARGET))["concurrency"]
                    for i in range(12):
                        raw,row=await measure(client,case,n,1.25,proc)
                        key=f"{app}-{server}-{case}-retry{i}-{n}"
                        row.update(app=app,server=server,startup_ms=startup,raw=key+".csv.gz")
                        with gzip.open(OUT/row["raw"],"wt",newline="") as f:
                            writer=csv.writer(f)
                            writer.writerow(["start_us","case","duration_us","status"])
                            writer.writerows(raw)
                        with (OUT/"points.jsonl").open("a") as f:
                            print(json.dumps(row),file=f)
                        print(key,round(row["rps"]),row["p99_ms"],row["errors"],flush=True)
                        if abs(row["p99_ms"]-TARGET)<=2:
                            break
                        scale=(TARGET/row["p99_ms"])**.5
                        n=min(128,max(1,round(n*scale)))
        finally:
            if p.poll() is None:
                p.terminate()
                p.wait(12)
            if p.returncode not in (0,-15):
                raise RuntimeError("shutdown failed")


if __name__=="__main__":
    asyncio.run(refine())
