"""Profile a real worker with the benchmark client. Profile timings aren't rankings."""
import asyncio
import cProfile
import csv
import json
import os
from pathlib import Path
import pstats
import re
import subprocess
import sys

import aiohttp
import psutil

from .run import BASE, CLOCK, JSON, measure


def worker():
    from . import apps  # preload application imports outside the profile
    from pulse_asgi.__main__ import main
    import h11, wsproto
    profiler = cProfile.Profile()
    target = Path(sys.argv[2])
    sys.argv = ["pulse-asgi","bench.apps:star","--port","18571","--log-level","warning"]
    profiler.runcall(main)
    stats = pstats.Stats(profiler).strip_dirs()
    with target.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["file","line","name","primitive","calls","self_s","inclusive_s"])
        for (file,line,name),(cc,n,t,ct,_) in sorted(stats.stats.items(),key=lambda x:-x[1][2]):
            writer.writerow([file,line,re.sub(r"0x[0-9a-f]+","<addr>",name),cc,n,t,ct])


async def profile(out):
    out.mkdir(parents=True,exist_ok=False)
    cpus = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0,cpus[1:])
    for case in ("json","upload","stream","mixed"):
        target = out/(case+".csv")
        proc = subprocess.Popen([sys.executable,"-m","bench.profile_worker","--worker",str(target)],
                                preexec_fn=lambda: os.sched_setaffinity(0,{cpus[0]}))
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as session:
                start = CLOCK()
                while True:
                    if proc.poll() is not None or CLOCK()-start>15:
                        raise RuntimeError("worker unavailable")
                    try:
                        async with session.get(BASE+"/json") as r:
                            assert await r.read()==JSON
                            break
                    except aiohttp.ClientConnectionError:
                        await asyncio.sleep(.01)
                _,row=await measure(session,case,16,3,psutil.Process(proc.pid))
                with (out/"runs.jsonl").open("a") as f:
                    print(json.dumps(row),file=f)
                print(case,row["success"],row["errors"],flush=True)
                assert row["errors"]==0
        finally:
            if proc.poll() is None:
                proc.terminate()
            assert proc.wait(15)==0


if __name__=="__main__":
    if sys.argv[1]=="--worker":
        worker()
    else:
        asyncio.run(profile(Path(sys.argv[1])))
