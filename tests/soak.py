"""Run real mixed traffic and record successes, latency and process memory."""
import argparse
import asyncio
import json
import time

import aiohttp
import psutil

from bench.run import CASES, BODY
from .test_apps import server


async def soak(port, proc, seconds, clients):
    target = psutil.Process(proc.pid)
    start = time.monotonic()
    total = 0
    samples = []

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
        async def lane(i):
            nonlocal total
            while time.monotonic()-start < seconds:
                key = tuple(CASES)[i%4]
                i += 1
                async with session.request("POST" if key=="upload" else "GET",
                        f"http://127.0.0.1:{port}/{key}", data=BODY if key=="upload" else None) as r:
                    assert r.status == 200 and await r.read() == CASES[key]
                    total += 1

        async def monitor():
            while time.monotonic()-start < seconds:
                samples.append([round(time.monotonic()-start,2), total, target.memory_info().rss, target.num_fds()])
                await asyncio.sleep(min(5,seconds/10))

        await asyncio.gather(*(lane(i) for i in range(clients)), monitor())
    assert total > clients and proc.poll() is None
    print(json.dumps(dict(seconds=seconds, clients=clients, valid=total,
                          columns=["seconds","responses","rss_bytes","fds"], samples=samples)))
    assert max(v[2] for v in samples) - samples[2][2] < 100*2**20
    assert samples[-1][3] <= samples[2][3] + clients


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=1800)
    p.add_argument("--clients", type=int, default=24)
    args = p.parse_args()
    with server("bench.apps:fast") as (port, proc):
        asyncio.run(soak(port, proc, args.seconds, args.clients))
