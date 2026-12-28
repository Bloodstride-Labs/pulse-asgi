"""Paired FastAPI runs, balanced for launch position and predecessor."""
import argparse
import asyncio
import csv
import gzip
import hashlib
import importlib.metadata as md
import json
import os
import platform
import signal
import subprocess
import sys
from pathlib import Path

import aiohttp
import psutil

from .run import BASE, CLOCK, COMMANDS, JSON, measure

SERVERS = ("a2","granian","candidate","hypercorn","a3","uvicorn")
VERSIONS = {"a2":"0.1.0a2","a3":"0.1.0a3","candidate":"0.1.0a4"}
LEVELS = (64,16,32)


def schedule():
    # Williams design: every ordered pair occurs as neighbors once within rounds.
    return [[SERVERS[(offset + i) % 6] for i in (0,1,5,2,4,3)] for offset in range(6)]


def topology():
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus)<2:
        raise RuntimeError("need separate client and server CPUs")
    path = Path(f"/sys/devices/system/cpu/cpu{cpus[0]}/topology/thread_siblings_list")
    siblings = set()
    if path.exists():
        for item in path.read_text().strip().split(","):
            span = list(map(int,item.split("-")))
            siblings.update(range(span[0],span[-1]+1))
    clients = sorted(set(cpus[1:])-siblings) or cpus[1:]
    return cpus[0],clients,sorted(siblings)


def wheel_info(name):
    path = Path(name).resolve()
    package, = md.distributions(path=[str(path)])
    binary, = (path/"pulse_asgi").glob("_native*.so")
    if package.version != VERSIONS[name]:
        raise RuntimeError(f"{path}: expected {VERSIONS[name]}, got {package.version}")
    return dict(version=package.version,binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest())


async def sample(folder, server, cpu, rep, position, windows):
    defaults = " --precise-timers --coalesce-streams"
    modes = {"base":"", "precision":defaults, "fast":defaults+" --batch-headers",
             "direct":defaults+" --gc-batch", "both":defaults+" --batch-headers --gc-batch"}
    wheel = "candidate" if server in modes else server
    command = COMMANDS["pulse" if wheel in VERSIONS else server].format(app="bench.apps:fast") + modes.get(server, "")
    if server == "candidate" and os.environ.get("PULSE_TIMERS") == "precise":
        command += modes["both"]
    env = os.environ.copy()
    env.pop("PYTHONPATH",None)
    if wheel in VERSIONS:
        env["PYTHONPATH"] = str(Path(wheel).resolve())
    start = CLOCK()
    p = subprocess.Popen([sys.executable,"-m",*command.split()],env=env,start_new_session=True,
                         preexec_fn=lambda:os.sched_setaffinity(0,{cpu}))
    try:
        proc = psutil.Process(p.pid)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4),
                                         connector=aiohttp.TCPConnector(limit=0)) as session:
            while True:
                if p.poll() is not None or CLOCK()-start>20:
                    raise RuntimeError("worker failed readiness")
                try:
                    async with session.get(BASE+"/json") as r:
                        if r.status!=200 or await r.read()!=JSON:
                            raise RuntimeError("wrong application")
                        startup=1000*(CLOCK()-start)
                        break
                except aiohttp.ClientConnectionError:
                    await asyncio.sleep(.01)
            _, warm = await measure(session,"mixed",64,1,proc)
            if warm["errors"]:
                raise RuntimeError(f"warmup errors: {warm}")
            for case,clients,duration in windows:
                if any(worker.cpu_affinity()!=[cpu] for worker in [proc,*proc.children(recursive=True)]):
                    raise RuntimeError("server affinity changed")
                client_cpu = os.times()
                raw,row = await measure(session,case,clients,duration,proc)
                end_cpu = os.times()
                load = 100*((end_cpu.user-client_cpu.user)+(end_cpu.system-client_cpu.system))/row["seconds"]
                filename=f"r{rep}-{server}-{case}-{clients}.csv.gz"
                row.update(app="fast",round=rep,position=position,server=server,startup_ms=startup,
                           client_cpu_pct=load,raw=filename)
                with gzip.open(folder/filename,"wt",newline="") as f:
                    w=csv.writer(f)
                    w.writerow(["start_us","case","duration_us","status"])
                    w.writerows(raw)
                with (folder/"points.jsonl").open("a") as f:
                    print(json.dumps(row),file=f)
                print(filename,round(row["rps"]),row["p99_ms"],row["errors"],flush=True)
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


async def study(folder,components):
    if Path("pulse_asgi").exists():
        raise RuntimeError("run outside the source package")
    cpu,clients,siblings = topology()
    wheels = {s:wheel_info(s) for s in VERSIONS}
    order = schedule()
    if os.environ.get("PULSE_TRIAL") == "tune":
        variants=["base", "direct", "fast", "granian", "precision", "both"]
        order=[variants[i:]+variants[:i] for i in (0, 2, 4)]
        windows=[("mixed", n, 2) for n in (16,32)]
    elif os.environ.get("PULSE_TRIAL") == "paired":
        order = [["candidate", "granian"], ["granian", "candidate"]] * 3
        windows = [("mixed", n, 3) for n in LEVELS]
    elif components:
        order = [order[0]]
        windows = [(case,n,2) for case in ("json","upload","stream","delay") for n in LEVELS]
    else:
        windows = [("mixed",n,5 if n==64 else 2) for n in LEVELS]
    folder.mkdir(exist_ok=False,parents=True)
    meta = dict(timer_mode=os.environ.get("PULSE_TIMERS", "standard"), platform=platform.platform(),python=sys.version,server_cpu=cpu,client_cpus=clients,
                siblings=siblings,schedule=order,windows=windows,warmup="1 s mixed, 64 clients",
                cpu=next(l.strip() for l in Path("/proc/cpuinfo").read_text().splitlines()
                         if l.startswith("model name")),commands=COMMANDS,wheels=wheels,
                commit=os.getenv("GITHUB_SHA"),run=os.getenv("GITHUB_RUN_ID"),
                versions={k:md.version(k) for k in ("fastapi","starlette","uvloop","httptools",
                "h11","wsproto","uvicorn","granian","hypercorn","aiohttp","psutil")},
                sources={name:hashlib.sha256(Path("bench",name).read_bytes()).hexdigest()
                         for name in ("apps.py","run.py","mixed64.py")})
    meta["candidate_flags"] = ["--precise-timers", "--coalesce-streams", "--batch-headers", "--gc-batch"] if os.environ.get("PULSE_TIMERS") == "precise" else []
    (folder/"environment.json").write_text(json.dumps(meta,indent=2,sort_keys=True)+"\n")
    os.sched_setaffinity(0,clients)
    for rep,servers in enumerate(order,1):
        for position,server in enumerate(servers,1):
            await sample(folder,server,cpu,rep,position,windows)


if __name__=="__main__":
    options=argparse.ArgumentParser()
    options.add_argument("folder",type=Path)
    options.add_argument("--components",action="store_true")
    options.add_argument("--candidate-version", help="Expected version from the project being tested")
    args=options.parse_args()
    if args.candidate_version:
        VERSIONS["candidate"] = args.candidate_version
    asyncio.run(study(args.folder,args.components))
