"""Instrument dispatch boundaries in a real worker. Keep profiles out of ranking runs."""
import asyncio
from collections import defaultdict
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns

import aiohttp
import psutil

from .run import BASE, CLOCK, JSON, measure


def worker(output):
    from pulse_asgi import runtime
    from pulse_asgi.__main__ import main
    from . import apps  # Preload the actual applications before sampling.

    original = runtime.dispatch
    totals = defaultdict(lambda: [0, 0, 0])
    stack = []

    def timed(op, *args):
        key = str(op)
        if op == 11 and args[1] == 0:
            message = args[2]
            key += "/" + message["type"]
            if message.get("more_body"):
                key += "/more"
        stack.append(0)
        start = perf_counter_ns()
        try:
            return original(op, *args)
        finally:
            elapsed = perf_counter_ns() - start
            nested = stack.pop()
            if stack:
                stack[-1] += elapsed
            item = totals[key]
            item[0] += 1
            item[1] += elapsed
            item[2] += elapsed - nested

    runtime.dispatch = timed
    sys.argv = ["pulse-asgi", "bench.apps:fast", "--port", "18571", "--log-level", "warning"]
    main()
    output.write_text(json.dumps(dict(columns=["calls","inclusive_ns","excluding_nested_dispatch_ns"],
                                      operations=totals), indent=2, sort_keys=True)+"\n")


async def probe(output):
    output.mkdir(exist_ok=False)
    cpus = sorted(os.sched_getaffinity(0))
    os.sched_setaffinity(0,cpus[1:])
    process = subprocess.Popen([sys.executable,"-m","bench.mixed_profile","--worker",str(output/"dispatch.json")],
                               preexec_fn=lambda:os.sched_setaffinity(0,{cpus[0]}))
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=5)) as client:
            start = CLOCK()
            while True:
                if process.poll() is not None or CLOCK()-start>15:
                    raise RuntimeError("worker unavailable")
                try:
                    async with client.get(BASE+"/json") as response:
                        if await response.read()!=JSON:
                            raise RuntimeError("invalid startup response")
                        break
                except aiohttp.ClientConnectionError:
                    await asyncio.sleep(.01)
            _, row = await measure(client,"mixed",64,5,psutil.Process(process.pid))
            (output/"run.json").write_text(json.dumps(row,indent=2)+"\n")
            if row["errors"]:
                raise RuntimeError(row)
    finally:
        if process.poll() is None:
            process.terminate()
        if process.wait(12) != 0:
            raise RuntimeError("profile failed")


if __name__ == "__main__":
    if sys.argv[1] == "--worker":
        worker(Path(sys.argv[2]))
    else:
        asyncio.run(probe(Path(sys.argv[1])))
