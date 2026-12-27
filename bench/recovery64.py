"""Separate, longer local confirmation using all six orders of the three Pulse builds."""
import asyncio
import hashlib
import itertools
import importlib.metadata as md
import json
import os
from pathlib import Path
import platform
import sys

from .mixed64 import VERSIONS, sample, topology, wheel_info
from .run import COMMANDS


async def confirm(folder):
    if Path("pulse_asgi").exists():
        raise RuntimeError("isolate the installed wheels first")
    cpu,clients,siblings = topology()
    orders = list(itertools.permutations(VERSIONS))
    windows = [("mixed",64,10)]
    meta = dict(server_cpu=cpu,client_cpus=clients,siblings=siblings,platform=platform.platform(),
                python=sys.version,commands=COMMANDS,schedule=orders,windows=windows,
                warmup="1 s mixed, 64 clients",wheels={s:wheel_info(s) for s in VERSIONS},
                versions={k:md.version(k) for k in ("fastapi","starlette","uvloop","httptools",
                "h11","wsproto","aiohttp","psutil")},
                sources={f:hashlib.sha256(Path("bench",f).read_bytes()).hexdigest()
                         for f in ("apps.py","run.py","mixed64.py","recovery64.py")})
    folder.mkdir(parents=True,exist_ok=False)
    (folder/"environment.json").write_text(json.dumps(meta,indent=2,sort_keys=True)+"\n")
    os.sched_setaffinity(0,clients)
    for rep,servers in enumerate(orders,1):
        for position,server in enumerate(servers,1):
            await sample(folder,server,cpu,rep,position,windows)


if __name__=="__main__":
    asyncio.run(confirm(Path(sys.argv[1])))
