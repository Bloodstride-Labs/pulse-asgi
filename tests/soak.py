"""Run real mixed traffic and record successes, latency and process memory."""
import argparse
import asyncio
import json
import time

import aiohttp
import psutil

from bench.run import CASES, BODY
from .test_apps import server


async def soak(port, proc, seconds, clients, workers=1):
    target = psutil.Process(proc.pid)
    targets = [target]
    if workers > 1:
        deadline = time.monotonic()+10
        while len(target.children()) < workers and time.monotonic() < deadline:
            await asyncio.sleep(.05)
        targets = target.children()
        assert len(targets) == workers
    start = time.monotonic()
    total = 0
    totals = {key: 0 for key in CASES}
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
                    totals[key] += 1

        async def monitor():
            while time.monotonic()-start < seconds:
                samples.append([round(time.monotonic()-start,2), total,
                                sum(t.memory_info().rss for t in targets),
                                sum(t.num_fds() for t in targets)])
                await asyncio.sleep(min(5,seconds/10))

        await asyncio.gather(*(lane(i) for i in range(clients)), monitor())
    assert total > clients and proc.poll() is None
    assert all(totals.values()) and len(samples) >= 3
    assert all(t.is_running() for t in targets)
    print(json.dumps(dict(seconds=seconds, clients=clients, workers=workers, valid=total, routes=totals,
                          columns=["seconds","responses","rss_bytes","fds"], samples=samples)))
    assert max(v[2] for v in samples) - samples[2][2] < 100*2**20
    assert samples[-1][3] <= samples[2][3] + clients


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--seconds", type=int, default=1800)
    p.add_argument("--clients", type=int, default=24)
    p.add_argument("--workers", type=int, choices=range(1,9), default=1)
    p.add_argument("--fair", action="store_true")
    args = p.parse_args()
    if args.seconds < 5 or not 1 <= args.clients <= 128:
        p.error("use at least five seconds and 1–128 clients")
    flags = ["--precise-timers", "--coalesce-streams", "--starts-per-turn", "2"] if args.fair else []
    with server("bench.apps:fast", "--workers", str(args.workers), *flags) as (port, proc):
        asyncio.run(soak(port, proc, args.seconds, args.clients, args.workers))
